import MarkdownIt from "markdown-it";
import type { CodeLabLanguage } from "./examples.ts";

const parser = new MarkdownIt({ html: true, breaks: true, linkify: true });
export const CODE_LAB_SOURCE_CLASS = "md-editor-lab-source-";

export function codeLanguage(info: string): CodeLabLanguage | undefined {
  const language = info.trim().split(/\s+/)[0].toLowerCase();
  if (language === "py" || language === "python") return "python";
  if (language === "js" || language === "javascript") return "javascript";
}

export function codeLabFenceTokens(markdown: string) {
  return parser.parse(markdown, {}).filter(token => token.type === "fence" && token.map && codeLanguage(token.info));
}

/** Carry the parser's source line through the existing renderer and sanitizer. */
export function markCodeLabFences(md: MarkdownIt) {
  md.core.ruler.push("blog_code_lab_sources", state => {
    for (const token of state.tokens) {
      if (token.type === "fence" && token.map && codeLanguage(token.info)) {
        token.attrJoin("class", `${CODE_LAB_SOURCE_CLASS}${token.map[0]}`);
      }
    }
  });
}
