import { LIMITS, byteLength } from "../../frontend/src/features/blog/code-lab/contracts";

export function outputWriter() {
  let bytes = 0, count = 0;
  return (stream: "stdout" | "stderr", value: string) => {
    for (let offset = 0; offset < value.length; offset += 2048) {
      let text = value.slice(offset, offset + 2048);
      // Do not split a UTF-16 surrogate pair at a chunk boundary.
      if (text.length && /[\uD800-\uDBFF]/.test(text[text.length - 1]) && offset + 2048 < value.length) {
        text = value.slice(offset, offset + 2049); offset++;
      }
      if (++count > LIMITS.output_events || (bytes += byteLength(text)) > LIMITS.output_bytes) throw Error("CODE_LAB_OUTPUT_LIMIT");
      self.postMessage({ type: "output", stream, text });
    }
  };
}
