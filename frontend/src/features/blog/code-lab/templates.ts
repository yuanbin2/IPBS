import type { CodeLabExample, CodeLabLanguage } from "./examples";

export interface CodeTemplate extends CodeLabExample {
  kind: "blank" | "function" | "class" | "stdin";
  version: number;
  description: string;
  sampleOutput: string;
}
const pythonInput = 'numbers = json.loads(sys.stdin.read().strip() or "[]")';
const jsInput = 'const numbers = JSON.parse(readline()?.trim() || "[]");';
export const codeTemplates: CodeTemplate[] = [
  { id: "python-blank", language: "python", kind: "blank", title: "空白", description: "从空白文件开始，自由编写 Python。", code: "", stdin: "", sampleOutput: "运行完成，无输出", version: 1 },
  { id: "python-function", language: "python", kind: "function", title: "函数模板", description: "定义 solve 函数，读取 JSON 数组并调用。输入示例：[2, 3]。", code: `import json\nimport sys\n\ndef solve(numbers):\n    return sum(numbers)\n\nif __name__ == "__main__":\n    ${pythonInput}\n    print(solve(numbers))`, stdin: "[2, 3]", sampleOutput: "5", version: 1 },
  { id: "python-class", language: "python", kind: "class", title: "类模板", description: "构造 Solution 实例并调用方法。可修改倍率或实现。输入为 JSON 数组。", code: `import json\nimport sys\n\nclass Solution:\n    def __init__(self, multiplier=1):\n        self.multiplier = multiplier\n\n    def solve(self, numbers):\n        return sum(numbers) * self.multiplier\n\n${pythonInput}\nprint(Solution().solve(numbers))`, stdin: "[2, 3]", sampleOutput: "5", version: 1 },
  { id: "python-stdin", language: "python", kind: "stdin", title: "标准输入", description: "读取空格或换行分隔的数字，计算总和。", code: `import sys\n\ndef solve(numbers):\n    return sum(numbers)\n\nnumbers = list(map(int, sys.stdin.read().split()))\nprint(solve(numbers))`, stdin: "2\n3", sampleOutput: "5", version: 1 },
  { id: "javascript-blank", language: "javascript", kind: "blank", title: "空白", description: "从空白文件开始，自由编写 JavaScript。", code: "", stdin: "", sampleOutput: "运行完成，无输出", version: 1 },
  { id: "javascript-function", language: "javascript", kind: "function", title: "函数模板", description: "定义 solve 函数并调用。标准输入第一行为 JSON 数组。", code: `function solve(numbers) {\n  return numbers.reduce((sum, value) => sum + value, 0);\n}\n\n${jsInput}\nconsole.log(solve(numbers));`, stdin: "[2, 3]", sampleOutput: "5", version: 1 },
  { id: "javascript-class", language: "javascript", kind: "class", title: "类模板", description: "构造 Solution 实例并调用方法。标准输入第一行为 JSON 数组。", code: `class Solution {\n  constructor(multiplier = 1) {\n    this.multiplier = multiplier;\n  }\n\n  solve(numbers) {\n    return numbers.reduce((sum, value) => sum + value, 0) * this.multiplier;\n  }\n}\n\n${jsInput}\nconsole.log(new Solution().solve(numbers));`, stdin: "[2, 3]", sampleOutput: "5", version: 1 },
  { id: "javascript-stdin", language: "javascript", kind: "stdin", title: "标准输入", description: "使用实验台 readline 读取数字；支持空格或换行分隔，不依赖 Node.js。", code: `const numbers = [];\nlet line;\nwhile ((line = readline()) !== null) {\n  if (line.trim()) numbers.push(...line.trim().split(/\\s+/).map(Number));\n}\n\nconsole.log(numbers.reduce((sum, value) => sum + value, 0));`, stdin: "2\n3", sampleOutput: "5", version: 1 },
];
export function blankTemplate(language: CodeLabLanguage) { return codeTemplates.find(item => item.language === language && item.kind === "blank")!; }
