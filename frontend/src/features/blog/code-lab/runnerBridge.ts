import { LIMITS, RUNTIME_VERSION, byteLength, type TerminalStatus } from "./contracts";
import type { CodeLabLanguage } from "./examples";

interface Callbacks {
  started: () => void;
  output: (stream: "stdout" | "stderr", text: string) => void;
  finished: (status: TerminalStatus, error: string, duration: number | null) => void;
}
export class RunnerBridge {
  private cancel?: () => void;

  stop() { this.cancel?.(); }

  run(input: { origin: string; code: string; stdin: string; language: CodeLabLanguage }, callbacks: Callbacks) {
    this.stop();
    const url = new URL(input.origin);
    const local = ["127.0.0.1", "localhost"].includes(location.hostname) && ["127.0.0.1", "localhost"].includes(url.hostname) && url.protocol === "http:";
    if ((url.protocol !== "https:" && !local) || url.origin !== input.origin || url.origin === location.origin || url.username || url.password) throw Error("运行环境必须配置为独立的可信来源");
    if (byteLength(input.code) > LIMITS.code_bytes || byteLength(input.stdin) > LIMITS.stdin_bytes) throw Error("代码和输入各不能超过 64 KiB");
    const frame = document.createElement("iframe");
    frame.title = "隔离代码运行环境"; frame.hidden = true;
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin"); frame.referrerPolicy = "no-referrer";
    const sessionId = crypto.randomUUID(), runId = crypto.randomUUID(), generation = 1;
    let ended = false, ready = false, startedAt = 0, bytes = 0, count = 0, sequence = 0;
    let timer: ReturnType<typeof setTimeout>;
    let handshake: ReturnType<typeof setInterval>;
    const send = (type: string, data: Record<string, unknown> = {}) => frame.contentWindow?.postMessage({ protocol: 1, sessionId, runId, generation, type, ...data }, url.origin);
    const finish = (status: TerminalStatus, error = "") => {
      if (ended) return;
      ended = true; clearTimeout(timer); clearInterval(handshake);
      send("cancel"); window.removeEventListener("message", receive); frame.remove(); this.cancel = undefined;
      callbacks.finished(status, error, startedAt ? Math.round(performance.now() - startedAt) : null);
    };
    const receive = (event: MessageEvent) => {
      if (ended || event.origin !== url.origin || event.source !== frame.contentWindow) return;
      const data = event.data;
      if (!data || data.protocol !== 1 || data.sessionId !== sessionId) return;
      if (data.type === "ready" && !ready) {
        if (data.version !== RUNTIME_VERSION) { finish("load_error", "运行资源版本不匹配，请重新构建运行环境"); return; }
        ready = true; clearInterval(handshake);
        send("run", { code: input.code, stdin: input.stdin, language: input.language }); return;
      }
      if (!ready || data.runId !== runId || data.generation !== generation) return;
      if (data.type === "started" && !startedAt) {
        startedAt = performance.now(); clearTimeout(timer);
        timer = setTimeout(() => finish("timed_out", "运行超过 10 秒，已终止"), LIMITS.execution_ms + 250);
        callbacks.started();
      } else if (data.type === "output" && startedAt) {
        if (typeof data.text !== "string" || data.text.length > 8192 || !["stdout", "stderr"].includes(data.stream) || !Number.isSafeInteger(data.seq) || data.seq !== sequence + 1) { finish("runtime_error", "运行输出消息无效"); return; }
        sequence = data.seq;
        if (++count > LIMITS.output_events || (bytes += byteLength(data.text)) > LIMITS.output_bytes) { finish("output_limited", "输出达到上限，已停止"); return; }
        callbacks.output(data.stream, data.text);
      } else if (data.type === "finished" && ["success", "code_error", "stopped", "timed_out", "output_limited", "load_error", "runtime_error"].includes(data.status)) {
        finish(data.status, typeof data.error === "string" ? data.error.slice(0, 8192) : "");
      }
    };
    this.cancel = () => finish("stopped");
    window.addEventListener("message", receive);
    timer = setTimeout(() => finish("load_error", "运行环境加载超时，请检查独立静态服务后重试"), LIMITS.startup_ms);
    handshake = setInterval(() => { if (!ready) send("init"); }, 200);
    frame.addEventListener("load", () => send("init"));
    frame.src = `${url.origin}/`; document.body.append(frame);
  }
}
