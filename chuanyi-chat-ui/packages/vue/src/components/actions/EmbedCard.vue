<script setup lang="ts">
import type { EmbedAction } from "@chuanyi/chat-ui-core";

defineProps<{ action: EmbedAction }>();
</script>

<template>
  <div class="cy-embed-card">
    <span class="cy-embed-icon">📺</span>
    <span class="cy-embed-content">
      <span class="cy-embed-title">{{ action.title || "已嵌入主区域" }}</span>
      <span class="cy-embed-url">{{ action.url }}</span>
    </span>
  </div>
</template>

<style>
.cy-embed-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 1px dashed var(--cy-primary, #2563eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg-secondary, #f9fafb);
}
.cy-embed-icon { font-size: 18px; }
.cy-embed-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.cy-embed-title {
  font-weight: 500;
}
.cy-embed-url {
  font-size: 11px;
  color: var(--cy-text-muted, #6b7280);
  font-family: monospace;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
