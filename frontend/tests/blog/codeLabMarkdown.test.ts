import { test } from "node:test";
import assert from "node:assert/strict";
import MarkdownIt from "markdown-it";
import { articleCodeExamples } from "../../src/features/blog/code-lab/examples.ts";
import { markCodeLabFences } from "../../src/features/blog/code-lab/markdown.ts";

test("code lab uses Markdown tokens for aliases, nesting, longer closing fences and duplicate source", () => {
  const source = [
    "```python", "print('same')", "````", "",
    "> ~~~JS", "> console.log('<b>原始源码</b>');", "> ~~~", "",
    "- Nested", "", "  ```py", "  print('same')", "  ```", "",
    "```rust", "unsupported", "```", "",
    "```", "plain", "```", "",
    "````javascript", "console.log('```');", "````", "",
    "    ```python", "    not_a_fenced_block", "    ```",
  ].join("\n");
  const examples = articleCodeExamples(source);
  assert.deepEqual(examples.map(example => example.language), ["python", "javascript", "python", "javascript"]);
  assert.deepEqual(examples.map(example => example.code), ["print('same')", "console.log('<b>原始源码</b>');", "print('same')", "console.log('```');"]);
  assert.equal(new Set(examples.map(example => example.id)).size, 4);
});

test("fence source IDs correspond to rendered tokens, including CRLF and unclosed fences", () => {
  const source = "# Title\r\n\r\n~~~python\r\nprint(1)\r\n\r\nprint(2)";
  const examples = articleCodeExamples(source);
  assert.equal(examples[0].id, "article-fence-2");
  assert.equal(examples[0].code, "print(1)\n\nprint(2)");
  const parser = new MarkdownIt().use(markCodeLabFences);
  const token = parser.parse(source, {}).find(token => token.type === "fence")!;
  assert.equal(token.attrGet("class"), "md-editor-lab-source-2");
});

test("HTML code samples, inline code and a fence nested inside an unknown outer fence stay inert", () => {
  const source = "<pre><code class=language-python>print(1)</code></pre>\n\n`print(2)`\n\n````text\n```python\nprint(3)\n```\n````";
  assert.deepEqual(articleCodeExamples(source), []);
});
