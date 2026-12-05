<script setup lang="ts">
import { computed } from "vue";
import { ChatLineRound, Delete, View } from "@element-plus/icons-vue";
import type { BlogArticle, BlogCategory } from "../types";

const props = defineProps<{
  articles: BlogArticle[];
  total: number;
  page: number;
  pages: number;
  pageSize: number;
  deletingSlug: string;
  activeCategory: string;
  categories: BlogCategory[];
  canDelete: boolean;
}>();

const activeCategoryName = computed(() => {
  if (!props.activeCategory) return "全部文章";
  return props.categories.find((item) => item.slug === props.activeCategory)?.name ?? "分类文章";
});

defineEmits<{
  open: [article: BlogArticle];
  remove: [article: BlogArticle];
  filterCategory: [slug: string];
  clearFilter: [];
  pageChange: [page: number];
  clearAllFilters: [];
}>();

function formatDate(dateStr: string | null): string {
  if (!dateStr) return "";
  const d = new Date(dateStr);
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
}

function excerpt(text: string, maxLen = 150): string {
  if (!text) return "";
  return text.length > maxLen ? text.slice(0, maxLen) + "..." : text;
}
</script>

<template>
  <section class="article-browser">
    <header class="article-browser-heading">
      <div>
        <span class="section-eyebrow">KNOWLEDGE INDEX</span>
        <h1>{{ activeCategoryName }}</h1>
      </div>
      <span class="article-result-count">共 {{ total }} 篇 · 第 {{ page }} / {{ Math.max(pages, 1) }} 页</span>
    </header>

    <nav class="category-filter-bar" aria-label="文章分类">
      <button
        type="button"
        :class="['category-chip', { active: !activeCategory }]"
        :aria-current="!activeCategory ? 'page' : undefined"
        @click="$emit('clearFilter')"
      >
        全部
      </button>
      <button
        v-for="cat in categories"
        :key="cat.id"
        type="button"
        :class="['category-chip', { active: cat.slug && activeCategory === cat.slug }]"
        :aria-current="cat.slug && activeCategory === cat.slug ? 'page' : undefined"
        @click="$emit('filterCategory', cat.slug)"
      >
        {{ cat.name }}
        <span class="chip-count">{{ cat.article_count }}</span>
      </button>
    </nav>
  </section>

  <section class="article-list">
    <article
      v-for="(article, index) in articles"
      :key="article.id"
      class="article-card"
      @click="$emit('open', article)"
    >
      <div class="article-index" aria-hidden="true">
        {{ String((page - 1) * pageSize + index + 1).padStart(2, "0") }}
      </div>

      <div class="card-body">
        <div class="card-kicker">
          <span class="card-category">{{ article.category?.name || "未分类" }}</span>
          <span v-if="article.code_lab_available" class="card-code-lab">可在线运行</span>
          <span v-if="article.knowledge_document_id" class="meta-kb">已收录知识库</span>
        </div>
        <h2 class="card-title">{{ article.title }}</h2>
        <p v-if="article.summary" class="card-excerpt">{{ excerpt(article.summary) }}</p>

        <div class="card-tags" v-if="article.tags?.length">
          <span v-for="tag in article.tags.slice(0, 4)" :key="tag.id" class="card-tag">
            # {{ tag.name }}
          </span>
        </div>

        <footer class="card-meta">
          <span class="meta-author">By {{ article.author_name || "匿名" }}</span>
          <span class="meta-date">{{ formatDate(article.published_at || article.created_at) }}</span>
          <span class="meta-views"><el-icon><View /></el-icon> {{ article.view_count }}</span>
          <span class="meta-comments"><el-icon><ChatLineRound /></el-icon> {{ article.comment_count }}</span>
          <span class="card-read-link">阅读全文 <b>→</b></span>
          <el-button
            v-if="canDelete"
            class="card-admin-action"
            size="small"
            type="danger"
            text
            :icon="Delete"
            :loading="deletingSlug === article.slug"
            @click.stop="$emit('remove', article)"
          >
            删除
          </el-button>
        </footer>
      </div>

      <div v-if="article.cover_image" class="card-cover">
        <img :src="article.cover_image" :alt="article.title" loading="lazy" />
      </div>
    </article>

    <div v-if="!articles.length" class="empty-state">
      <strong>没有找到符合条件的文章</strong>
      <p>试试缩短关键词，或清除分类、标签和作者筛选。</p>
      <el-button @click="$emit('clearAllFilters')">清除筛选</el-button>
    </div>
    <nav v-if="pages > 1" class="article-pagination" aria-label="文章分页">
      <el-button :disabled="page <= 1" @click="$emit('pageChange', page - 1)">上一页</el-button>
      <span>第 {{ page }} / {{ pages }} 页</span>
      <el-button :disabled="page >= pages" @click="$emit('pageChange', page + 1)">下一页</el-button>
    </nav>
  </section>
</template>

<style scoped>
.card-code-lab { display: inline-flex; align-items: center; padding: 2px 8px; border: 1px solid #cfdfd5; border-radius: 4px; background: #edf6ef; color: #286348; font-size: 12px; line-height: 1.5; }
.article-pagination { display: flex; justify-content: center; align-items: center; gap: 16px; padding: 28px 12px; }
</style>
