<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, ref, watch } from "vue";
import LabIcon from "./LabIcon.vue";
import { type CodeLabExample, type CodeLabLanguage } from "./examples";
import { blankTemplate, codeTemplates, type CodeTemplate } from "./templates";
import { LIMITS, byteLength, localRuntimeOrigin, type RunStatus } from "./contracts";
import { RunnerBridge } from "./runnerBridge";
import { readCodeDraft, saveCodeDraft } from "./sessionDraft";

const CodeLabEditor = defineAsyncComponent(() => import("./CodeLabEditor.vue"));
const props = withDefaults(defineProps<{ initialExample?: CodeLabExample; examples?: CodeLabExample[]; runtimeOrigin?: string; allowedLanguages?: CodeLabLanguage[]; beforeRun?: () => Promise<void>; draftScope?: string; ownerScope?: string; defaultLanguage?: CodeLabLanguage; disabledReason?: string }>(), { examples: () => [], allowedLanguages: () => ["python", "javascript"], ownerScope: "preview", defaultLanguage: "python", disabledReason: "" });
const emit = defineEmits<{ close: []; loaded: [id: string] }>();
const ownerScope = props.ownerScope;
const activeKey = `scratch:${ownerScope}:active`;
const savedLanguage = readCodeDraft(activeKey)?.code;
const initialLanguage = savedLanguage === "python" || savedLanguage === "javascript" ? savedLanguage : props.defaultLanguage;
const current = ref<CodeLabExample>(props.initialExample || blankTemplate(initialLanguage));
const articleMode = ref(Boolean(props.initialExample));
let articleScope = props.draftScope;
const templatesOpen = ref(!props.initialExample);
const candidate = ref<CodeTemplate>();
const templateVersion = ref<number | undefined>();
const visibleTemplates = computed(() => codeTemplates.filter(item => item.language === current.value.language));
const code = ref(current.value.code);
const stdin = ref(current.value.stdin);
const expanded = ref(false);
const inputOpen = ref(true);
const activeOutput = ref<"stdout" | "stderr">("stdout");
const status = ref<RunStatus>("idle");
const busy = computed(() => status.value === "loading" || status.value === "running");
const duration = ref<number | null>(null);
const bridge = new RunnerBridge();
let runGeneration = 0;
const stdout = ref("");
const stderr = ref("");
const notice = ref("");
const pending = ref<null | (() => void)>(null);
const storageWarning = ref("");
let allowPersist = true;
const storageKey = () => articleMode.value ? articleScope ? `${articleScope}:${current.value.id}` : "" : `scratch:${ownerScope}:${current.value.language}`;
function restore() {
  const cached = storageKey() ? readCodeDraft(storageKey()) : null;
  if (!cached) return;
  if (!articleMode.value) {
    current.value = codeTemplates.find(item => item.language === current.value.language && item.id === cached.sourceId) || blankTemplate(current.value.language);
    templateVersion.value = cached.templateVersion;
  }
  code.value = cached.code; stdin.value = cached.stdin;
}
const initialCache = storageKey() ? readCodeDraft(storageKey()) : null;
if (initialCache) restore();
let saveTimer: ReturnType<typeof setTimeout> | undefined;
const memory = new Map<string, { example: CodeLabExample; code: string; stdin: string; version?: number }>();
function persist() {
  if (!allowPersist) return;
  if (byteLength(code.value) <= LIMITS.code_bytes && byteLength(stdin.value) <= LIMITS.stdin_bytes) {
    memory.delete(storageKey());
    memory.set(storageKey(), { example: current.value, code: code.value, stdin: stdin.value, version: templateVersion.value });
    let size = Array.from(memory.values()).reduce((sum, item) => sum + byteLength(item.code + item.stdin), 0);
    while (memory.size > 20 || size > 2 * 1024 * 1024) {
      const key = memory.keys().next().value!; const item = memory.get(key)!;
      size -= byteLength(item.code + item.stdin); memory.delete(key);
    }
  }
  if (storageKey() && !saveCodeDraft(storageKey(), code.value, stdin.value, { sourceId: current.value.id, templateVersion: templateVersion.value })) storageWarning.value = "暂存不可用或内容超过上限；当前修改仅保留在页面内，请及时复制。";
  if (!articleMode.value) saveCodeDraft(activeKey, current.value.language, "");
}
function onAccessChanged(event: Event) {
  if (!(event as CustomEvent<string>).detail) { allowPersist = false; if (saveTimer) clearTimeout(saveTimer); stop(); }
}
window.addEventListener("blog-access-changed", onAccessChanged);
watch([code, stdin], () => { if (saveTimer) clearTimeout(saveTimer); saveTimer = setTimeout(persist, 250); });
let noticeTimer: ReturnType<typeof setTimeout> | undefined;
const dirty = computed(() => code.value !== current.value.code || stdin.value !== current.value.stdin);
const lineCount = computed(() => code.value.split("\n").length);
const statusText = computed(() => ({ idle: "准备就绪", loading: "加载运行环境…", running: "运行中…", success: "运行完成", code_error: "代码错误", timed_out: "运行超时", stopped: "已停止", output_limited: "输出超限", load_error: "加载失败", runtime_error: "运行环境异常" })[status.value]);

function clearOutput() { stdout.value = ""; stderr.value = ""; duration.value = null; status.value = "idle"; activeOutput.value = "stdout"; }
function stop() { runGeneration++; bridge.stop(); if (busy.value) status.value = "stopped"; }
function applyExample(example: CodeLabExample, restoreDraft = true, isArticle = true, scope = props.draftScope) {
  if (saveTimer) clearTimeout(saveTimer); persist();
  stop();
  articleMode.value = isArticle;
  articleScope = scope;
  current.value = example;
  templateVersion.value = isArticle ? undefined : (example as CodeTemplate).version;
  code.value = example.code;
  stdin.value = example.stdin;
  if (restoreDraft) {
    const cached = memory.get(storageKey());
    if (cached) { current.value = cached.example; code.value = cached.code; stdin.value = cached.stdin; templateVersion.value = cached.version; }
    else restore();
  }
  candidate.value = undefined;
  templatesOpen.value = false;
  clearOutput();
  emit("loaded", example.id);
}
function replace(action: () => void) { if (dirty.value) pending.value = action; else action(); }
function loadExample(example: CodeLabExample) {
  if (articleMode.value && current.value.id === example.id && articleScope === props.draftScope) return;
  replace(() => applyExample(example));
}
function openScratchpad(language: CodeLabLanguage = articleMode.value ? (readCodeDraft(activeKey)?.code === "javascript" ? "javascript" : "python") : current.value.language) {
  if (!articleMode.value && current.value.language === language) return;
  applyExample(blankTemplate(language), true, false);
}
watch(() => props.defaultLanguage, language => {
  if (!savedLanguage && !articleMode.value && !dirty.value && current.value.id.endsWith("-blank")) applyExample(blankTemplate(language), true, false);
});
function useTemplate(template: CodeTemplate) { replace(() => applyExample(template, false, false)); }
function newBlank() { useTemplate(blankTemplate(current.value.language)); }
function confirmReplace() { const action = pending.value; pending.value = null; action?.(); }
function changeLanguage(event: Event) {
  const select = event.target as HTMLSelectElement;
  const requested = select.value as CodeLabLanguage;
  select.value = current.value.language;
  if (requested !== current.value.language) { applyExample(blankTemplate(requested), true, false); templatesOpen.value = true; }
}
async function runCode() {
  if (busy.value) return;
  if (props.disabledReason) return;
  clearOutput(); status.value = "loading";
  const generation = ++runGeneration;
  const snapshot = { code: code.value, stdin: stdin.value, language: current.value.language };
  try {
    await props.beforeRun?.();
    if (generation !== runGeneration) return;
    if (!props.allowedLanguages.includes(snapshot.language)) throw Error("当前工作空间或文章未允许这门语言");
    const origin = props.runtimeOrigin ?? localRuntimeOrigin();
    if (!origin) throw Error("运行环境尚未配置，请联系管理员");
    bridge.run({ origin, ...snapshot }, {
      started: () => { if (generation === runGeneration) status.value = "running"; },
      output: (stream, text) => { if (generation === runGeneration) { if (stream === "stdout") stdout.value += text; else stderr.value += text; } },
      finished: (result, error, elapsed) => {
        if (generation !== runGeneration) return;
        status.value = result; duration.value = elapsed;
        if (error) { stderr.value += (stderr.value ? "\n" : "") + error; activeOutput.value = "stderr"; }
        else if (!stdout.value && !stderr.value && result === "success") stdout.value = "运行完成，无输出";
        else if (!stdout.value && stderr.value) activeOutput.value = "stderr";
      },
    });
  } catch (error) {
    if (generation === runGeneration) { status.value = "load_error"; stderr.value = error instanceof Error ? error.message : "无法启动运行环境"; activeOutput.value = "stderr"; }
  }
}
async function copyCode() {
  try { await navigator.clipboard.writeText(code.value); notice.value = "代码已复制"; }
  catch { notice.value = "未能访问剪贴板，请在编辑器内选择并复制"; }
  if (noticeTimer) clearTimeout(noticeTimer);
  noticeTimer = setTimeout(() => { notice.value = ""; }, 2800);
}
function close() { stop(); expanded.value = false; emit("close"); }
function onKeydown(event: KeyboardEvent) {
  if (event.key === "Escape") {
    if (pending.value) pending.value = null;
    else if (expanded.value) expanded.value = false;
  }
}
onBeforeUnmount(() => { stop(); if (saveTimer) clearTimeout(saveTimer); persist(); if (noticeTimer) clearTimeout(noticeTimer); window.removeEventListener("blog-access-changed", onAccessChanged); });
defineExpose({ loadExample, openScratchpad, stop, clearOutput, isArticle: articleMode });
</script>

<template>
  <section class="lab-panel" :class="{ 'is-expanded': expanded }" aria-label="代码实验台" @keydown="onKeydown">
    <header class="lab-heading">
      <div class="lab-heading-title"><span class="lab-logo"><LabIcon name="code" :size="20" /></span><div><h2>代码实验台</h2><p>把读到的知识，变成一次尝试</p></div></div>
      <div class="lab-heading-actions">
        <span class="lab-preview-badge">浏览器运行</span>
        <button class="lab-icon-button" type="button" :aria-label="expanded ? '退出展开' : '展开实验台'" :title="expanded ? '退出展开' : '展开实验台'" :aria-pressed="expanded" @click="expanded = !expanded"><LabIcon :name="expanded ? 'shrink' : 'expand'" :size="17" /></button>
        <button class="lab-icon-button" type="button" aria-label="关闭实验台" title="关闭实验台" @click="close"><LabIcon name="close" :size="18" /></button>
      </div>
    </header>

    <div class="lab-source"><LabIcon name="book" :size="15" /><span>{{ articleMode ? '来自文章' : '自由练习' }}</span><strong>{{ current.title }}</strong><span v-if="dirty" class="lab-edited">已修改</span><button v-if="articleMode" type="button" class="lab-clear" @click="openScratchpad()">返回自由练习</button></div>
    <div class="lab-template-actions"><button type="button" :aria-expanded="templatesOpen" @click="templatesOpen = !templatesOpen">选择模板</button><button type="button" @click="newBlank">新建空白</button><span>先编写，再运行</span></div>
    <section v-if="templatesOpen" class="lab-templates" aria-label="代码模板">
      <div class="lab-template-choices"><button v-for="item in visibleTemplates" :key="item.id" type="button" :aria-pressed="candidate?.id === item.id" @click="candidate = item">{{ item.title }}</button></div>
      <template v-if="candidate"><p>{{ candidate.description }}</p><pre class="lab-template-code">{{ candidate.code || '空白文件，直接输入你的代码。' }}</pre><div class="lab-template-sample"><span>示例输入</span><pre>{{ candidate.stdin || '无需输入' }}</pre><span>示例输出（说明）</span><pre>{{ candidate.sampleOutput }}</pre></div><button type="button" class="lab-use-template" @click="useTemplate(candidate)">使用此模板</button></template>
      <p v-else>可直接在下方编写，或选择一个模板查看代码和输入示例。</p>
    </section>
    <p v-if="!articleMode && templateVersion && templateVersion !== (current as CodeTemplate).version" class="lab-footer" role="status">模板已有新版本，当前修改已保留。可通过恢复模板采用新版。</p>

    <div class="lab-code-toolbar">
      <div class="lab-file"><span class="lab-file-mark">{{ current.language === 'python' ? 'Py' : 'JS' }}</span><span>{{ current.language === 'python' ? 'main.py' : 'main.js' }}</span><i v-if="dirty" aria-label="有未恢复的修改" /></div>
      <div class="lab-code-tools">
        <label class="lab-language"><span class="sr-only">运行语言</span><select :value="current.language" aria-label="运行语言" @change="changeLanguage"><option v-for="language in (['python', 'javascript'] as const)" :key="language" :value="language">{{ language === "python" ? "Python" : "JavaScript" }}</option></select><LabIcon name="down" :size="13" /></label>
        <button type="button" class="lab-icon-button" :aria-label="articleMode ? '恢复示例' : '恢复模板'" title="恢复当前起点" @click="replace(() => applyExample(current, false, articleMode))"><LabIcon name="reset" :size="16" /></button>
        <button type="button" class="lab-icon-button" aria-label="复制代码" title="复制代码" @click="copyCode"><LabIcon name="copy" :size="16" /></button>
      </div>
    </div>

    <div class="lab-editor-surface"><CodeLabEditor v-model="code" :language="current.language" @run="runCode" /></div>
    <div class="lab-editor-status"><span>{{ lineCount }} 行 <span aria-hidden="true">·</span> UTF-8</span><span>Esc 后按 Tab 可移出编辑器</span></div>

    <section class="lab-input-section">
      <button class="lab-section-heading" type="button" :aria-expanded="inputOpen" @click="inputOpen = !inputOpen"><span><LabIcon name="terminal" :size="16" />标准输入 <small>STDIN</small></span><LabIcon :name="inputOpen ? 'down' : 'chevron'" :size="14" /></button>
      <div v-show="inputOpen" class="lab-input-body"><textarea v-model="stdin" aria-label="标准输入" rows="2" spellcheck="false" placeholder="运行前填写程序需要的输入，每行一个值…" /></div>
    </section>

    <div class="lab-runbar">
      <div><button class="lab-run-button" type="button" :disabled="busy || !!disabledReason || !allowedLanguages.includes(current.language)" @click="runCode"><LabIcon name="play" :size="15" />{{ busy ? statusText : '运行' }}</button><button v-if="busy" class="lab-stop-button" type="button" @click="stop"><LabIcon name="stop" :size="13" />停止</button><kbd v-else>Ctrl / ⌘ ↵</kbd></div>
      <span class="lab-run-limit"><LabIcon name="clock" :size="14" />{{ LIMITS.execution_ms / 1000 }} 秒 / 次</span>
    </div>
    <p v-if="disabledReason || !allowedLanguages.includes(current.language)" class="lab-footer" role="status">{{ disabledReason || '此语言当前未获运行授权；代码已保留，可切换语言或联系管理员。' }}</p>

    <section class="lab-output-section" aria-label="运行输出">
      <div class="lab-output-toolbar"><div class="lab-output-tabs" role="tablist" aria-label="输出类型"><button id="lab-stdout-tab" role="tab" type="button" :aria-selected="activeOutput === 'stdout'" aria-controls="lab-output" :class="{ active: activeOutput === 'stdout' }" @click="activeOutput = 'stdout'">输出<span v-if="stdout" class="lab-tab-count">1</span></button><button id="lab-stderr-tab" role="tab" type="button" :aria-selected="activeOutput === 'stderr'" aria-controls="lab-output" :class="{ active: activeOutput === 'stderr' }" @click="activeOutput = 'stderr'">错误<span v-if="stderr" class="lab-tab-count error">1</span></button></div><button class="lab-clear" type="button" :disabled="busy" @click="clearOutput">清空</button></div>
      <div id="lab-output" class="lab-output-content" role="tabpanel" :aria-labelledby="activeOutput === 'stdout' ? 'lab-stdout-tab' : 'lab-stderr-tab'" tabindex="0">
        <pre v-if="activeOutput === 'stdout' ? stdout : stderr" :class="{ 'is-error': activeOutput === 'stderr' }">{{ activeOutput === 'stdout' ? stdout : stderr }}</pre>
        <div v-else class="lab-output-empty"><LabIcon name="terminal" :size="25" /><strong>{{ busy ? statusText : activeOutput === 'stderr' ? '暂无错误信息' : '准备好，试一试' }}</strong><span>{{ activeOutput === 'stdout' ? '点击「运行」查看代码的实际输出' : '错误和超时信息会显示在这里' }}</span></div>
      </div>
      <div class="lab-output-status" aria-live="polite"><span :class="['lab-state', status]"><LabIcon v-if="status === 'success'" name="check" :size="14" /><i v-else />{{ statusText }}</span><span v-if="duration !== null">{{ duration }} ms</span></div>
    </section>

    <footer class="lab-footer"><LabIcon name="bulb" :size="15" /><span>代码在浏览器隔离环境中运行；不支持 Node.js、外网请求或任意安装包。</span></footer>
    <p v-if="storageWarning" class="lab-footer" role="status">{{ storageWarning }}</p>
    <div v-if="pending" class="lab-replace-prompt" role="alert"><strong>保留你刚刚的修改？</strong><p>此操作会替换当前代码和输入。</p><div><button type="button" @click="pending = null">保留编辑</button><button type="button" class="confirm" @click="confirmReplace">替换内容</button></div></div>
    <div v-if="notice" class="lab-notice" role="status">{{ notice }}</div>
  </section>
</template>

<style scoped>
.lab-template-actions { display: flex; align-items: center; flex-wrap: wrap; gap: 8px; padding: 10px 18px; border-bottom: 1px solid #dfe6e2; }
.lab-template-actions button, .lab-template-choices button, .lab-use-template { border: 1px solid #cbded1; border-radius: 5px; background: #f0f7f2; color: #285d44; padding: 6px 10px; }
.lab-template-actions span { margin-left: auto; font-size: 12px; color: #7b8c81; }
.lab-templates { padding: 12px 18px; background: #f7faf7; border-bottom: 1px solid #dfe6e2; }
.lab-template-choices { display: flex; gap: 8px; flex-wrap: wrap; }
.lab-template-choices button[aria-pressed=true] { background: #285d44; color: white; }
.lab-templates p { color: #667c6c; line-height: 1.6; font-size: 13px; }
.lab-template-code { max-height: 150px; overflow: auto; padding: 12px; background: #edf2ee; border-radius: 6px; font: 12px/1.6 monospace; white-space: pre; }
.lab-template-sample { display: grid; grid-template-columns: 1fr 1fr; gap: 4px 12px; font-size: 12px; color: #6b7d71; }
.lab-template-sample pre { margin: 0 0 10px; grid-row: 2; color: #284e37; white-space: pre-wrap; }
.lab-panel { --lab-border: #dfe6e2; position: relative; display: flex; flex-direction: column; height: 100%; min-height: 680px; min-width: 0; color: #243b31; background: #fff; border: 1px solid var(--lab-border); border-radius: 12px; overflow: auto; box-shadow: 0 6px 24px #183e2f06; font-size: 14px; }
.lab-panel.is-expanded { position: fixed; inset: 20px; z-index: 1100; height: auto; min-height: 0; box-shadow: 0 0 0 100vmax #10291fc2; }
.lab-panel button, .lab-panel select, .lab-panel textarea { font: inherit; }
.lab-panel button { cursor: pointer; }
.lab-panel button:disabled { cursor: default; opacity: .5; }
.lab-panel button:focus-visible, .lab-panel select:focus-visible, .lab-panel textarea:focus-visible { outline: 2px solid #79bba0; outline-offset: 3px; }
.lab-heading { min-height: 70px; flex-shrink: 0; display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 13px 20px; border-bottom: 1px solid var(--lab-border); }
.lab-heading-title { display: flex; align-items: center; gap: 11px; }
.lab-logo { display: grid; place-items: center; width: 35px; height: 35px; background: #eaf3ee; color: #286447; border-radius: 9px; }
.lab-heading h2 { margin: 0; font-size: 17px; letter-spacing: .3px; font-weight: 650; }
.lab-heading p { margin: 5px 0 0; color: #7b8c81; font-size: 12px; }
.lab-heading-actions { display: flex; align-items: center; gap: 5px; }
.lab-preview-badge { font-size: 12px; color: #67796f; background: #f0f4f1; border: 1px solid #e1e8e3; border-radius: 4px; padding: 3px 6px; margin-right: 5px; white-space: nowrap; }
.lab-icon-button { display: inline-grid; place-items: center; height: 30px; width: 29px; padding: 0; color: #819187; background: transparent; border: 0; border-radius: 5px; }
.lab-icon-button:hover { color: #315b43; background: #edf4ee; }
.lab-source { display: flex; align-items: center; gap: 8px; padding: 11px 19px; background: #f6f9f7; color: #819085; font-size: 12px; border-bottom: 1px solid var(--lab-border); min-width: 0; }
.lab-source strong { color: #4c6858; font-weight: 500; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.lab-edited { margin-left: auto; color: #9a7b36; white-space: nowrap; }
.lab-code-toolbar { display: flex; align-items: center; justify-content: space-between; padding: 0 14px 0 20px; height: 46px; flex-shrink: 0; background: #1e2b25; color: #c5d5cb; border-bottom: 1px solid #304037; }
.lab-file { height: 100%; display: flex; align-items: center; gap: 9px; border-bottom: 2px solid #8fbaa1; font: 13px var(--font-mono); }
.lab-file-mark { font-size: 12px; color: #c9bb83; }
.lab-file i { width: 6px; height: 6px; background: #baa675; border-radius: 50%; }
.lab-code-tools { display: flex; align-items: center; gap: 4px; }
.lab-code-tools .lab-icon-button { color: #8fa79a; }
.lab-code-tools .lab-icon-button:hover { background: #2c4135; color: #d3e9dd; }
.lab-language { display: flex; align-items: center; gap: 4px; margin-right: 7px; }
.lab-language select { appearance: none; border: 0; color: #b9cfc1; background: #1e2b25; font-size: 14px; padding: 6px 2px; cursor: pointer; }
.lab-editor-surface { flex: 1 1 340px; min-height: 210px; overflow: hidden; background: #192321; }
.lab-editor-status { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 5px 18px; background: #1e2b25; color: #8ca194; font-size: 12px; }
.lab-editor-status span span { margin: 0 6px; }
.lab-input-section { border-bottom: 1px solid var(--lab-border); }
.lab-section-heading { display: flex; align-items: center; justify-content: space-between; width: 100%; border: 0; padding: 11px 19px 8px; background: #fff; color: #45634f; font-size: 14px !important; }
.lab-section-heading > span { display: inline-flex; align-items: center; gap: 8px; }
.lab-section-heading small { font-size: 12px; color: #87988c; font-family: var(--font-mono); margin-left: 3px; }
.lab-input-body { padding: 0 19px 12px; }
.lab-input-body textarea { width: 100%; box-sizing: border-box; height: 54px; resize: vertical; min-height: 46px; max-height: 140px; padding: 8px 11px; font-family: var(--font-mono); color: #365041; background: #f8faf8; border: 1px solid #dfe7e1; border-radius: 5px; line-height: 1.5; }
.lab-runbar { display: flex; align-items: center; justify-content: space-between; padding: 12px 19px; border-bottom: 1px solid var(--lab-border); }
.lab-runbar > div { display: flex; align-items: center; gap: 12px; }
.lab-run-button { display: inline-flex; align-items: center; justify-content: center; gap: 7px; padding: 9px 16px; border: 1px solid #275b43; border-radius: 6px; background: #275b43; color: #fff; font-size: 14px !important; font-weight: 600 !important; }
.lab-run-button:hover { background: #1b4934; }
.lab-stop-button { display: flex; align-items: center; gap: 6px; padding: 8px; border: 1px solid #e7c9c3; border-radius: 5px; background: #fff7f5; color: #a75e50; font-size: 12px !important; }
.lab-runbar kbd { color: #8b998e; font: 13px var(--font-mono); }
.lab-run-limit { display: flex; align-items: center; gap: 5px; font-size: 12px; color: #8a978c; }
.lab-output-section { flex: 0 0 auto; }
.lab-output-toolbar { display: flex; align-items: center; justify-content: space-between; padding: 0 19px; height: 41px; border-bottom: 1px solid #edf1ed; }
.lab-output-tabs { height: 100%; display: flex; gap: 23px; }
.lab-output-tabs button { display: flex; align-items: center; gap: 6px; padding: 0 1px; color: #8c978e; background: none; border: 0; border-bottom: 2px solid transparent; font-size: 12px; }
.lab-output-tabs button.active { color: #315f44; border-bottom-color: #315f44; font-weight: 600; }
.lab-tab-count { border-radius: 3px; background: #e9f2ec; padding: 0 4px; font-size: 12px; color: #50755e; }
.lab-tab-count.error { color: #a95b49; background: #fbefeb; }
.lab-clear { border: 0; background: none; color: #8a968d; font-size: 13px !important; padding: 6px 0 6px 12px; }
.lab-output-content { min-height: 90px; height: 110px; overflow: auto; padding: 12px 19px; background: #fcfdfc; }
.lab-output-content pre { margin: 0; color: #395e47; white-space: pre-wrap; overflow-wrap: anywhere; font: 13px/1.85 var(--font-mono); }
.lab-output-content pre.is-error { color: #ab6759; }
.lab-output-empty { height: 100%; display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 5px; color: #809a86; }
.lab-output-empty strong { font-size: 12px; font-weight: 500; color: #7d9383; }
.lab-output-empty span { font-size: 12px; color: #758b7a; }
.lab-output-status { display: flex; align-items: center; justify-content: space-between; gap: 10px; border-top: 1px solid #edf1ed; padding: 8px 19px; font-size: 12px; }
.lab-state { display: inline-flex; align-items: center; gap: 6px; color: #7d9282; }
.lab-state i { width: 5px; height: 5px; border-radius: 50%; background: #89a592; }
.lab-state.success { color: #3b8055; }.lab-state.code_error, .lab-state.timed_out, .lab-state.runtime_error, .lab-state.load_error, .lab-state.output_limited { color: #aa7150; }
.lab-state.running i { animation: lab-pulse 1s infinite; }
.lab-output-status label { display: inline-flex; align-items: center; gap: 5px; color: #85978b; }
.lab-output-status select { appearance: none; background: transparent; color: #5b7463; border: none; font-size: 12px; padding: 0 2px; cursor: pointer; }
.lab-footer { flex-shrink: 0; display: flex; gap: 7px; align-items: flex-start; padding: 9px 19px; background: #f3f7f4; color: #718676; font-size: 12px; line-height: 1.6; border-top: 1px solid #e8eee9; }
.lab-footer svg { flex-shrink: 0; margin-top: 1px; }
.lab-replace-prompt { position: absolute; left: 20px; right: 20px; top: 100px; padding: 20px; background: #fff; border: 1px solid #d2dfd5; border-radius: 9px; box-shadow: 0 12px 50px #142b2f50; z-index: 4; }
.lab-replace-prompt strong { font-size: 15px; }.lab-replace-prompt p { margin: 9px 0 16px; font-size: 13px; color: #6f8175; }
.lab-replace-prompt > div { display: flex; justify-content: flex-end; gap: 8px; }.lab-replace-prompt button { padding: 7px 11px; background: #fff; border: 1px solid #d4ded7; border-radius: 5px; color: #58715f; font-size: 13px; }.lab-replace-prompt .confirm { background: #275b43; color: #fff; border-color: #275b43; }
.lab-notice { position: absolute; top: 129px; right: 16px; padding: 9px 14px; background: #e5f3e9; color: #2c6841; border-radius: 6px; box-shadow: 0 4px 20px #132f2430; font-size: 12px; }
.sr-only { position: absolute; width: 1px; height: 1px; margin: -1px; overflow: hidden; clip: rect(0,0,0,0); }
@keyframes lab-pulse { 50% { opacity: .35; } }
@media (max-width: 600px) { .lab-heading { padding: 14px; }.lab-heading p { font-size: 12px; }.lab-heading-title { gap: 8px; }.lab-preview-badge { display: none; }.lab-source { padding-left: 14px; }.lab-runbar { padding: 12px 14px; }.lab-runbar kbd { display: none; }.lab-editor-status { font-size: 12px; padding-inline: 12px; }.lab-panel.is-expanded { inset: 8px; }.lab-footer { font-size: 12px; } }
@media (prefers-reduced-motion: reduce) { .lab-state.running i { animation: none; } }
</style>
