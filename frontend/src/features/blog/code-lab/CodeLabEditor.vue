<script setup lang="ts">
import { onMounted, onBeforeUnmount, ref, watch } from "vue";
import { Compartment, EditorState } from "@codemirror/state";
import { EditorView, keymap, lineNumbers, highlightActiveLine, highlightActiveLineGutter, drawSelection } from "@codemirror/view";
import { defaultKeymap, history, historyKeymap, indentWithTab } from "@codemirror/commands";
import { bracketMatching, indentOnInput, syntaxHighlighting, HighlightStyle } from "@codemirror/language";
import { python } from "@codemirror/lang-python";
import { javascript } from "@codemirror/lang-javascript";
import { tags } from "@lezer/highlight";
import type { CodeLabLanguage } from "./examples";

const props = defineProps<{ modelValue: string; language: CodeLabLanguage }>();
const emit = defineEmits<{ "update:modelValue": [value: string]; run: [] }>();
const mount = ref<HTMLElement>();
const language = new Compartment();
let view: EditorView | undefined;

onMounted(() => {
  if (!mount.value) return;
  view = new EditorView({
    parent: mount.value,
    state: EditorState.create({
      doc: props.modelValue,
      extensions: [
        lineNumbers(), history(), drawSelection(), highlightActiveLine(), highlightActiveLineGutter(),
        bracketMatching(), indentOnInput(),
        language.of(props.language === "python" ? python() : javascript()),
        keymap.of([
          { key: "Mod-Enter", run: () => { emit("run"); return true; } },
          ...defaultKeymap, ...historyKeymap, indentWithTab,
        ]),
        EditorView.contentAttributes.of({ "aria-label": "实验台代码编辑器", spellcheck: "false" }),
        EditorView.updateListener.of((update) => {
          if (update.docChanged) emit("update:modelValue", update.state.doc.toString());
        }),
        EditorView.theme({
          "&": { height: "100%", backgroundColor: "#192321", color: "#d7e3de", fontSize: "14px" },
          ".cm-scroller": { fontFamily: "'Cascadia Code', 'JetBrains Mono', Consolas, monospace", lineHeight: "1.85", overflow: "auto" },
          ".cm-content": { padding: "18px 0", caretColor: "#a4d8bd" },
          ".cm-line": { padding: "0 20px 0 12px" },
          ".cm-gutters": { backgroundColor: "#192321", color: "#6f837a", border: "none", padding: "0 8px 0 12px" },
          ".cm-gutterElement": { padding: "0 6px" },
          ".cm-activeLine, .cm-activeLineGutter": { backgroundColor: "#23332d" },
          "&.cm-focused": { outline: "none" },
          "&.cm-focused .cm-selectionBackground, .cm-selectionBackground, ::selection": { backgroundColor: "#365348 !important" },
          ".cm-cursor": { borderLeftColor: "#b9e4cb" },
          ".cm-matchingBracket": { backgroundColor: "#3a584b", outline: "1px solid #5f8f78" },
        }, { dark: true }),
        syntaxHighlighting(HighlightStyle.define([
          { tag: tags.keyword, color: "#c6a3e1" },
          { tag: [tags.function(tags.variableName), tags.definition(tags.variableName)], color: "#a3d8be" },
          { tag: tags.string, color: "#dec58c" },
          { tag: tags.number, color: "#e3ab85" },
          { tag: tags.comment, color: "#7d9287", fontStyle: "italic" },
          { tag: tags.operator, color: "#bbd4c8" },
          { tag: tags.bool, color: "#e3ab85" },
        ])),
      ],
    }),
  });
});

watch(() => props.modelValue, (value) => {
  if (view && view.state.doc.toString() !== value) {
    view.dispatch({ changes: { from: 0, to: view.state.doc.length, insert: value } });
  }
});
watch(() => props.language, (value) => view?.dispatch({ effects: language.reconfigure(value === "python" ? python() : javascript()) }));
onBeforeUnmount(() => view?.destroy());
</script>

<template><div ref="mount" class="code-lab-editor" /></template>

<style scoped>
.code-lab-editor { height: 100%; min-height: 200px; min-width: 0; overflow: hidden; }
</style>
