import { spawn, spawnSync } from "node:child_process";
import { fileURLToPath } from "node:url";
import { readFile } from "node:fs/promises";

const root = fileURLToPath(new URL("../", import.meta.url));
const runtime = fileURLToPath(new URL("../code-lab-runtime/", import.meta.url));
const frontend = fileURLToPath(new URL("../frontend/", import.meta.url));
const port = Number(process.env.CODE_LAB_PREVIEW_PORT || 5176);
if (port === 5175) throw Error("Port 5175 is reserved for the independent Code Lab runtime.");
const children = [];
async function recordedURL(name) {
  try {
    const record = JSON.parse(await readFile(new URL(`../.run/${name}.pid.json`, import.meta.url), "utf8"));
    if (record.projectRoot?.replaceAll("\\", "/").toLowerCase().replace(/\/$/, "") !== root.replaceAll("\\", "/").toLowerCase().replace(/\/$/, "")) return "";
    const url = new URL(record.url);
    if (url.origin !== record.url || url.protocol !== "http:" || url.hostname !== "127.0.0.1" || !await ready(`${url.origin}/api/health/`) && name === "backend") return "";
    return url.origin;
  } catch { return ""; }
}
function build(script, args, cwd) {
  const result = spawnSync(process.execPath, [script, ...args], { cwd, stdio: "inherit", windowsHide: true });
  if (result.status !== 0) throw Error("Code Lab build failed. Install code-lab-runtime dependencies first.");
}
async function ready(url) {
  try { const response = await fetch(url, { signal: AbortSignal.timeout(1500) }); return response.ok; } catch { return false; }
}
function launch(script, args, cwd, env = process.env) {
  const child = spawn(process.execPath, [script, ...args], { cwd, env, stdio: "inherit", windowsHide: true });
  children.push(child); child.on("error", error => { console.error(error.message); stop(); });
  return child;
}
function stop() { for (const child of children) child.kill(); }
process.on("SIGINT", () => { stop(); process.exit(); });
process.on("SIGTERM", () => { stop(); process.exit(); });
const backendURL = process.env.VITE_API_PROXY_TARGET || await recordedURL("backend") || "http://127.0.0.1:8001";
const frontendURL = await recordedURL("frontend");
if (!await ready("http://127.0.0.1:5175/config.json")) {
  build("scripts/copy-python.mjs", [], runtime);
  build("node_modules/vite/bin/vite.js", ["build"], runtime);
  launch("server.mjs", [], runtime, { ...process.env, CODE_LAB_PARENT_ORIGINS: process.env.CODE_LAB_PARENT_ORIGINS || [...new Set([`http://127.0.0.1:${port}`, "http://127.0.0.1:5174", "http://127.0.0.1:8001", backendURL, frontendURL].filter(Boolean))].join(",") });
}
if (!await ready(`http://127.0.0.1:${port}/blog/code-lab/preview`)) {
  launch("node_modules/vite/bin/vite.js", ["--host", "127.0.0.1", "--port", String(port), "--strictPort"], frontend, { ...process.env, VITE_API_PROXY_TARGET: backendURL });
}
for (const url of ["http://127.0.0.1:5175/config.json", `http://127.0.0.1:${port}/blog/tools/code-lab`]) {
  let available = false;
  for (let attempt = 0; attempt < 30; attempt++) {
    if (await ready(url)) { available = true; break; }
    await new Promise(resolve => setTimeout(resolve, 250));
  }
  if (!available) { stop(); throw Error(`Service did not become ready: ${url}`); }
}
console.log(`Code Lab: http://127.0.0.1:${port}/blog/tools/code-lab`);
console.log("Only processes started by this command are stopped on Ctrl+C.");
