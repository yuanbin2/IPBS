import { LIMITS, RUNTIME_VERSION, byteLength } from "../../frontend/src/features/blog/code-lab/contracts";

let parents: string[] = [];
let channel: { origin: string; sessionId: string; runId: string; generation: number } | undefined;
let worker: Worker | undefined;
let timer: ReturnType<typeof setTimeout> | undefined;
let started = false;
let ended = false;
let count = 0;
let bytes = 0;
let seq = 0;
let messages = 0;

function send(type: string, fields: Record<string, unknown> = {}) {
  if (channel) parent.postMessage({ protocol: 1, sessionId: channel.sessionId, runId: channel.runId, generation: channel.generation, type, ...fields }, channel.origin);
}
function finish(status: string, error = "") {
  if (ended) return;
  ended = true; if (timer) clearTimeout(timer); worker?.terminate(); worker = undefined;
  send("finished", { status, error: error.slice(0, 8192) });
}
async function receive(event: MessageEvent) {
  if (event.source !== parent || !parents.includes(event.origin)) return;
  const data = event.data;
  if (!data || data.protocol !== 1 || typeof data.sessionId !== "string" || data.sessionId.length > 64) return;
  if (data.type === "init" && !channel) {
    channel = { origin: event.origin, sessionId: data.sessionId, runId: "", generation: 0 };
    send("ready", { version: RUNTIME_VERSION }); return;
  }
  if (!channel || event.origin !== channel.origin || data.sessionId !== channel.sessionId) return;
  if (data.type === "cancel" && data.runId === channel.runId) { finish("stopped"); return; }
  if (data.type !== "run" || worker || ended) return;
  if (typeof data.runId !== "string" || data.runId.length > 64 || !Number.isSafeInteger(data.generation)) return;
  channel.runId = data.runId; channel.generation = data.generation;
  if (!["python", "javascript"].includes(data.language) || typeof data.code !== "string" || typeof data.stdin !== "string" || data.code.length > LIMITS.code_bytes || data.stdin.length > LIMITS.stdin_bytes || byteLength(data.code) > LIMITS.code_bytes || byteLength(data.stdin) > LIMITS.stdin_bytes) { finish("runtime_error", "代码或输入格式无效或超过 64 KiB"); return; }
  timer = setTimeout(() => finish("load_error", "运行环境加载超时，请重试"), LIMITS.startup_ms);
  // Keep the literal Worker constructor so Vite compiles each TS worker and its imports.
  worker = data.language === "python"
    ? new Worker(new URL("./python.worker.ts", import.meta.url), { type: "module" })
    : new Worker(new URL("./javascript.worker.ts", import.meta.url), { type: "module" });
  worker.onerror = () => finish("runtime_error", "运行环境异常，已释放本轮资源，请重试");
  worker.onmessageerror = () => finish("runtime_error", "运行消息无法解析");
  worker.onmessage = ({ data: message }) => {
    if (ended) return;
    if (++messages > LIMITS.output_events + 10) { finish("output_limited", "输出消息超过上限，已停止"); return; }
    if (!message || typeof message !== "object") return;
    if (message.type === "started" && !started) {
      started = true; if (timer) clearTimeout(timer);
      timer = setTimeout(() => finish("timed_out", "运行超过 10 秒，已终止"), LIMITS.execution_ms);
      send("started");
    } else if (message.type === "output" && started) {
      if (!["stdout", "stderr"].includes(message.stream) || typeof message.text !== "string" || message.text.length > 8192) { finish("output_limited", "输出块超过上限"); return; }
      if (++count > LIMITS.output_events || (bytes += byteLength(message.text)) > LIMITS.output_bytes) { finish("output_limited", "输出超过 64 KiB 或 2000 条，已停止"); return; }
      send("output", { stream: message.stream, text: message.text, seq: ++seq });
    } else if (message.type === "finished" && ["success", "code_error", "output_limited", "timed_out", "load_error"].includes(message.status)) {
      finish(message.status, typeof message.error === "string" ? message.error : "");
    }
  };
  worker.postMessage({ code: data.code, stdin: data.stdin });
}

window.addEventListener("message", event => { void receive(event); });
window.addEventListener("pagehide", () => worker?.terminate());
fetch("/config.json", { credentials: "omit" }).then(response => response.json()).then(config => { if (Array.isArray(config.parents)) parents = config.parents; });
