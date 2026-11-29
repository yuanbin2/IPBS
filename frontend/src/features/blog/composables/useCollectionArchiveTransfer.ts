import { computed, ref, type ComputedRef } from "vue";
import { ElMessage } from "element-plus";
import type { CollectionDraft } from "../types";
import { countImported, summarizeImportPlan, validateArchiveFile, type ImportPlan } from "../utils/archiveTransfer";
import { fetchCollectionArchive, uploadCollectionArchive, type ImportConflict, type ImportResult } from "../api/archiveApi";

/** 归档选择、导入预览与下载的唯一状态来源；领域列表由页面提供。 */
export function useCollectionArchiveTransfer(
  visibleCollections: ComputedRef<CollectionDraft[]>,
  reloadCollections: () => Promise<void>,
) {
  const selectedIds = ref<string[]>([]);
  const exportBusy = ref(false);
  const importDialog = ref(false);
  // B-078 批量导入：支持一次选择多个压缩包，确认后按顺序逐包导入（每包独立事务）。
  const importFiles = ref<File[]>([]);
  const importProgress = ref("");
  const importPlan = ref<ImportPlan | null>(null);
  const importConflict = ref<ImportConflict>("skip");
  const importBusy = ref(false);
  const importApplying = ref(false);

  const selectedCount = computed(() => selectedIds.value.length);
  const allVisibleSelected = computed(() =>
    visibleCollections.value.length > 0 &&
    visibleCollections.value.every((item) => selectedIds.value.includes(item.public_id)),
  );
  const importSummary = computed(() => summarizeImportPlan(importPlan.value));

  function isSelected(publicId: string): boolean { return selectedIds.value.includes(publicId); }
  function toggleSelect(publicId: string, checked: boolean): void {
    if (checked) {
      if (!selectedIds.value.includes(publicId)) selectedIds.value.push(publicId);
    } else {
      selectedIds.value = selectedIds.value.filter((id) => id !== publicId);
    }
  }
  function toggleSelectAll(checked: boolean): void {
    selectedIds.value = checked ? visibleCollections.value.map((item) => item.public_id) : [];
  }

  async function downloadArchive(publicIds: string[]): Promise<void> {
    if (!publicIds.length) return;
    exportBusy.value = true;
    try {
      const { blob, filename } = await fetchCollectionArchive(publicIds);
      const href = URL.createObjectURL(blob);
      try {
        const anchor = document.createElement("a");
        anchor.href = href;
        anchor.download = filename;
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
      } finally {
        URL.revokeObjectURL(href);
      }
      ElMessage.success(`已导出 ${publicIds.length} 个领域`);
    } finally {
      exportBusy.value = false;
    }
  }
  function exportOne(item: CollectionDraft): void {
    void downloadArchive([item.public_id]).catch((cause: unknown) =>
      ElMessage.error(cause instanceof Error ? cause.message : "导出失败"));
  }
  function exportSelected(): void {
    if (!selectedIds.value.length) { ElMessage.warning("请先勾选要导出的领域"); return; }
    void downloadArchive(selectedIds.value).catch((cause: unknown) =>
      ElMessage.error(cause instanceof Error ? cause.message : "导出失败"));
  }

  function openImportDialog(): void {
    importFiles.value = [];
    importPlan.value = null;
    importConflict.value = "skip";
    importDialog.value = true;
  }
  function pickImportFile(event: Event): void {
    const picked = Array.from((event.target as HTMLInputElement).files ?? []);
    const accepted: File[] = [];
    for (const file of picked) {
      const check = validateArchiveFile(file);
      if (!check.ok) {
        ElMessage.error(`${file.name}：${check.reason}`);
        continue;
      }
      accepted.push(file);
    }
    importFiles.value = accepted;
    // 单包保留预览体验；多包跳过预览、确认后顺序导入。
    importPlan.value = accepted.length === 1 ? null : null;
    if (accepted.length === 1) {
      void previewImport();
    }
  }
  async function previewImport(): Promise<void> {
    const file = importFiles.value[0] ?? null;
    const check = validateArchiveFile(file);
    if (!file || !check.ok) { ElMessage.error(check.reason || "请选择导出的压缩包"); return; }
    importBusy.value = true;
    try {
      importPlan.value = await uploadCollectionArchive(file, "preview") as ImportPlan;
    } catch (cause) {
      importPlan.value = null;
      ElMessage.error(cause instanceof Error ? cause.message : "预览失败");
    } finally {
      importBusy.value = false;
    }
  }
  async function applyImport(): Promise<void> {
    const files = importFiles.value;
    if (!files.length) { ElMessage.error("请选择导出的压缩包"); return; }
    importApplying.value = true;
    let domainCount = 0;
    let articleTotal = 0;
    let imageTotal = 0;
    const failures: string[] = [];
    try {
      // 顺序逐包导入：每包独立事务，失败不影响后续包；内存占用为单包级别（B-078）。
      for (const [index, file] of files.entries()) {
        importProgress.value = `${index + 1}/${files.length}`;
        try {
          const payload = await uploadCollectionArchive(file, "apply", importConflict.value) as ImportResult;
          domainCount += countImported(payload.collections);
          articleTotal += payload.totals?.articles ?? 0;
          imageTotal += payload.totals?.images ?? 0;
        } catch (cause) {
          failures.push(`${file.name}：${cause instanceof Error ? cause.message : "导入失败"}`);
        }
      }
      if (files.length > 1) {
        if (failures.length) {
          ElMessage.warning(`批量导入完成：成功 ${domainCount} 个领域；${failures.length} 个包失败 —— ${failures.join("；")}`);
        } else {
          ElMessage.success(`批量导入完成：${files.length} 个包全部成功，共 ${domainCount} 个领域（${articleTotal} 篇文章、${imageTotal} 张图片）`);
        }
      } else if (failures.length) {
        ElMessage.error(failures[0]);
      } else {
        ElMessage.success(
          `已导入 ${domainCount} 个领域（${articleTotal} 篇文章、${imageTotal} 张图片）`,
        );
      }
      importDialog.value = false;
      selectedIds.value = [];
      await reloadCollections();
    } finally {
      importApplying.value = false;
      importProgress.value = "";
    }
  }
  return {
    selectedIds, exportBusy, importDialog, importFiles, importProgress, importPlan, importConflict, importBusy,
    importApplying, selectedCount, allVisibleSelected, importSummary, isSelected, toggleSelect,
    toggleSelectAll, exportOne, exportSelected, openImportDialog, pickImportFile, applyImport,
  };
}
