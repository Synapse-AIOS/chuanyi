<script setup lang="ts">
import { ref } from "vue";
import type { CodeAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: CodeAction }>();
const copied = ref(false);

async function copy() {
  try {
    await navigator.clipboard.writeText(props.action.content || "");
    copied.value = true;
    setTimeout(() => (copied.value = false), 1500);
  } catch {
    // ignore
  }
}
</script>

<template>
  <div class="cy-code-card">
    <div class="cy-code-header">
      <span class="cy-code-lang">{{ action.language || "text" }}</span>
      <span v-if="action.filename" class="cy-code-filename">{{ action.filename }}</span>
      <span class="cy-code-spacer"></span>
      <button
        v-if="action.copyable !== false"
        type="button"
        class="cy-code-copy"
        @click="copy"
      >
        {{ copied ? "已复制" : "复制" }}
      </button>
    </div>
    <pre class="cy-code-body"><code>{{ action.content }}</code></pre>
  </div>
</template>

<style>
.cy-code-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  overflow: hidden;
}
.cy-code-header {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 10px;
  background: var(--cy-bg-secondary, #f3f4f6);
  border-bottom: 1px solid var(--cy-border, #e5e7eb);
  font-size: 12px;
}
.cy-code-lang {
  text-transform: uppercase;
  font-weight: 600;
  color: var(--cy-text-muted, #6b7280);
}
.cy-code-filename {
  color: var(--cy-text-muted, #6b7280);
  font-family: var(--cy-font-mono, ui-monospace, monospace);
}
.cy-code-spacer {
  flex: 1;
}
.cy-code-copy {
  background: transparent;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: 4px;
  padding: 2px 8px;
  font-size: 11px;
  color: var(--cy-text, #1f2937);
  cursor: pointer;
}
.cy-code-copy:hover {
  background: var(--cy-bg, #ffffff);
}
.cy-code-body {
  margin: 0;
  padding: 12px;
  font-size: 12.5px;
  font-family: var(--cy-font-mono, ui-monospace, monospace);
  background: var(--cy-bg, #ffffff);
  color: var(--cy-text, #1f2937);
  overflow-x: auto;
  white-space: pre;
  line-height: 1.5;
}
</style>
