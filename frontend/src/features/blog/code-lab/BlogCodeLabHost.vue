<script setup lang="ts">
import { computed, defineAsyncComponent, nextTick, onBeforeUnmount, ref, watch } from "vue";
import { useRoute } from "vue-router";
import { useAuthStore } from "../../../stores/auth";
import { labDock, labOpened, labRequest, openScratchpad, closeWorkspace } from "./workspace";
import type { ArticleCodeLabPolicy } from "./contracts";
import type { CodeLabLanguage } from "./examples";
const Panel = defineAsyncComponent(() => import("./CodeLabPanel.vue"));
const route = useRoute(), auth = useAuthStore();
const owner = computed(() => `${auth.session.workspace_key || 'default'}:${auth.isAuthenticated ? auth.session.actor : 'guest'}`);
const mounted = ref(false), panel = ref<InstanceType<typeof Panel>>();
const capabilities = ref<ArticleCodeLabPolicy>();
const failure = ref(""), checking = ref(false), tab = ref("lab");
const article = computed(() => Boolean(panel.value?.isArticle));
const policy = computed(() => article.value ? labRequest.value?.article?.policy : capabilities.value);
const reason = computed(() => article.value
  ? (!policy.value?.enabled ? "本文代码关联已关闭，可返回自由练习继续编辑。" : "")
  : failure.value || (checking.value && !capabilities.value ? "正在确认运行能力…" : !policy.value?.enabled ? "当前工作空间尚未开放运行。可继续编辑和使用模板。" : ""));
const languages = computed(() => policy.value?.languages || ["python", "javascript"] as CodeLabLanguage[]);
let capabilityGeneration = 0, applied = 0;
async function checkCapabilities() {
  const generation = ++capabilityGeneration, scope = owner.value;
  checking.value = true;
  try {
    const response = await fetch("/api/agent/blog/code-lab/capabilities/", { cache: "no-store", signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw Error("无法确认运行能力，请重试");
    const data = await response.json();
    if (generation !== capabilityGeneration || scope !== owner.value) return;
    capabilities.value = data; failure.value = "";
  } catch (error) { if (generation === capabilityGeneration) failure.value = error instanceof Error ? error.message : "能力读取失败"; }
  finally { if (generation === capabilityGeneration) checking.value = false; }
}
async function beforeRun() {
  if (article.value && labRequest.value?.article) {
    const context = labRequest.value.article;
    const response = await fetch(`/api/agent/blog/articles/${encodeURIComponent(context.slug)}/code-lab/`, { cache: "no-store", signal: AbortSignal.timeout(8000) });
    if (!response.ok) throw Error("无法确认文章执行策略，请刷新后重试");
    const data = await response.json();
    if (labRequest.value?.article !== context) throw Error("当前来源已切换");
    context.policy = data.code_lab;
    // shallow request is replaced so policy-dependent props refresh before run.
    labRequest.value = { ...labRequest.value };
    if (!data.code_lab?.enabled) throw Error("当前分类或文章的实验台已关闭");
    if (data.publication_version !== context.publicationVersion) throw Error("文章已更新，请刷新后核对代码");
  } else {
    await checkCapabilities();
    if (failure.value || !capabilities.value?.enabled) throw Error(failure.value || "当前工作空间尚未开放运行");
  }
  await nextTick();
}
watch(labOpened, value => { if (value) { mounted.value = true; tab.value = "lab"; void checkCapabilities(); } else { panel.value?.stop(); } }, { immediate: true });
watch([labRequest, panel], async () => {
  if (!panel.value || !labRequest.value || applied === labRequest.value.id) return;
  const requestId = labRequest.value.id;
  await nextTick();
  if (!panel.value || !labRequest.value || requestId !== labRequest.value.id || applied === requestId) return;
  applied = labRequest.value.id;
  if (labRequest.value.example) panel.value.loadExample(labRequest.value.example);
  else panel.value.openScratchpad();
});
watch(() => route.fullPath, () => { closeWorkspace(); panel.value?.clearOutput(); });
watch(owner, () => { capabilityGeneration++; panel.value?.stop(); capabilities.value = undefined; failure.value = ""; applied = 0; labRequest.value = undefined; mounted.value = false; closeWorkspace(); });
onBeforeUnmount(() => { capabilityGeneration++; panel.value?.stop(); closeWorkspace(); });
</script>

<template>
  <button v-if="!labOpened && route.name !== 'blog-code-lab'" class="blog-lab-launch" type="button" @click="openScratchpad">&lt;/&gt; 代码实验台</button>
  <Teleport :to="labDock || 'body'">
    <section v-if="mounted" v-show="labOpened" :class="['blog-lab-host', { 'is-floating': !labDock }]" aria-label="博客实验台工作区">
      <div v-if="!labDock" class="blog-lab-mobile-tabs"><button type="button" @click="tab = 'page'">当前页面</button><button type="button" @click="tab = 'lab'">实验台</button><button type="button" @click="closeWorkspace">关闭</button></div>
      <div :class="['blog-lab-content', { 'show-page': tab === 'page' && !labDock }]">
        <div class="blog-lab-navigation"><router-link v-if="route.name !== 'blog-code-lab'" to="/blog/tools/code-lab">独立练习页</router-link><span v-else>自由练习 · 草稿保存在当前标签页</span><button type="button" :disabled="checking" @click="checkCapabilities">{{ checking ? '检查中…' : '刷新运行能力' }}</button></div>
        <Panel ref="panel" :key="owner" :owner-scope="owner" :default-language="capabilities?.default_language || 'python'" :draft-scope="labRequest?.article?.draftScope" :runtime-origin="policy?.runtime_origin" :allowed-languages="languages" :disabled-reason="reason" :before-run="beforeRun" @close="closeWorkspace" />
      </div>
    </section>
  </Teleport>
</template>

<style scoped>
.blog-lab-launch { position: fixed; right: 24px; bottom: 22px; z-index: 950; border: 1px solid #bfd6c6; border-radius: 24px; padding: 12px 20px; background: #235b43; color: white; box-shadow: 0 5px 22px #173e3024; cursor: pointer; font: 14px system-ui; }
.blog-lab-host { height: 100%; min-width: 0; }
.blog-lab-host.is-floating { position: fixed; top: 72px; right: 16px; bottom: 16px; width: min(48vw, 760px); min-width: 470px; height: auto; z-index: 1000; border-radius: 12px; box-shadow: 0 8px 40px #173e3030; }
.blog-lab-content { height: 100%; display: flex; flex-direction: column; min-height: 0; }
.blog-lab-content :deep(.lab-panel) { flex: 1; min-height: 0; }
.blog-lab-navigation { display: flex; align-items: center; justify-content: space-between; padding: 6px 12px; background: #eef5ef; color: #486951; font: 12px system-ui; }
.blog-lab-navigation a { color: inherit; }.blog-lab-navigation button, .blog-lab-mobile-tabs button { border: 0; color: inherit; background: transparent; font: inherit; cursor: pointer; padding: 6px; }
.blog-lab-mobile-tabs { display: none; }
@media (max-width: 1100px) { .blog-lab-host.is-floating { inset: 0; min-width: 0; width: 100%; background: #f4f8f4; }.is-floating .blog-lab-mobile-tabs { display: flex; justify-content: center; gap: 24px; height: 44px; align-items: center; color: #315f43; background: white; }.is-floating .blog-lab-content { height: calc(100% - 44px); }.is-floating:has(.show-page) { inset: 0 0 auto; height: 44px; }.blog-lab-content.show-page { display: none; }.blog-lab-launch { right: 14px; bottom: 14px; } }
</style>
