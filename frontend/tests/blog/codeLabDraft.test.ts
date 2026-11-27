import { test } from "node:test";
import assert from "node:assert/strict";
import { readCodeDraft, saveCodeDraft, clearCodeDrafts } from "../../src/features/blog/code-lab/sessionDraft.ts";
import { LIMITS } from "../../src/features/blog/code-lab/contracts.ts";

test("free and V1 article drafts are isolated, bounded together, and cleared together", () => {
  const data: Record<string, string> = {};
  const storage = new Proxy(data, { get(target, name) {
    if (name === "getItem") return (key: string) => target[key] ?? null;
    if (name === "setItem") return (key: string, value: string) => { target[key] = value; };
    if (name === "removeItem") return (key: string) => { delete target[key]; };
    return target[String(name)];
  } });
  Object.defineProperty(globalThis, "sessionStorage", { value: storage, configurable: true });
  saveCodeDraft("scratch:A:guest:python", "print(1)", "input", { sourceId: "python-function", templateVersion: 1 });
  saveCodeDraft("A:guest:1:v1:article-fence-0", "print(2)", "article");
  assert.equal(readCodeDraft("scratch:A:guest:python")?.sourceId, "python-function");
  assert.equal(readCodeDraft("A:guest:1:v1:article-fence-0")?.code, "print(2)");
  assert.equal(readCodeDraft("scratch:B:guest:python"), null);
  for (let index = 0; index < 24; index++) saveCodeDraft(`scratch:space${index}:guest:python`, String(index), "");
  assert.equal(Object.keys(data).length, 20);
  assert.equal(saveCodeDraft("too-large", "a".repeat(65537), ""), false);
  data.otherFeature = "keep";
  clearCodeDrafts();
  assert.deepEqual(data, { otherFeature: "keep" });
  assert.equal(LIMITS.execution_ms, 10000);
  Object.defineProperty(globalThis, "sessionStorage", { value: { getItem() { throw Error("disabled"); }, setItem() { throw Error("disabled"); } }, configurable: true });
  assert.equal(readCodeDraft("scratch:A:guest:python"), null);
  assert.equal(saveCodeDraft("scratch:A:guest:python", "code", ""), false);
  clearCodeDrafts();
});
