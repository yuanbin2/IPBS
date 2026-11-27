<script setup lang="ts">
import { onMounted, ref } from "vue";
import { requestJson } from "../api/requestJson";
import type { BlogCategory } from "../types";
type Language = "python" | "javascript";
type Rule = { category_id: number; languages: Language[]; default_language: Language };
const categories = ref<BlogCategory[]>([]);
const rules = ref<Rule[]>([]);
const languages = ref<Language[]>(["python", "javascript"]), defaultLanguage = ref<Language>("python");
const enabled = ref(false), version = ref(0), available = ref(false), loading = ref(true), saving = ref(false);
const error = ref(""), message = ref("");
async function load() {
  loading.value = true; error.value = ""; message.value = "";
  try {
    const [policy, choices] = await Promise.all([requestJson("/api/agent/blog/code-lab/policy/"), requestJson("/api/agent/blog/categories/")]);
    categories.value = choices; rules.value = policy.categories; enabled.value = policy.enabled; version.value = policy.version; available.value = policy.deployment_available;
    languages.value = policy.languages || ["python", "javascript"]; defaultLanguage.value = policy.default_language || "python";
  } catch (cause) { error.value = cause instanceof Error ? cause.message : "配置读取失败"; }
  finally { loading.value = false; }
}
function ruleFor(id: number) { return rules.value.find(rule => rule.category_id === id); }
function toggleCategory(id: number, checked: boolean) {
  rules.value = rules.value.filter(rule => rule.category_id !== id);
  if (checked) rules.value.push({ category_id: id, languages: [...languages.value], default_language: defaultLanguage.value });
}
function toggleLanguage(rule: Rule, language: Language, checked: boolean) {
  rule.languages = rule.languages.filter(item => item !== language);
  if (checked) rule.languages.push(language);
  if (!rule.languages.includes(rule.default_language)) rule.default_language = rule.languages[0] || "python";
}
async function save() {
  error.value = ""; message.value = "";
  if (!languages.value.length || !languages.value.includes(defaultLanguage.value)) { error.value = "至少选择一种工作空间语言，并选择有效的默认语言"; return; }
  if (rules.value.some(rule => rule.languages.some(item => !languages.value.includes(item)))) { error.value = "请先调整分类规则，使其语言属于工作空间允许的语言"; return; }
  if (rules.value.some(rule => !rule.languages.length)) { error.value = "每个启用的分类至少选择一种语言"; return; }
  saving.value = true;
  try {
    const saved = await requestJson("/api/agent/blog/code-lab/policy/", { method: "PUT", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ expected_version: version.value, enabled: enabled.value, languages: languages.value, default_language: defaultLanguage.value, categories: rules.value }) });
    version.value = saved.version; rules.value = saved.categories; message.value = "实验台配置已保存，文章下次运行前会检查新策略。";
  } catch (cause) { error.value = cause instanceof Error ? cause.message : "配置保存失败"; }
  finally { saving.value = false; }
}
onMounted(load);
</script>

<template>
  <section class="code-lab-settings" aria-label="代码实验台配置">
    <h2>代码实验台</h2><p>自由练习不要求文章或分类。先配置工作空间运行语言，文章代码关联可按分类单独选择；单篇关联开关继续走审核。每次执行上限 10 秒。</p>
    <p v-if="loading" role="status">正在读取配置…</p>
    <template v-else>
      <p v-if="!available" class="lab-settings-warning">部署尚未配置运行环境。仍可编辑和使用模板，运行会保持禁用。</p>
      <label class="lab-settings-master"><input v-model="enabled" type="checkbox" role="switch" />启用代码实验台</label>
      <fieldset :disabled="saving"><legend>自由练习语言</legend><div class="lab-settings-languages"><label v-for="language in (['python','javascript'] as const)" :key="language"><input v-model="languages" :value="language" type="checkbox" :aria-label="`自由练习 ${language === 'python' ? 'Python' : 'JavaScript'}`" />{{ language === 'python' ? 'Python' : 'JavaScript' }}</label><label>默认语言<select v-model="defaultLanguage" aria-label="自由练习默认语言"><option v-for="language in languages" :key="language" :value="language">{{ language === 'python' ? 'Python' : 'JavaScript' }}</option></select></label></div></fieldset>
      <fieldset :disabled="saving"><legend>文章代码关联分类（可不选择）</legend>
        <p v-if="!categories.length">暂无分类；自由练习无需配置分类。</p>
        <div v-for="category in categories" :key="category.id" class="lab-settings-category">
          <label><input type="checkbox" :checked="!!ruleFor(category.id)" @change="toggleCategory(category.id, ($event.target as HTMLInputElement).checked)" />{{ category.name }}</label>
          <div v-if="ruleFor(category.id)" class="lab-settings-languages">
            <label v-for="language in (['python', 'javascript'] as const)" :key="language"><input type="checkbox" :checked="ruleFor(category.id)!.languages.includes(language)" @change="toggleLanguage(ruleFor(category.id)!, language, ($event.target as HTMLInputElement).checked)" />{{ language === 'python' ? 'Python' : 'JavaScript' }}</label>
            <label>默认语言<select v-model="ruleFor(category.id)!.default_language" :aria-label="`${category.name} 默认语言`"><option v-for="language in ruleFor(category.id)!.languages" :key="language" :value="language">{{ language === 'python' ? 'Python' : 'JavaScript' }}</option></select></label>
          </div>
        </div>
      </fieldset>
      <p v-if="error" class="lab-settings-error" role="alert">{{ error }}</p><p v-if="message" class="lab-settings-success" role="status">{{ message }}</p>
      <div class="lab-settings-actions"><button type="button" :disabled="saving" @click="load">重新加载配置</button><button type="button" :disabled="saving || !!error && version === 0 && !categories.length" @click="save">{{ saving ? '保存中…' : '保存实验台配置' }}</button></div>
    </template>
  </section>
</template>

<style scoped>
.code-lab-settings { border: 1px solid #dce5de; border-radius: 10px; padding: 20px; margin: 0 0 20px; background: #fff; font-size: 14px; }
h2 { font-size: 18px; margin: 0 0 12px; }p { color: #6c8173; line-height: 1.8; }input { accent-color: #275b43; }label { display: inline-flex; align-items: center; gap: 8px; }fieldset { border: 1px solid #e1e8e2; border-radius: 7px; margin-top: 18px; padding: 12px; }legend { color: #6a8270; font-size: 13px; }.lab-settings-category { padding: 12px 0; border-bottom: 1px solid #eef1ee; }.lab-settings-category:last-child { border: 0; }.lab-settings-languages { display: flex; align-items: center; flex-wrap: wrap; gap: 14px; margin: 12px 0 0 22px; font-size: 13px; }.lab-settings-languages select { border: 1px solid #dce5de; border-radius: 4px; padding: 5px; background: white; color: #46674f; }.lab-settings-actions { display: flex; flex-wrap: wrap; justify-content: flex-end; gap: 10px; margin-top: 18px; }button { font: inherit; border: 1px solid #d7e2d8; border-radius: 5px; background: white; color: #4c7156; padding: 8px 12px; cursor: pointer; }button:last-child { background: #275b43; color: white; }button:disabled { opacity: .5; }.lab-settings-error { color: #ad5549; }.lab-settings-success { color: #347249; }.lab-settings-warning { background: #fcf5e7; padding: 10px; color: #967738; }
</style>
