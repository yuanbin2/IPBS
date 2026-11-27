<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from "vue";
import CodeLabPanel from "../features/blog/code-lab/CodeLabPanel.vue";
import LabIcon from "../features/blog/code-lab/LabIcon.vue";
import { demoExamples, type CodeLabExample, type CodeLabLanguage } from "../features/blog/code-lab/examples";

const panel = ref<InstanceType<typeof CodeLabPanel>>();
const articleLanguage = ref<CodeLabLanguage>("python");
const articleExample = computed(() => demoExamples.find((example) => example.language === articleLanguage.value)!);
const activeTab = ref<"article" | "lab">("article");
const labOpen = ref(true);
const showSettings = ref(false);
const enabled = ref(true);
const categories = ["算法与数据结构", "Python 入门", "JavaScript", "随笔杂记"];
const selectedCategory = ref(categories[0]);
const allowedCategories = ref(categories.slice(0, 3));
const available = computed(() => enabled.value && allowedCategories.value.includes(selectedCategory.value));
const numbers = [2, 5, 8, 12, 16, 23, 38, 56, 72, 91];
const activeSection = ref("idea");
const oldTitle = document.title;
let readingScroll = 0;

watch(activeTab, async (tab, previous) => {
  if (!window.matchMedia("(max-width: 1050px)").matches) return;
  if (previous === "article") readingScroll = window.scrollY;
  await nextTick();
  window.scrollTo({ top: tab === "article" ? readingScroll : 0, behavior: "auto" });
});
watch(available, (value) => { if (!value) panel.value?.stop(); });

function loadExample(example: CodeLabExample) {
  if (!available.value) return;
  labOpen.value = true;
  activeTab.value = "lab";
  // The panel is retained with v-show, so switching reading modes preserves edits.
  panel.value?.loadExample(example);
}
function closeLab() { labOpen.value = false; activeTab.value = "article"; }
function toggleCategory(category: string) {
  if (allowedCategories.value.includes(category)) allowedCategories.value = allowedCategories.value.filter((item) => item !== category);
  else allowedCategories.value = [...allowedCategories.value, category];
}
function goToSection(id: string) {
  activeSection.value = id;
  document.getElementById(`preview-${id}`)?.scrollIntoView({ behavior: "smooth", block: "start" });
}
onMounted(() => { document.title = "代码实验台 · 运行体验"; });
onBeforeUnmount(() => { document.title = oldTitle; });
</script>

<template>
  <div class="code-lab-preview" :class="{ 'is-lab-tab': activeTab === 'lab', 'lab-is-closed': !labOpen }">
    <header class="preview-topbar">
      <RouterLink to="/blog" class="preview-brand"><span><LabIcon name="book" :size="20" /></span><strong>知行</strong><i /><small>技术博客</small></RouterLink>
      <nav aria-label="博客导航"><RouterLink to="/blog">文章</RouterLink><RouterLink to="/blog/collections">领域目录</RouterLink><span class="preview-nav-current">代码实验台<small>PLAYGROUND</small></span></nav>
      <RouterLink to="/blog" class="preview-back"><LabIcon name="back" :size="15" />返回博客</RouterLink>
    </header>

    <div class="preview-context-bar">
      <div class="preview-breadcrumb"><LabIcon name="folder" :size="15" /><span>文章</span><LabIcon name="chevron" :size="12" /><label><span class="sr-only">预览文章分类</span><select v-model="selectedCategory" aria-label="预览文章分类"><option v-for="category in categories" :key="category">{{ category }}</option></select><LabIcon name="down" :size="12" /></label><LabIcon name="chevron" :size="12" /><span class="preview-current-title">二分查找</span></div>
      <div class="preview-context-actions"><span class="preview-scope"><i :class="{ disabled: !available }" />{{ available ? '此示例分类已启用实验台' : '此示例分类实验台已关闭' }}</span><button class="preview-config-button" type="button" :aria-expanded="showSettings" @click="showSettings = !showSettings"><LabIcon name="settings" :size="16" />预览配置</button></div>
      <section v-if="showSettings" class="preview-settings" aria-label="分类配置预览">
        <div><h2>实验台配置</h2><button type="button" aria-label="关闭预览配置" @click="showSettings = false"><LabIcon name="close" :size="17" /></button></div>
        <p>仅用于体验界面，不会保存到系统。</p>
        <label class="preview-master-switch"><span>启用代码实验台</span><input v-model="enabled" type="checkbox" role="switch" aria-label="启用代码实验台" /></label>
        <span class="preview-settings-label">允许使用的文章分类</span>
        <label v-for="category in categories" :key="category" class="preview-category-option"><input type="checkbox" :checked="allowedCategories.includes(category)" :disabled="!enabled" @change="toggleCategory(category)" /><span>{{ category }}</span></label>
        <div class="preview-settings-note"><LabIcon name="bulb" :size="15" />可切换上方文章分类，查看开启与关闭效果。</div>
      </section>
    </div>

    <div class="preview-mobile-tabs" role="tablist" aria-label="阅读与实验台"><button type="button" role="tab" :aria-selected="activeTab === 'article'" @click="activeTab = 'article'"><LabIcon name="book" :size="16" />阅读文章</button><button type="button" role="tab" :aria-selected="activeTab === 'lab'" @click="activeTab = 'lab'; labOpen = true"><LabIcon name="code" :size="17" />代码实验台</button></div>

    <main class="preview-layout" :class="{ 'without-lab': !labOpen }">
      <aside class="preview-outline" aria-label="本文目录">
        <div class="preview-outline-label"><LabIcon name="book" :size="14" />本文目录</div>
        <button v-for="item in [{ id: 'idea', title: '理解二分查找' }, { id: 'code', title: '动手实现' }, { id: 'try', title: '换个输入试试' }, { id: 'complexity', title: '复杂度与边界' }]" :key="item.id" type="button" :class="{ active: activeSection === item.id }" @click="goToSection(item.id)">{{ item.title }}</button>
        <div class="preview-outline-note"><span>边读 · 边写 · 边验证</span><p>理解，始于亲手尝试。</p></div>
      </aside>

      <article class="preview-article">
        <div class="preview-article-eyebrow"><span>{{ selectedCategory }}</span><i /><span><LabIcon name="code" :size="14" />交互式阅读</span></div>
        <h1>二分查找：<br />把搜索范围缩小一半</h1>
        <p class="preview-deck">从一个有序数组开始，理解二分查找的思路，<br class="preview-desktop-br" />再亲手写下代码，验证每一次边界移动。</p>
        <div class="preview-byline"><span class="preview-avatar">知</span><div><strong>知行笔记</strong><span>2026 年 11 月 26 日</span></div><span class="preview-reading-time"><LabIcon name="clock" :size="14" />6 分钟阅读</span><span class="preview-sample-label">示例文章</span></div>
        <div class="preview-article-tags"><span># 算法基础</span><span># 二分查找</span><span># Python</span></div>

        <div class="preview-reading-tip"><span><LabIcon name="code" :size="20" /></span><div><strong>这篇文章，可以边读边试。</strong><p>将代码载入右侧实验台，修改输入，探索不同的结果。</p></div><button v-if="!labOpen" type="button" @click="labOpen = true">打开实验台</button></div>

        <section id="preview-idea" class="preview-article-section">
          <h2><span />理解二分查找</h2>
          <p>假设有一个从小到大排列的数组，要找到数字 <code>23</code>。逐个比较当然可行，但我们还可以更快一点。</p>
          <p>每次取搜索区间的中间元素：目标更大，就去右半边；目标更小，就去左半边。<strong>每一次比较，都排除一半的可能。</strong></p>
          <figure class="preview-algorithm">
            <figcaption><span>在有序数组中查找</span><strong>target = 23</strong></figcaption>
            <div class="preview-array"><div v-for="(number, index) in numbers" :key="number" :class="{ middle: index === 4, target: index === 5, muted: index < 4 }"><span>{{ number }}</span><small>{{ index }}</small></div></div>
            <div class="preview-array-caption"><span><i />中间值 16</span><span>23 &gt; 16，继续查找右半区间</span></div>
          </figure>
        </section>

        <section id="preview-code" class="preview-article-section">
          <h2><span />动手实现</h2>
          <p>用 <code>left</code> 和 <code>right</code> 记录当前区间。当两个边界相遇或交叉时，查找结束。</p>
          <div class="preview-article-code">
            <div class="preview-snippet-toolbar"><div><button v-for="language in (['python', 'javascript'] as const)" :key="language" type="button" :class="{ active: articleLanguage === language }" @click="articleLanguage = language">{{ language === 'python' ? 'Python' : 'JavaScript' }}</button></div><button type="button" class="preview-load-code" :disabled="!available" @click="loadExample(articleExample)"><LabIcon name="play" :size="12" />载入实验台</button></div>
            <pre tabindex="0" aria-label="文章示例代码"><code>{{ articleExample.code }}</code></pre>
            <footer><span>{{ articleLanguage === 'python' ? 'main.py' : 'main.js' }}<i />完整单文件示例</span><span>索引从 0 开始</span></footer>
          </div>
        </section>

        <section id="preview-try" class="preview-article-section">
          <h2><span />换个输入试试</h2>
          <p>把示例载入实验台，观察输入区和输出区。以下几组输入，可以直接在实验台中验证：</p>
          <div class="preview-test-cases"><div><code>23</code><span>数组中间的元素</span><strong>索引 5</strong></div><div><code>2</code><span>数组的第一个元素</span><strong>索引 0</strong></div><div><code>10</code><span>数组中不存在的值</span><strong>返回 -1</strong></div></div>
          <div class="preview-question"><LabIcon name="bulb" :size="19" /><p><strong>想一想</strong>如果把 <code>left &lt;= right</code> 改成 <code>left &lt; right</code>，哪些测试可能失败？</p></div>
        </section>

        <section id="preview-complexity" class="preview-article-section"><h2><span />复杂度与边界</h2><p>搜索区间每轮减半，时间复杂度为 <code>O(log n)</code>，迭代实现只使用常数额外空间。真正需要注意的，是空数组、单元素数组，以及目标恰好落在左右边界的情况。</p><p class="preview-end-note">读完之后，不妨自己补充这些测试。能解释边界为什么正确，才算理解了这个算法。</p></section>
        <footer class="preview-article-footer"><LabIcon name="check" :size="17" /><span>阅读到这里，试着把理解写进代码。</span></footer>
      </article>

      <aside v-show="labOpen" class="preview-lab-column" aria-label="实验台区域">
        <div v-show="available" class="preview-live-lab"><CodeLabPanel ref="panel" :initial-example="demoExamples[0]" :examples="demoExamples" @close="closeLab" /></div>
        <div v-if="!available" class="preview-disabled-lab"><span><LabIcon name="code" :size="32" /></span><small>分类能力预览</small><h2>这个分类还没有开启实验台</h2><p>文章仍可正常阅读。你可以通过预览配置，选择哪些分类支持代码实验。</p><button type="button" @click="showSettings = true"><LabIcon name="settings" :size="16" />调整预览配置</button></div>
        <p class="preview-lab-caption"><LabIcon name="book" :size="14" />阅读不必停下，实验就在旁边。</p>
      </aside>
    </main>
  </div>
</template>

<style scoped>
.code-lab-preview { min-height: 100vh; background: #f8faf8; color: #293d30; --preview-green: #2b6147; }
.code-lab-preview button, .code-lab-preview select { font: inherit; }
.code-lab-preview button { cursor: pointer; }.code-lab-preview button:disabled { cursor: default; opacity: .5; }
.code-lab-preview button:focus-visible, .code-lab-preview a:focus-visible, .code-lab-preview select:focus-visible { outline: 2px solid #65a581; outline-offset: 4px; }
.preview-topbar { height: 69px; padding: 0 3.3%; display: flex; align-items: center; gap: 36px; border-bottom: 1px solid #e3eae3; background: #fff; }
.preview-brand { display: flex; align-items: center; gap: 10px; color: #2f533b; text-decoration: none; white-space: nowrap; }.preview-brand > span { display: grid; place-items: center; width: 33px; height: 33px; border: 1px solid #cddbd0; border-radius: 8px; background: #f1f7f2; }.preview-brand strong { font-size: 21px; letter-spacing: 3px; font-family: 'Songti SC', SimSun, serif; }.preview-brand i { width: 1px; height: 16px; background: #dce4de; margin: 0 3px; }.preview-brand small { font-size: 12px; letter-spacing: 1px; color: #829186; }
.preview-topbar nav { display: flex; align-items: center; align-self: stretch; gap: 31px; margin-left: 30px; }.preview-topbar nav a { display: flex; align-items: center; text-decoration: none; color: #829086; font-size: 13px; }.preview-topbar nav a:hover { color: #285c3c; }.preview-nav-current { display: flex; align-items: center; gap: 7px; border-bottom: 2px solid #3f7454; color: #365d43; font-size: 13px; }.preview-nav-current small { color: #83998b; background: #eef4ee; padding: 2px 4px; border-radius: 3px; font: 12px var(--font-mono); letter-spacing: .5px; }
.preview-back { display: flex; align-items: center; gap: 7px; color: #748a7b; text-decoration: none; margin-left: auto; font-size: 12px; }
.preview-context-bar { position: relative; max-width: 1600px; margin: auto; padding: 23px 3.3%; display: flex; justify-content: space-between; align-items: center; gap: 16px; }
.preview-breadcrumb { display: flex; align-items: center; gap: 10px; color: #7d8c80; font-size: 12px; }.preview-breadcrumb > svg:first-child { color: #91a293; }.preview-breadcrumb label { display: flex; gap: 3px; align-items: center; }.preview-breadcrumb select { appearance: none; color: #788b7d; background: none; border: 0; padding: 3px 0; font-size: 12px; cursor: pointer; }.preview-current-title { color: #4b6753; }
.preview-context-actions { display: flex; align-items: center; gap: 18px; }.preview-scope { display: flex; gap: 6px; align-items: center; color: #7e9684; font-size: 12px; }.preview-scope i { height: 5px; width: 5px; background: #75a581; border-radius: 50%; }.preview-scope i.disabled { background: #b5b9a7; }.preview-config-button { border: 1px solid #dbe5dc; border-radius: 5px; background: #fff; padding: 6px 9px; color: #6a836f; display: flex; align-items: center; gap: 6px; font-size: 12px !important; }
.preview-layout { display: grid; grid-template-columns: 155px minmax(0, 1fr) minmax(480px, .99fr); align-items: start; gap: 34px; max-width: 1600px; padding: 0 3.3% 60px; margin: auto; }.preview-layout.without-lab { grid-template-columns: 155px minmax(0, 760px); justify-content: center; }
.preview-outline { position: sticky; top: 32px; padding-top: 14px; }.preview-outline-label { display: flex; gap: 8px; align-items: center; color: #728676; margin-bottom: 22px; font-size: 12px; }.preview-outline > button { display: block; width: 100%; text-align: left; font-size: 12px; border: 0; border-left: 1px solid #dfe7df; padding: 10px 0 10px 17px; background: none; color: #91a193; line-height: 1.65; }.preview-outline > button.active { color: #39654a; font-weight: 600; border-left: 2px solid #477852; background: linear-gradient(90deg,#eaf1e9,transparent); }.preview-outline > button:hover { color: #386247; }.preview-outline-note { margin-top: 38px; padding-left: 17px; }.preview-outline-note span { font-size: 12px; color: #8fa08f; letter-spacing: 1px; }.preview-outline-note p { margin: 7px 0; font-size: 12px; color: #7d8c7e; }
.preview-article { min-width: 0; padding: 9px 8px 0 0; }.preview-article-eyebrow { display: flex; align-items: center; gap: 12px; margin-bottom: 19px; color: #7d9481; font-size: 12px; }.preview-article-eyebrow > span:first-child { padding: 4px 9px; border: 1px solid #dbe6dc; border-radius: 4px; color: #54795b; background: #edf4ed; }.preview-article-eyebrow > i { width: 3px; height: 3px; border-radius: 50%; background: #acb8ac; }.preview-article-eyebrow > span:last-child { display: flex; align-items: center; gap: 5px; }
.preview-article h1 { font-size: clamp(27px, 2.3vw, 38px); line-height: 1.5; font-weight: 650; letter-spacing: -.8px; color: #273f2d; margin: 0 0 16px; }.preview-deck { font-size: 16px; line-height: 1.95; color: #7d8f7e; margin: 0 0 22px; }
.preview-byline { display: flex; align-items: center; gap: 9px; color: #8c9c8d; }.preview-avatar { display: grid; place-items: center; width: 32px; height: 32px; border: 1px solid #dce6d9; border-radius: 50%; background: #e8f0e4; color: #728a61; font-family: SimSun,serif; font-size: 14px; }.preview-byline > div { display: flex; flex-direction: column; gap: 4px; }.preview-byline strong { font-size: 12px; color: #6d816f; font-weight: 500; }.preview-byline > div > span { font-size: 12px; color: #7a8c7c; }.preview-reading-time { display: flex; align-items: center; gap: 5px; font-size: 12px; margin-left: 15px; }.preview-sample-label { margin-left: auto; font-size: 12px; color: #9ba99d; border: 1px solid #e1e7df; padding: 3px 6px; border-radius: 4px; }
.preview-article-tags { display: flex; gap: 13px; font-size: 12px; color: #90a08f; margin: 20px 0 26px; }
.preview-reading-tip { display: flex; align-items: center; gap: 12px; border: 1px solid #dce8dd; border-left: 3px solid #8aaf8b; border-radius: 5px; padding: 15px 13px; background: #eef5ed; }.preview-reading-tip > span { color: #749679; flex-shrink: 0; }.preview-reading-tip strong { font-size: 12px; font-weight: 600; color: #607f60; }.preview-reading-tip p { font-size: 12px; line-height: 1.8; color: #8b9e88; margin: 6px 0 0; }.preview-reading-tip button { border: 1px solid #c7d9c6; border-radius: 5px; background: #fff; color: #64815e; padding: 7px; font-size: 12px; white-space: nowrap; margin-left: auto; }
.preview-article-section { margin-top: 32px; scroll-margin-top: 25px; }.preview-article-section h2 { display: flex; align-items: center; gap: 10px; margin: 0 0 17px; font-size: 20px; font-weight: 650; color: #344e39; letter-spacing: -.2px; }.preview-article-section h2 > span { width: 3px; height: 18px; background: #74996f; border-radius: 1px; }.preview-article-section p { margin: 12px 0; color: #718273; font-size: 16px; line-height: 1.95; }.preview-article-section p strong { font-weight: 600; color: #4a6750; }.preview-article-section p code { padding: 2px 5px; border: 1px solid #e3e9df; border-radius: 4px; color: #55775b; background: #f0f4ed; font: .88em var(--font-mono); }
.preview-algorithm { margin: 21px 0 0; border: 1px solid #e0e8dd; border-radius: 7px; background: #fff; padding: 18px 17px 14px; }.preview-algorithm figcaption { display: flex; align-items: center; justify-content: space-between; font-size: 12px; color: #94a08f; margin-bottom: 18px; }.preview-algorithm figcaption strong { font: 13px var(--font-mono); font-weight: 400; color: #73916c; background: #f1f6ed; padding: 4px 6px; border-radius: 3px; }.preview-array { display: grid; grid-template-columns: repeat(10,minmax(0,1fr)); gap: 4px; }.preview-array > div { min-width: 0; text-align: center; }.preview-array > div > span { display: grid; place-items: center; height: 34px; color: #698569; border: 1px solid #dce8d7; background: #f3f7ef; border-radius: 4px; font: 12px var(--font-mono); }.preview-array > div > small { display: block; margin-top: 6px; font-size: 12px; font-family: var(--font-mono); color: #b1baaa; }.preview-array > div.muted > span { color: #7c8d74; background: #fafbf8; border-color: #e9ede4; }.preview-array > div.middle > span { background: #e9efdc; border-color: #a3bc83; color: #5a7445; }.preview-array > div.target > span { border-color: #8aaa8c; color: #fff; background: #6f946d; }.preview-array-caption { display: flex; align-items: center; justify-content: space-between; gap: 10px; color: #71836a; font-size: 12px; margin-top: 14px; }.preview-array-caption > span:first-child { display: flex; align-items: center; gap: 5px; }.preview-array-caption i { height: 5px; width: 5px; background: #a0b77d; border-radius: 50%; }
.preview-article-code { border: 1px solid #dae4d8; border-radius: 7px; overflow: hidden; background: #223027; }.preview-snippet-toolbar { height: 40px; display: flex; justify-content: space-between; align-items: center; padding: 0 13px; background: #2a392e; border-bottom: 1px solid #3a4a3d; }.preview-snippet-toolbar > div { height: 100%; display: flex; gap: 17px; }.preview-snippet-toolbar > div button { padding: 0 1px; border: 0; border-bottom: 2px solid transparent; font: 13px var(--font-mono); color: #809989; background: none; }.preview-snippet-toolbar > div button.active { color: #c3d7c6; border-bottom-color: #9cba96; }.preview-load-code { display: flex; align-items: center; gap: 5px; padding: 4px 7px; border: 1px solid #58765b; border-radius: 4px; color: #aac6a6; background: #304733; font-size: 12px !important; }.preview-load-code:hover { background: #3a583e; }
.preview-article-code pre { max-height: 245px; overflow: auto; padding: 18px; margin: 0; color: #b4cdbb; tab-size: 4; font: 14px/1.9 var(--font-mono); }.preview-article-code code { font: inherit; }.preview-article-code footer { display: flex; justify-content: space-between; padding: 10px 14px; color: #7b9581; font-size: 12px; border-top: 1px solid #344739; background: #26382b; }.preview-article-code footer > span { display: flex; align-items: center; gap: 6px; }.preview-article-code footer i { width: 2px; height: 2px; border-radius: 50%; background: #829480; }
.preview-test-cases { background: #fff; border: 1px solid #e0e8dc; border-radius: 6px; overflow: hidden; margin-top: 18px; }.preview-test-cases > div { display: flex; align-items: center; gap: 15px; padding: 12px 15px; border-bottom: 1px solid #edf1e9; font-size: 12px; color: #8a9a83; }.preview-test-cases > div:last-child { border: 0; }.preview-test-cases code { min-width: 25px; font: 12px var(--font-mono); color: #5a7c56; }.preview-test-cases strong { margin-left: auto; font-size: 12px; color: #70926a; font-weight: 400; }.preview-question { display: flex; align-items: flex-start; gap: 11px; margin-top: 18px; padding: 16px; background: #f1f4e9; border-radius: 6px; color: #9aab77; }.preview-question > svg { flex-shrink: 0; margin-top: 3px; }.preview-question p { margin: 0; color: #8d9d7e; font-size: 12px; }.preview-question p strong { display: block; color: #7e926a; font-size: 12px; margin-bottom: 4px; }.preview-end-note { color: #8a9d83 !important; }.preview-article-footer { display: flex; align-items: center; justify-content: center; gap: 7px; border-top: 1px solid #e0e7db; margin-top: 38px; padding: 25px 0; color: #71846a; font-size: 12px; }
.preview-lab-column { position: sticky; top: 20px; min-width: 0; }.preview-live-lab { height: max(810px, calc(100dvh - 175px)); max-height: 1030px; }.preview-lab-caption { display: flex; align-items: center; justify-content: center; gap: 7px; color: #71866b; font-size: 12px; padding: 0; margin: 13px 0 0; letter-spacing: .4px; }
.preview-disabled-lab { display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 650px; padding: 40px; border: 1px dashed #d7e2d2; border-radius: 12px; text-align: center; background: #f3f7f0; }.preview-disabled-lab > span { display: grid; place-items: center; width: 64px; height: 64px; background: #e7f0e1; border-radius: 18px; color: #83a376; margin-bottom: 25px; }.preview-disabled-lab > small { color: #9baf8e; font-size: 12px; }.preview-disabled-lab h2 { font-size: 19px; color: #65875a; font-weight: 500; margin: 12px 0; }.preview-disabled-lab p { color: #99ab8e; font-size: 13px; line-height: 1.9; max-width: 300px; }.preview-disabled-lab button { display: flex; align-items: center; gap: 6px; color: #6e915e; padding: 9px 13px; border: 1px solid #cfdec5; border-radius: 6px; background: #fff; font-size: 12px; margin-top: 13px; }
.preview-settings { position: absolute; right: 3.3%; top: 64px; width: 300px; z-index: 20; background: #fff; border: 1px solid #d7e3d5; border-radius: 10px; padding: 20px; box-shadow: 0 12px 40px #283d2820; }.preview-settings > div:first-child { display: flex; align-items: center; justify-content: space-between; }.preview-settings h2 { margin: 0; font-size: 16px; color: #405b40; }.preview-settings > div:first-child button { border: 0; background: transparent; padding: 0; color: #8d9e88; }.preview-settings > p { font-size: 12px; color: #93a08c; margin: 10px 0 20px; }.preview-master-switch { display: flex; align-items: center; justify-content: space-between; padding-bottom: 18px; border-bottom: 1px solid #e6ede1; color: #6f8669; font-size: 13px; }.preview-settings input { accent-color: #47784a; width: 15px; height: 15px; cursor: pointer; }.preview-settings-label { display: block; font-size: 12px; color: #9cac91; margin: 17px 0 10px; }.preview-category-option { display: flex; align-items: center; gap: 9px; margin: 13px 0; font-size: 12px; color: #6c8365; }.preview-settings-note { display: flex; align-items: flex-start; gap: 7px; color: #91a684; font-size: 12px; line-height: 1.7; padding-top: 10px; }.preview-settings-note svg { flex-shrink: 0; }
.preview-mobile-tabs { display: none; }.sr-only { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0,0,0,0); }
@media (max-width: 1400px) { .preview-layout { grid-template-columns: minmax(0,1fr) minmax(450px,1fr); gap: 35px; padding-inline: 4%; }.preview-outline { display: none; }.preview-article { max-width: 620px; margin: 0 auto; width: 100%; }.preview-context-bar { padding-inline: 4%; }.preview-layout.without-lab { grid-template-columns: minmax(0,780px); } }
@media (max-width: 1050px) { .preview-topbar { padding: 0 22px; gap: 15px; }.preview-topbar nav { margin-left: 15px; gap: 20px; }.preview-layout { display: block; padding: 0 28px 40px; }.preview-article { max-width: 730px; padding-top: 10px; }.preview-context-bar { padding: 18px 28px; }.preview-mobile-tabs { position: sticky; top: 0; display: flex; align-items: center; justify-content: center; background: #f8faf8f5; backdrop-filter: blur(10px); border-bottom: 1px solid #e0e8dc; z-index: 10; margin-bottom: 24px; }.preview-mobile-tabs button { display: flex; align-items: center; gap: 7px; padding: 13px 25px; font-size: 13px; border: 0; border-bottom: 2px solid transparent; background: transparent; color: #91a58a; }.preview-mobile-tabs button[aria-selected=true] { color: #497147; border-bottom-color: #6f9263; }.preview-lab-column { display: none; position: static; max-width: 750px; margin: auto; }.is-lab-tab .preview-lab-column { display: block !important; }.is-lab-tab .preview-article { display: none; }.preview-live-lab { height: max(830px,calc(100dvh - 230px)); max-height: none; }.preview-article h1 { font-size: 34px; }.preview-scope { display: none; }.preview-disabled-lab { min-height: 500px; } }
@media (max-width: 600px) { .preview-topbar { height: 59px; padding: 0 18px; }.preview-brand { gap: 8px; }.preview-brand > span { width: 30px; height: 30px; }.preview-brand strong { font-size: 20px; }.preview-brand i, .preview-brand small, .preview-topbar nav { display: none; }.preview-back { font-size: 12px; }.preview-context-bar { padding: 15px 18px; gap: 7px; }.preview-breadcrumb { gap: 6px; font-size: 12px; }.preview-breadcrumb select { font-size: 12px; max-width: 112px; }.preview-current-title, .preview-breadcrumb > svg:last-of-type { display: none; }.preview-config-button { font-size: 12px !important; padding: 5px 7px; gap: 4px; }.preview-layout { padding: 0 16px 30px; }.preview-article { padding: 0 4px; }.preview-article h1 { font-size: 29px; letter-spacing: -.6px; }.preview-deck { font-size: 16px; }.preview-desktop-br { display: none; }.preview-article-section p { font-size: 16px; }.preview-article-section h2 { font-size: 19px; }.preview-reading-time { margin-left: 8px; }.preview-sample-label { font-size: 12px; }.preview-reading-tip { padding: 13px 10px; gap: 8px; }.preview-reading-tip p { font-size: 12px; }.preview-algorithm { padding: 15px 10px; }.preview-array { gap: 3px; }.preview-array > div > span { height: 29px; font-size: 12px; }.preview-array-caption { font-size: 12px; }.preview-article-code pre { padding: 13px; font-size: 12px; }.preview-live-lab { height: 870px; }.preview-settings { right: 16px; width: min(310px,calc(100vw - 32px)); box-sizing: border-box; }.preview-lab-caption { font-size: 12px; } }
@media (prefers-reduced-motion: reduce) { .preview-mobile-tabs { backdrop-filter: none; } }
</style>
