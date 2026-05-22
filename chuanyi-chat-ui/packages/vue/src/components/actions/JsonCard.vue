<script setup lang="ts">
import { computed, ref } from "vue";
import type { JsonAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: JsonAction }>();

const collapsed = ref(false);

const pretty = computed(() => {
  try {
    return JSON.stringify(props.action.content, null, 2);
  } catch {
    return String(props.action.content);
  }
});

function toggle() {
  if (props.action.collapsible !== false) collapsed.value = !collapsed.value;
}
</script>

<template>
  <div class="cy-json-card">
    <div class="cy-json-header" @click="toggle">
      <span class="cy-json-title">{{ action.title || "JSON" }}</span>
      <span v-if="action.collapsible !== false" class="cy-json-toggle">
        {{ collapsed ? "▶" : "▼" }}
      </span>
    </div>
    <pre v-if="!collapsed" class="cy-json-body">{{ pretty }}</pre>
  </div>
</template>

<style>
.cy-json-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  overflow: hidden;
}
.cy-json-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 6px 10px;
  background: var(--cy-bg-secondary, #f3f4f6);
  cursor: pointer;
  user-select: none;
  border-bottom: 1px solid var(--cy-border, #e5e7eb);
  font-size: 12px;
}
.cy-json-title {
  font-weight: 600;
  color: var(--cy-text, #1f2937);
}
.cy-json-toggle {
  color: var(--cy-text-muted, #6b7280);
}
.cy-json-body {
  margin: 0;
  padding: 12px;
  font-size: 12px;
  font-family: var(--cy-font-mono, ui-monospace, monospace);
  background: var(--cy-bg, #ffffff);
  color: var(--cy-text, #1f2937);
  overflow-x: auto;
  max-height: 360px;
  overflow-y: auto;
  line-height: 1.5;
}
</style>
