<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from "vue";
const BlogCodeLabHost = defineAsyncComponent(() => import("./features/blog/code-lab/BlogCodeLabHost.vue"));
import { useRoute, useRouter } from "vue-router";
import AppShell from "./components/AppShell.vue";
import { useAuthStore } from "./stores/auth";
import { shouldRenderWithoutShell } from "./router/shellVisibility";
import { labOpened, labDock } from "./features/blog/code-lab/workspace";

const route = useRoute();
const router = useRouter();
const auth = useAuthStore();

// B-101: 刷新瞬间异步路由未就绪（登录页 meta.public 未生效），AppShell 会先渲染
// 一帧外壳导致导航按钮闪现——路由就绪前不渲染任何外壳。
const routerReady = ref(false);
void router.isReady().then(() => { routerReady.value = true; });

// 公开页面默认裸渲染给未登录访客；但已登录访问 /blog 系列时必须保留外壳，
// 否则领域目录等页面会丢失左侧导航、用户无法返回博客（B-058）。
const isPublicPage = computed(() =>
  Boolean(route.meta.interfacePreview) || shouldRenderWithoutShell({
    isPublic: Boolean(route.meta.public),
    path: route.path,
    isAuthenticated: auth.isAuthenticated,
  }),
);
</script>

<template>
  <div :class="{ 'blog-lab-reserved': labOpened && !labDock && route.path.startsWith('/blog') && !route.meta.interfacePreview }">
  <RouterView v-if="routerReady && isPublicPage" />
  <AppShell v-else-if="routerReady">
    <RouterView />
  </AppShell>
  </div>
  <BlogCodeLabHost v-if="route.path.startsWith('/blog') && !route.meta.interfacePreview" />
</template>

<style>
.blog-lab-reserved { margin-right: calc(min(48vw, 760px) + 28px); min-width: 0; }
@media (max-width: 1100px) { .blog-lab-reserved { margin-right: 0; } }
</style>
