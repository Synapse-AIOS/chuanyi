<script setup lang="ts">
import { computed } from "vue";
import type { ProgressAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: ProgressAction }>();

const pct = computed(() => {
  const t = props.action.progress.total;
  if (!t) return 0;
  return Math.min(100, Math.round((props.action.progress.current / t) * 100));
});

const statusClass = computed(() => `cy-progress-${props.action.status}`);
</script>

<template>
  <div :class="['cy-progress-card', statusClass]">
    <div class="cy-progress-header">
      <span class="cy-progress-title">{{ action.title || action.progress.label || "执行中" }}</span>
      <span class="cy-progress-counter">
        {{ action.progress.current }}/{{ action.progress.total }} ({{ pct }}%)
      </span>
    </div>
    <div class="cy-progress-bar">
      <div class="cy-progress-fill" :style="{ width: pct + '%' }"></div>
    </div>
    <div v-if="action.message" class="cy-progress-message">{{ action.message }}</div>
    <div v-if="action.eta_seconds && action.status === 'running'" class="cy-progress-eta">
      预计还需 {{ action.eta_seconds }} 秒
    </div>
  </div>
</template>

<style>
.cy-progress-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.cy-progress-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 13px;
}
.cy-progress-title {
  font-weight: 600;
  color: var(--cy-text, #1f2937);
}
.cy-progress-counter {
  color: var(--cy-text-muted, #6b7280);
  font-variant-numeric: tabular-nums;
}
.cy-progress-bar {
  height: 6px;
  background: var(--cy-bg-secondary, #f3f4f6);
  border-radius: 3px;
  overflow: hidden;
}
.cy-progress-fill {
  height: 100%;
  background: var(--cy-primary, #2563eb);
  transition: width 0.25s ease;
}
.cy-progress-completed .cy-progress-fill {
  background: var(--cy-color-success, #10b981);
}
.cy-progress-failed .cy-progress-fill {
  background: var(--cy-color-danger, #ef4444);
}
.cy-progress-message {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-progress-eta {
  font-size: 11.5px;
  color: var(--cy-text-muted, #6b7280);
}
</style>
