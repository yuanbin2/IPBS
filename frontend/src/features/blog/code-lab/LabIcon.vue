<script setup lang="ts">
withDefaults(defineProps<{ name: string; size?: number }>(), { size: 18 });
const paths: Record<string, string> = {
  code: "m8 5-7 7 7 7m8-14 7 7-7 7m-2-18-4 22",
  play: "m8 4 13 8-13 8z",
  stop: "M6 6h12v12H6z",
  close: "m6 6 12 12M6 18 18 6",
  reset: "M3 10a9 9 0 1 1 2 8M3 4v6h6",
  copy: "M9 9h12v12H9zM15 5V3H3v12h2",
  expand: "M8 3H3v5m13-5h5v5M3 16v5h5m13-5v5h-5",
  shrink: "M3 8h5V3m8 0v5h5M8 21v-5H3m18 0h-5v5",
  terminal: "m4 5 6 6-6 6m9 0h7",
  chevron: "m8 5 7 7-7 7",
  down: "m6 9 6 6 6-6",
  book: "M3 3h6a3 3 0 0 1 3 3v15a3 3 0 0 0-3-3H3zm18 0h-6a3 3 0 0 0-3 3v15a3 3 0 0 1 3-3h6z",
  clock: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18m0 4v5l3 2",
  check: "m5 12 4 4L19 6",
  bulb: "M9 21h6m-6-4h6v-2a7 7 0 1 0-6 0z",
  settings: "M4 7h16M4 17h16M8 4v6m8 4v6",
  back: "m10 5-7 7 7 7M3 12h18",
  folder: "M3 5h7l2 3h9v13H3z",
};
</script>

<template>
  <svg :width="size" :height="size" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path :d="paths[name] || paths.code" />
  </svg>
</template>
