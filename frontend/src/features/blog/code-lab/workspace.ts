import { ref, shallowRef } from "vue";
import type { CodeLabExample } from "./examples";
import type { ArticleCodeLabPolicy } from "./contracts";

export interface ArticleLabContext {
  slug: string;
  publicationVersion: number;
  draftScope: string;
  policy?: ArticleCodeLabPolicy;
}
export const labOpened = ref(false);
export const labDock = shallowRef<HTMLElement | null>(null);
export const labRequest = shallowRef<{ id: number; example?: CodeLabExample; article?: ArticleLabContext }>();
let sequence = 0;
export function openScratchpad() { labRequest.value = { id: ++sequence }; labOpened.value = true; }
export function openArticleLab(example: CodeLabExample, article: ArticleLabContext) { labRequest.value = { id: ++sequence, example, article }; labOpened.value = true; }
export function closeWorkspace() { labOpened.value = false; }
