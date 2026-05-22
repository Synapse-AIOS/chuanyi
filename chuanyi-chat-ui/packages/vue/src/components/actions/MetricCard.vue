<script setup lang="ts">
import { computed } from "vue";
import type { CardAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: CardAction }>();

const cfg = computed(() => props.action.config || {});
const variant = computed(() => props.action.variant || "metric");

const trend = computed<{ direction: string; value: string; compared_to?: string } | null>(
  () => (cfg.value.trend as any) || null,
);

const kvItems = computed<Array<{ key: string; value: unknown }>>(() => {
  const v = cfg.value.items;
  return Array.isArray(v) ? (v as Array<{ key: string; value: unknown }>) : [];
});

function fmt(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}

const trendClass = computed(() => {
  if (!trend.value) return "";
  return `cy-trend-${trend.value.direction}`;
});
</script>

<template>
  <div :class="['cy-metric-card', `cy-variant-${variant}`]">
    <div v-if="action.title" class="cy-metric-title">{{ action.title }}</div>

    <!-- Metric -->
    <div v-if="variant === 'metric'" class="cy-metric-body">
      <div class="cy-metric-value-row">
        <span class="cy-metric-value">{{ fmt(cfg.value) }}</span>
        <span v-if="cfg.unit" class="cy-metric-unit">{{ cfg.unit }}</span>
      </div>
      <div v-if="trend" :class="['cy-metric-trend', trendClass]">
        <span class="cy-trend-icon">{{
          trend.direction === "up" ? "↑" : trend.direction === "down" ? "↓" : "—"
        }}</span>
        <span>{{ trend.value }}</span>
        <span v-if="trend.compared_to" class="cy-trend-cmp"> vs {{ trend.compared_to }}</span>
      </div>
    </div>

    <!-- KV -->
    <dl v-else-if="variant === 'kv'" class="cy-kv-list">
      <template v-for="(it, i) in kvItems" :key="i">
        <dt class="cy-kv-key">{{ it.key }}</dt>
        <dd class="cy-kv-val">{{ fmt(it.value) }}</dd>
      </template>
    </dl>

    <!-- Gauge fallback：纯数字展示 -->
    <div v-else class="cy-metric-body">
      <span class="cy-metric-value">{{ fmt(cfg.value) }}</span>
    </div>
  </div>
</template>

<style>
.cy-metric-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cy-metric-title {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
  font-weight: 500;
}
.cy-metric-value-row {
  display: flex;
  align-items: baseline;
  gap: 6px;
}
.cy-metric-value {
  font-size: 28px;
  font-weight: 600;
  color: var(--cy-text, #1f2937);
  line-height: 1.2;
}
.cy-metric-unit {
  font-size: 14px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-metric-trend {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 12px;
}
.cy-trend-up {
  color: var(--cy-color-success, #10b981);
}
.cy-trend-down {
  color: var(--cy-color-danger, #ef4444);
}
.cy-trend-flat {
  color: var(--cy-text-muted, #6b7280);
}
.cy-trend-cmp {
  color: var(--cy-text-muted, #6b7280);
}
.cy-kv-list {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 4px 16px;
  margin: 0;
}
.cy-kv-key {
  color: var(--cy-text-muted, #6b7280);
  font-size: 12px;
}
.cy-kv-val {
  margin: 0;
  font-size: 13px;
  color: var(--cy-text, #1f2937);
}
</style>
