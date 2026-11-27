import { codeLabFenceTokens, codeLanguage } from "./markdown.ts";

export type CodeLabLanguage = "python" | "javascript";

export interface CodeLabExample {
  id: string;
  title: string;
  language: CodeLabLanguage;
  code: string;
  stdin: string;
}

export const demoExamples: CodeLabExample[] = [
  {
    id: "binary-python",
    title: "二分查找 · Python",
    language: "python",
    code: `def binary_search(numbers, target):
    left, right = 0, len(numbers) - 1

    while left <= right:
        mid = (left + right) // 2
        if numbers[mid] == target:
            return mid
        elif numbers[mid] < target:
            left = mid + 1
        else:
            right = mid - 1

    return -1

numbers = [2, 5, 8, 12, 16, 23, 38, 56, 72, 91]
target = int(input())
index = binary_search(numbers, target)
print(f"目标值：{target}")
print(f"索引位置：{index}")`,
    stdin: "23",
  },
  {
    id: "binary-javascript",
    title: "二分查找 · JavaScript",
    language: "javascript",
    code: `function binarySearch(numbers, target) {
  let left = 0, right = numbers.length - 1;

  while (left <= right) {
    const mid = Math.floor((left + right) / 2);
    if (numbers[mid] === target) return mid;
    if (numbers[mid] < target) left = mid + 1;
    else right = mid - 1;
  }

  return -1;
}

const numbers = [2, 5, 8, 12, 16, 23, 38, 56, 72, 91];
const target = Number(readline());
console.log("目标值：" + target);
console.log("索引位置：" + binarySearch(numbers, target));`,
    stdin: "23",
  },
];

/** Use source tokens, never rendered/highlighted text, as runnable code. */
export function articleCodeExamples(markdown: string): CodeLabExample[] {
  return codeLabFenceTokens(markdown).map((token, index) => ({
      id: `article-fence-${token.map![0]}`,
      title: `正文示例 ${index + 1}`,
      language: codeLanguage(token.info)!,
      code: token.content.replace(/\n$/, ""),
      stdin: "",
  }));
}
