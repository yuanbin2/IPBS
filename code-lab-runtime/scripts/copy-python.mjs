import { mkdir, copyFile, readFile, writeFile } from "node:fs/promises";
import { createHash } from "node:crypto";
const target = new URL("../public/python/", import.meta.url);
const source = new URL("../node_modules/pyodide/", import.meta.url);
await mkdir(target, { recursive: true });
const files = ["pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"];
const manifest = { version: "0.27.7", files: {} };
for (const file of files) {
  const bytes = await readFile(new URL(file, source));
  await copyFile(new URL(file, source), new URL(file, target));
  manifest.files[file] = { bytes: bytes.length, sha256: createHash("sha256").update(bytes).digest("hex") };
}
await writeFile(new URL("manifest.json", target), JSON.stringify(manifest, null, 2));
console.log(`Self-hosted Pyodide ${manifest.version}: ${Object.values(manifest.files).reduce((sum, file) => sum + file.bytes, 0)} bytes`);
