import variant from "@jitl/quickjs-singlefile-browser-release-sync";
import { newQuickJSWASMModuleFromVariant, type QuickJSRuntime, type QuickJSContext, type QuickJSHandle } from "quickjs-emscripten-core";
import { outputWriter } from "./output";
import { LIMITS, RUNTIME_VERSION } from "../../frontend/src/features/blog/code-lab/contracts";

self.onmessage = async ({ data }) => {
  const write = outputWriter();
  let runtime: QuickJSRuntime | undefined;
  let vm: QuickJSContext | undefined;
  let errorFormatter: QuickJSHandle | undefined;
  let started = false, limited = false, deadline = Infinity;
  try {
    const module = await newQuickJSWASMModuleFromVariant(variant);
    runtime = module.newRuntime();
    runtime.setMemoryLimit(64 * 1024 * 1024); runtime.setMaxStackSize(512 * 1024);
    runtime.setInterruptHandler(() => Date.now() > deadline || limited);
    vm = runtime.newContext();
    const context = vm;
    const lines = data.stdin === "" ? [] : data.stdin.replace(/\r\n/g, "\n").split("\n");
    if (data.stdin.endsWith("\n")) lines.pop();
    let inputIndex = 0;
    const read = vm.newFunction("readline", () => inputIndex < lines.length ? context.newString(lines[inputIndex++]) : context.null);
    const output = vm.newFunction("write", (stream, text) => {
      try { write(context.getString(stream) === "stderr" ? "stderr" : "stdout", context.getString(text)); }
      catch { if (!limited) self.postMessage({ type: "finished", status: "output_limited", error: "输出超过 64 KiB 或 2000 条，已停止" }); limited = true; }
    });
    vm.setProp(vm.global, "__read", read); vm.setProp(vm.global, "__write", output); read.dispose(); output.dispose();
    vm.unwrapResult(vm.evalCode(`(() => {
      const read = globalThis.__read, write = globalThis.__write;
      delete globalThis.__read; delete globalThis.__write;
      globalThis.readline = () => read();
      const format = value => { if (typeof value === 'string') return value.slice(0,65537); try { return (JSON.stringify(value) ?? String(value)).slice(0,65537); } catch { return '[无法序列化的对象]'; } };
      globalThis.console = Object.fromEntries(['log','info','warn','error'].map(name => [name, (...args) => write(name === 'error' || name === 'warn' ? 'stderr' : 'stdout', args.slice(0,100).map(format).join(' ').slice(0,65537) + '\\n')]));
    })()`)).dispose();
    errorFormatter = vm.unwrapResult(vm.evalCode("e => { try { return String(e).slice(0,4096) + '\\n' + String(e?.stack || '').slice(0,4096); } catch { return 'JavaScript 执行失败'; } }"));
    self.postMessage({ type: "started", runtime: RUNTIME_VERSION }); started = true; deadline = Date.now() + LIMITS.execution_ms;
    const result = vm.evalCode(data.code, "main.js");
    if (result.error) {
      // Guest-side bounded string conversion stays under the VM interrupt handler.
      const converted = vm.callFunction(errorFormatter, vm.undefined, result.error);
      let message = "JavaScript 执行失败";
      if (converted.error) converted.error.dispose();
      else { message = vm.getString(converted.value); converted.value.dispose(); }
      result.error.dispose(); throw Error(message);
    }
    result.value.dispose();
    let jobs = 0;
    while (runtime.hasPendingJob() && jobs++ < 1000 && Date.now() <= deadline && !limited) {
      const pending = runtime.executePendingJobs(1);
      if (pending.error) { pending.error.dispose(); throw Error("Promise 任务执行失败"); }
    }
    if (limited) throw Error("CODE_LAB_OUTPUT_LIMIT");
    if (runtime.hasPendingJob()) throw Error("异步任务数量超限或执行超时");
    self.postMessage({ type: "finished", status: "success" });
  } catch (error) {
    self.postMessage({ type: "finished", status: limited ? "output_limited" : Date.now() > deadline ? "timed_out" : started ? "code_error" : "load_error", error: String(error).slice(0, 8192) });
  } finally { errorFormatter?.dispose(); vm?.dispose(); runtime?.dispose(); }
};
