<script setup lang="ts">
import { onMounted, onBeforeUnmount } from "vue";
import { labDock, labOpened, openScratchpad } from "../features/blog/code-lab/workspace";
function setDock(element: unknown) { labDock.value = element as HTMLElement | null; }
onMounted(openScratchpad);
onBeforeUnmount(() => { labDock.value = null; });
</script>
<template>
  <main class="code-lab-page"><header><router-link to="/blog">返回博客</router-link><div><h1>代码实验台</h1><p>从一个函数开始，把想法写成代码。</p></div><button v-if="!labOpened" type="button" @click="openScratchpad">打开实验台</button><span>Python · JavaScript · 10 秒 / 次</span></header><div :ref="setDock" class="code-lab-page-dock" /></main>
</template>
<style scoped>
.code-lab-page { min-height: 100vh; background: #f4f8f4; padding: 24px; color: #274d37; box-sizing: border-box; }.code-lab-page header { max-width: 1300px; margin: 0 auto 20px; display: flex; align-items: center; flex-wrap: wrap; gap: 24px; font-size: 14px; }.code-lab-page a { color: #35634a; }.code-lab-page h1 { font-size: 25px; margin: 0; }.code-lab-page p { color: #728878; margin: 6px 0 0; }.code-lab-page header > span { margin-left: auto; color: #758a7b; }.code-lab-page-dock { max-width: 1300px; height: calc(100vh - 135px); min-height: 600px; margin: auto; }@media(max-width:600px){.code-lab-page{padding:14px;}.code-lab-page header>span{margin-left:0}.code-lab-page-dock{height:calc(100vh - 160px)}}
</style>
