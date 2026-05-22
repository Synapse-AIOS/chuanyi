<script setup lang="ts">
import type { LinkAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: LinkAction }>();
defineEmits<{ (e: "click"): void }>();

function targetFor(openIn: string | undefined): string {
  return openIn === "same_tab" ? "_self" : "_blank";
}
</script>

<template>
  <a
    :href="action.url"
    :target="targetFor(action.open_in)"
    rel="noopener noreferrer"
    :title="action.description || action.title"
    class="cy-link-card"
    @click="$emit('click')"
  >
    <span class="cy-link-icon">🔗</span>
    <span class="cy-link-content">
      <span class="cy-link-title">{{ action.title }}</span>
      <span v-if="action.description" class="cy-link-desc">{{ action.description }}</span>
    </span>
    <span class="cy-link-arrow">→</span>
  </a>
</template>

<style>
.cy-link-card {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  color: var(--cy-text, #1f2937);
  text-decoration: none;
  transition: all 0.15s ease;
}
.cy-link-card:hover {
  border-color: var(--cy-primary, #2563eb);
  background: var(--cy-bg-secondary, #f9fafb);
}
.cy-link-icon {
  font-size: 18px;
  flex-shrink: 0;
}
.cy-link-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
  min-width: 0;
}
.cy-link-title {
  font-weight: 500;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cy-link-desc {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cy-link-arrow {
  color: var(--cy-text-muted, #6b7280);
  font-size: 16px;
  flex-shrink: 0;
}
</style>
