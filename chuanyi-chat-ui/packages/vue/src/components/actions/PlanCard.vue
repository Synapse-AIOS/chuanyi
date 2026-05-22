<script setup lang="ts">
import type { PlanAction } from "@chuanyi/chat-ui-core";

defineProps<{ action: PlanAction }>();

const STATUS_LABEL: Record<string, string> = {
  pending: "待执行",
  running: "进行中",
  completed: "已完成",
  failed: "失败",
  skipped: "跳过",
};
</script>

<template>
  <div class="cy-plan-card">
    <div class="cy-plan-header">
      <span class="cy-plan-title">{{ action.title || "执行计划" }}</span>
      <span :class="['cy-plan-status', `cy-plan-${action.status}`]">{{ action.status }}</span>
    </div>

    <ol class="cy-plan-steps">
      <li
        v-for="(s, i) in action.steps"
        :key="s.index"
        :class="[
          'cy-plan-step',
          `cy-step-${s.status}`,
          { 'cy-step-current': action.current_step === i },
        ]"
      >
        <span class="cy-plan-marker">
          {{ s.status === "completed" ? "✓" : s.status === "failed" ? "✕" : i + 1 }}
        </span>
        <span class="cy-plan-content">
          <span class="cy-plan-step-title">{{ s.title }}</span>
          <span v-if="s.description" class="cy-plan-step-desc">{{ s.description }}</span>
        </span>
        <span class="cy-plan-step-status">{{ STATUS_LABEL[s.status] || s.status }}</span>
      </li>
    </ol>
  </div>
</template>

<style>
.cy-plan-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cy-plan-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.cy-plan-title {
  font-weight: 600;
  font-size: 14px;
}
.cy-plan-status {
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--cy-bg-secondary, #f3f4f6);
  color: var(--cy-text-muted, #6b7280);
}
.cy-plan-running {
  background: color-mix(in srgb, var(--cy-primary, #2563eb) 15%, transparent);
  color: var(--cy-primary, #2563eb);
}
.cy-plan-completed {
  background: color-mix(in srgb, var(--cy-color-success, #10b981) 15%, transparent);
  color: var(--cy-color-success, #10b981);
}
.cy-plan-failed {
  background: color-mix(in srgb, var(--cy-color-danger, #ef4444) 15%, transparent);
  color: var(--cy-color-danger, #ef4444);
}
.cy-plan-steps {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.cy-plan-step {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 8px;
  border-radius: var(--cy-radius-sm, 4px);
  background: var(--cy-bg-secondary, #f9fafb);
}
.cy-plan-step.cy-step-current {
  background: color-mix(in srgb, var(--cy-primary, #2563eb) 8%, transparent);
}
.cy-plan-marker {
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: 1px solid var(--cy-border, #e5e7eb);
  background: var(--cy-bg, #ffffff);
  color: var(--cy-text-muted, #6b7280);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-size: 11px;
  font-weight: 600;
}
.cy-step-completed .cy-plan-marker {
  background: var(--cy-color-success, #10b981);
  color: #fff;
  border-color: transparent;
}
.cy-step-running .cy-plan-marker {
  background: var(--cy-primary, #2563eb);
  color: #fff;
  border-color: transparent;
}
.cy-step-failed .cy-plan-marker {
  background: var(--cy-color-danger, #ef4444);
  color: #fff;
  border-color: transparent;
}
.cy-plan-content {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.cy-plan-step-title {
  font-size: 13px;
  font-weight: 500;
  color: var(--cy-text, #1f2937);
}
.cy-plan-step-desc {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-plan-step-status {
  font-size: 11px;
  color: var(--cy-text-muted, #6b7280);
}
</style>
