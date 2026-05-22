<script setup lang="ts">
import { computed } from "vue";
import type { ReceiptAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: ReceiptAction }>();

const statusClass = computed(() => `cy-receipt-${props.action.status}`);

const STATUS_ICON: Record<string, string> = {
  success: "✓",
  partial_success: "!",
  failed: "✕",
};

function fmtSize(bytes?: number | null): string {
  if (!bytes) return "";
  if (bytes < 1024) return `${bytes}B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)}KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)}MB`;
}
</script>

<template>
  <div :class="['cy-receipt-card', statusClass]">
    <div class="cy-receipt-header">
      <span class="cy-receipt-icon">{{ STATUS_ICON[action.status] || "i" }}</span>
      <div class="cy-receipt-main">
        <div v-if="action.title" class="cy-receipt-title">{{ action.title }}</div>
        <div class="cy-receipt-summary">{{ action.summary }}</div>
      </div>
      <span v-if="action.duration_ms" class="cy-receipt-dur">{{ action.duration_ms }}ms</span>
    </div>

    <ul v-if="action.details && action.details.length" class="cy-receipt-details">
      <li v-for="(d, i) in action.details" :key="i" class="cy-receipt-detail">
        <span :class="['cy-receipt-detail-status', `cy-status-${d.status}`]">
          {{ d.status === "ok" ? "✓" : "✕" }}
        </span>
        <span v-if="d.step" class="cy-receipt-detail-step">{{ d.step }}</span>
        <span class="cy-receipt-detail-msg">{{ d.message }}</span>
      </li>
    </ul>

    <div v-if="action.artifacts && action.artifacts.length" class="cy-receipt-artifacts">
      <a
        v-for="(a, i) in action.artifacts"
        :key="i"
        :href="a.url"
        target="_blank"
        rel="noopener noreferrer"
        class="cy-receipt-artifact"
      >
        <span class="cy-artifact-icon">⬇</span>
        <span class="cy-artifact-title">{{ a.title }}</span>
        <span v-if="a.size_bytes" class="cy-artifact-size">{{ fmtSize(a.size_bytes) }}</span>
      </a>
    </div>
  </div>
</template>

<style>
.cy-receipt-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 12px 14px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cy-receipt-success {
  border-left: 3px solid var(--cy-color-success, #10b981);
}
.cy-receipt-partial_success {
  border-left: 3px solid var(--cy-color-warning, #f59e0b);
}
.cy-receipt-failed {
  border-left: 3px solid var(--cy-color-danger, #ef4444);
}
.cy-receipt-header {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.cy-receipt-icon {
  flex-shrink: 0;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  font-weight: 700;
  font-size: 13px;
  color: #fff;
  background: var(--cy-color-success, #10b981);
}
.cy-receipt-partial_success .cy-receipt-icon {
  background: var(--cy-color-warning, #f59e0b);
}
.cy-receipt-failed .cy-receipt-icon {
  background: var(--cy-color-danger, #ef4444);
}
.cy-receipt-main {
  flex: 1;
}
.cy-receipt-title {
  font-weight: 600;
  font-size: 13.5px;
  color: var(--cy-text, #1f2937);
  margin-bottom: 2px;
}
.cy-receipt-summary {
  font-size: 13px;
  color: var(--cy-text, #1f2937);
}
.cy-receipt-dur {
  flex-shrink: 0;
  font-size: 11.5px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-receipt-details {
  list-style: none;
  margin: 0;
  padding: 6px 8px;
  background: var(--cy-bg-secondary, #f9fafb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 12px;
}
.cy-receipt-detail {
  display: flex;
  gap: 6px;
  padding: 2px 0;
  align-items: baseline;
}
.cy-receipt-detail-status {
  font-weight: 700;
  width: 12px;
  text-align: center;
}
.cy-status-ok {
  color: var(--cy-color-success, #10b981);
}
.cy-status-error {
  color: var(--cy-color-danger, #ef4444);
}
.cy-receipt-detail-step {
  font-weight: 500;
  color: var(--cy-text-muted, #6b7280);
  margin-right: 4px;
}
.cy-receipt-detail-msg {
  color: var(--cy-text, #1f2937);
}
.cy-receipt-artifacts {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.cy-receipt-artifact {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 12.5px;
  text-decoration: none;
  color: var(--cy-text, #1f2937);
}
.cy-receipt-artifact:hover {
  border-color: var(--cy-primary, #2563eb);
  color: var(--cy-primary, #2563eb);
}
.cy-artifact-icon {
  font-size: 13px;
}
.cy-artifact-size {
  font-size: 11.5px;
  color: var(--cy-text-muted, #6b7280);
}
</style>
