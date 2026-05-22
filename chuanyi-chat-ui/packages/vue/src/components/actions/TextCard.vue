<script setup lang="ts">
import { computed } from "vue";
import type { TextAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: TextAction }>();

/**
 * 极简 markdown 渲染：支持
 *  - **bold** / *italic*
 *  - `inline code`
 *  - 行首 # / ## / ### 标题
 *  - 行首 - 列表
 *  - 段落分隔（双换行）
 *
 * 复杂 markdown 让宿主自己接 markdown-it（保持 SDK 体积小）
 */
function escapeHtml(s: string): string {
  return s
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderMarkdown(src: string): string {
  let html = escapeHtml(src);
  // headings
  html = html.replace(/^### (.+)$/gm, "<h4>$1</h4>");
  html = html.replace(/^## (.+)$/gm, "<h3>$1</h3>");
  html = html.replace(/^# (.+)$/gm, "<h2>$1</h2>");
  // bold / italic / code
  html = html.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  html = html.replace(/\*([^*]+)\*/g, "<em>$1</em>");
  html = html.replace(/`([^`]+)`/g, "<code>$1</code>");
  // list items
  html = html.replace(/^- (.+)$/gm, "<li>$1</li>");
  html = html.replace(/(<li>[\s\S]+?<\/li>)/g, "<ul>$1</ul>");
  // paragraphs
  html = html
    .split(/\n{2,}/)
    .map((block) => {
      if (/^<(h\d|ul|ol|pre)/.test(block.trim())) return block;
      return `<p>${block.replace(/\n/g, "<br/>")}</p>`;
    })
    .join("\n");
  return html;
}

const rendered = computed(() => renderMarkdown(props.action.content || ""));
const isMd = computed(() => props.action.format === "markdown");
const variantClass = computed(() => `cy-text-variant-${props.action.variant || "default"}`);
</script>

<template>
  <div :class="['cy-text-card', variantClass]">
    <div v-if="action.title" class="cy-text-title">{{ action.title }}</div>
    <div v-if="isMd" class="cy-text-body cy-md" v-html="rendered"></div>
    <pre v-else class="cy-text-body cy-plain">{{ action.content }}</pre>
  </div>
</template>

<style>
.cy-text-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 12px 14px;
  font-size: 14px;
  color: var(--cy-text, #1f2937);
}
.cy-text-title {
  font-weight: 600;
  margin-bottom: 6px;
}
.cy-text-body p {
  margin: 0 0 8px 0;
}
.cy-text-body p:last-child {
  margin-bottom: 0;
}
.cy-text-body code {
  background: var(--cy-bg-secondary, #f3f4f6);
  padding: 1px 6px;
  border-radius: 3px;
  font-family: var(--cy-font-mono, ui-monospace, monospace);
  font-size: 12.5px;
}
.cy-text-body h2,
.cy-text-body h3,
.cy-text-body h4 {
  margin: 12px 0 6px;
}
.cy-text-body ul {
  margin: 4px 0;
  padding-left: 20px;
}
.cy-plain {
  white-space: pre-wrap;
  margin: 0;
  font-family: inherit;
}
.cy-text-variant-info {
  border-color: var(--cy-color-info, #3b82f6);
  background: color-mix(in srgb, var(--cy-color-info, #3b82f6) 6%, transparent);
}
.cy-text-variant-warning {
  border-color: var(--cy-color-warning, #f59e0b);
  background: color-mix(in srgb, var(--cy-color-warning, #f59e0b) 6%, transparent);
}
.cy-text-variant-success {
  border-color: var(--cy-color-success, #10b981);
  background: color-mix(in srgb, var(--cy-color-success, #10b981) 6%, transparent);
}
.cy-text-variant-error {
  border-color: var(--cy-color-danger, #ef4444);
  background: color-mix(in srgb, var(--cy-color-danger, #ef4444) 6%, transparent);
}
</style>
