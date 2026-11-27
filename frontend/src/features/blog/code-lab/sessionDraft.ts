import { LIMITS, byteLength } from "./contracts.ts";
export const CODE_LAB_DRAFT_PREFIX = "blogCodeLab:v1:";
interface Draft { code: string; stdin: string; savedAt: number; sourceId?: string; templateVersion?: number }
const allDrafts = (key: string) => key.startsWith("blogCodeLab:v1:") || key.startsWith("blogCodeLab:v2:");
const storageName = (key: string) => key.startsWith("scratch:") ? "blogCodeLab:v2:" + key : CODE_LAB_DRAFT_PREFIX + key;
export function readCodeDraft(key: string): Draft | null {
  try {
    const value = JSON.parse(sessionStorage.getItem(storageName(key)) || "null");
    return value && typeof value.code === "string" && typeof value.stdin === "string" && byteLength(value.code) <= LIMITS.code_bytes && byteLength(value.stdin) <= LIMITS.stdin_bytes ? value : null;
  } catch { return null; }
}
export function saveCodeDraft(key: string, code: string, stdin: string, metadata: { sourceId?: string; templateVersion?: number } = {}): boolean {
  try {
    if (byteLength(code) > LIMITS.code_bytes || byteLength(stdin) > LIMITS.stdin_bytes) return false;
    const storageKey = storageName(key);
    sessionStorage.setItem(storageKey, JSON.stringify({ code, stdin, savedAt: Date.now(), sourceId: metadata.sourceId?.slice(0, 100), templateVersion: metadata.templateVersion }));
    const entries = Object.keys(sessionStorage).filter(allDrafts).map(item => {
      const text = sessionStorage.getItem(item) || "";
      let savedAt = 0; try { savedAt = JSON.parse(text).savedAt || 0; } catch { /* malformed entries are evicted first */ }
      return { key: item, bytes: byteLength(item + text), savedAt };
    }).sort((a, b) => a.savedAt - b.savedAt);
    let size = entries.reduce((sum, entry) => sum + entry.bytes, 0);
    while (entries.length > 20 || size > 2 * 1024 * 1024) { const entry = entries.shift()!; sessionStorage.removeItem(entry.key); size -= entry.bytes; }
    return true;
  } catch { return false; }
}
export function clearCodeDrafts() {
  try { for (const key of Object.keys(sessionStorage)) if (allDrafts(key)) sessionStorage.removeItem(key); } catch { /* memory-only mode */ }
}
