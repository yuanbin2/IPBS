export const RUNTIME_VERSION = "code-lab-v2-10s-py0277-js0320";
export const LIMITS = Object.freeze({ execution_ms: 10000, startup_ms: 30000, code_bytes: 65536, stdin_bytes: 65536, output_bytes: 65536, output_events: 2000 });
export type RunStatus = "idle" | "loading" | "running" | "success" | "code_error" | "stopped" | "timed_out" | "output_limited" | "load_error" | "runtime_error";
export type TerminalStatus = Exclude<RunStatus, "idle" | "loading" | "running">;
export interface ArticleCodeLabPolicy {
  enabled: boolean;
  languages: Array<"python" | "javascript">;
  default_language: "python" | "javascript" | null;
  policy_version: number;
  runtime_origin: string;
  runtime_manifest_version: string;
  limits: typeof LIMITS;
}
export function byteLength(value: string) { return new TextEncoder().encode(value).length; }
export function localRuntimeOrigin(): string {
  const configured = import.meta.env.VITE_CODE_LAB_ORIGIN as string | undefined;
  if (configured) return configured.replace(/\/$/, "");
  return ["127.0.0.1", "localhost"].includes(location.hostname) ? "http://127.0.0.1:5175" : "";
}
