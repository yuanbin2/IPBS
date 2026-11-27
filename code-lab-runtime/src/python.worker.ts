import { outputWriter } from "./output";
import { RUNTIME_VERSION } from "../../frontend/src/features/blog/code-lab/contracts";

self.onmessage = async ({ data }) => {
  const write = outputWriter();
  let started = false, limited = false;
  const sendOutput = (stream: "stdout" | "stderr", text: string) => {
    try { write(stream, text); }
    catch (error) {
      if (!limited) self.postMessage({ type: "finished", status: "output_limited", error: "输出超过 64 KiB 或 2000 条，已停止" });
      limited = true;
      throw error;
    }
  };
  try {
    const url = new URL("/python/pyodide.mjs", self.location.origin).href;
    const { loadPyodide } = await import(/* @vite-ignore */ url);
    const python = await loadPyodide({ indexURL: new URL("/python/", self.location.origin).href });
    const input = new TextEncoder().encode(data.stdin);
    let position = 0;
    python.setStdin({ read(buffer: Uint8Array) { const length = Math.min(buffer.length, input.length - position); buffer.set(input.subarray(position, position + length)); position += length; return length; } });
    const decoders = { stdout: new TextDecoder(), stderr: new TextDecoder() };
    for (const stream of ["stdout", "stderr"] as const) {
      const handler = { write(buffer: Uint8Array) { sendOutput(stream, decoders[stream].decode(buffer, { stream: true })); return buffer.length; } };
      if (stream === "stdout") python.setStdout(handler); else python.setStderr(handler);
    }
    self.postMessage({ type: "started", runtime: RUNTIME_VERSION }); started = true;
    python.runPython(data.code, { filename: "main.py" });
    sendOutput("stdout", decoders.stdout.decode()); sendOutput("stderr", decoders.stderr.decode());
    self.postMessage({ type: "finished", status: "success" });
  } catch (error) {
    const message = String(error);
    self.postMessage({ type: "finished", status: limited ? "output_limited" : started ? "code_error" : "load_error", error: message.slice(0, 8192) });
  }
};
