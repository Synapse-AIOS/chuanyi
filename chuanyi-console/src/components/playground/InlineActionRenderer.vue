<script setup lang="ts">
/**
 * Console 内联 ActionRenderer —— Playground 演示用。
 *
 * 不引用 @chuanyi/chat-ui-vue，因为 console 与 SDK 是两个独立 monorepo。
 * 简化版：覆盖 16 种 Action 中最常见的几种（够 demo），复杂的 fallback 显示 JSON。
 *
 * 真实集成 SDK 是 Sprint 6.x 的事（需要把 chuanyi-console 也加入 chat-ui workspace）。
 */
import { computed, ref } from "vue";

const props = defineProps<{ action: any }>();
defineEmits<{ (e: "respond", payload: any): void }>();

const fmt = (v: unknown) =>
  v === null || v === undefined
    ? "—"
    : typeof v === "object"
      ? JSON.stringify(v)
      : String(v);

const isLink = computed(
  () => props.action?.type === "navigation" && props.action?.subtype === "link",
);
const isEmbed = computed(
  () => props.action?.type === "navigation" && props.action?.subtype === "embed",
);
const isChart = computed(
  () => props.action?.type === "render" && props.action?.subtype === "chart",
);
const isTable = computed(
  () => props.action?.type === "render" && props.action?.subtype === "table",
);
const isCard = computed(
  () => props.action?.type === "render" && props.action?.subtype === "card",
);
const isText = computed(
  () => props.action?.type === "render" && props.action?.subtype === "text",
);
const isCode = computed(
  () => props.action?.type === "render" && props.action?.subtype === "code",
);
const isJson = computed(
  () => props.action?.type === "render" && props.action?.subtype === "json",
);
const isReceipt = computed(
  () => props.action?.type === "workflow" && props.action?.subtype === "receipt",
);
const isProgress = computed(
  () => props.action?.type === "workflow" && props.action?.subtype === "progress",
);

const collapsed = ref(false);
const pretty = computed(() => {
  try {
    return JSON.stringify(props.action.content ?? props.action, null, 2);
  } catch {
    return String(props.action);
  }
});
</script>

<template>
  <!-- Link -->
  <a
    v-if="isLink"
    :href="action.url"
    target="_blank"
    rel="noopener noreferrer"
    class="cy-link"
  >
    🔗 {{ action.title || action.url }}
    <span class="cy-arrow">→</span>
  </a>

  <!-- Embed -->
  <div v-else-if="isEmbed" class="cy-embed">
    <div class="cy-card-title">{{ action.title || "嵌入页面" }}</div>
    <iframe
      :src="action.url"
      style="width:100%; height:300px; border: 1px solid #e5e7eb; border-radius: 4px;"
    />
  </div>

  <!-- Chart：简化版，仅展示配置 + summary -->
  <div v-else-if="isChart" class="cy-card">
    <div class="cy-card-title">📊 {{ action.title || "图表" }} ({{ action.chart_type }})</div>
    <div v-if="action.config?.x_axis?.data" class="cy-chart-xaxis">
      <strong>X 轴：</strong>{{ action.config.x_axis.data.join(", ") }}
    </div>
    <div v-if="action.config?.series" class="cy-chart-series">
      <div v-for="(s, i) in action.config.series" :key="i">
        <strong>{{ s.name || `Series ${i + 1}` }}：</strong>{{ JSON.stringify(s.data) }}
      </div>
    </div>
    <div v-if="action.summary" class="cy-summary">{{ action.summary }}</div>
    <details class="cy-pg-details">
      <summary>原始 ChartAction</summary>
      <pre>{{ JSON.stringify(action, null, 2) }}</pre>
    </details>
  </div>

  <!-- Table -->
  <div v-else-if="isTable" class="cy-card">
    <div class="cy-card-title">📋 {{ action.title || "表格" }}</div>
    <table class="cy-table">
      <thead>
        <tr>
          <th v-for="c in action.config?.columns || []" :key="c.key">{{ c.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(row, i) in action.config?.rows || []" :key="i">
          <td v-for="c in action.config?.columns || []" :key="c.key">
            {{ fmt(row[c.key]) }}
          </td>
        </tr>
        <tr v-if="!(action.config?.rows || []).length">
          <td :colspan="(action.config?.columns || []).length || 1" class="cy-empty">无数据</td>
        </tr>
      </tbody>
    </table>
    <div v-if="action.config?.pagination" class="cy-pagination">
      第 {{ action.config.pagination.page }} 页 / 共 {{ action.config.pagination.total }} 条
    </div>
    <div v-if="action.summary" class="cy-summary">{{ action.summary }}</div>
  </div>

  <!-- Card -->
  <div v-else-if="isCard" class="cy-card cy-metric">
    <div class="cy-card-title">{{ action.title || "指标" }}</div>

    <!-- v0.4.4: kv 变体 —— 客户详情这种多字段卡片 -->
    <dl
      v-if="action.variant === 'kv' && Array.isArray(action.config?.items) && action.config.items.length"
      class="cy-kv-list"
    >
      <template v-for="(it, i) in action.config.items" :key="i">
        <dt class="cy-kv-key">{{ it.label || it.key }}</dt>
        <dd class="cy-kv-val">{{ fmt(it.value) }}</dd>
      </template>
    </dl>

    <!-- metric 变体（默认）：单值 + 单位 + 趋势 -->
    <template v-else>
      <div class="cy-metric-row">
        <span class="cy-metric-value">{{ fmt(action.config?.value) }}</span>
        <span v-if="action.config?.unit" class="cy-metric-unit">{{ action.config.unit }}</span>
      </div>
      <div v-if="action.config?.trend" class="cy-trend">
        {{ action.config.trend.direction === "up" ? "↑" : "↓" }} {{ action.config.trend.value }}
        <span v-if="action.config.trend.compared_to"> vs {{ action.config.trend.compared_to }}</span>
      </div>
    </template>
  </div>

  <!-- Text -->
  <div v-else-if="isText" class="cy-card cy-text-card">
    <div v-if="action.title" class="cy-card-title">{{ action.title }}</div>
    <div class="cy-text-body">{{ action.content }}</div>
  </div>

  <!-- Code -->
  <div v-else-if="isCode" class="cy-card cy-code-card">
    <div class="cy-card-title">
      <span class="cy-code-lang">{{ action.language }}</span>
      <span v-if="action.filename"> · {{ action.filename }}</span>
    </div>
    <pre class="cy-code-body">{{ action.content }}</pre>
  </div>

  <!-- Json -->
  <div v-else-if="isJson" class="cy-card cy-json-card">
    <div class="cy-card-title" @click="collapsed = !collapsed" style="cursor:pointer;">
      {{ action.title || "JSON" }} {{ collapsed ? "▶" : "▼" }}
    </div>
    <pre v-if="!collapsed" class="cy-code-body">{{ pretty }}</pre>
  </div>

  <!-- Receipt -->
  <div v-else-if="isReceipt" :class="['cy-card', `cy-receipt-${action.status}`]">
    <div class="cy-card-title">
      {{ action.status === "success" ? "✓" : "✗" }} {{ action.title || "执行结果" }}
    </div>
    <div class="cy-summary" style="font-size:14px;">{{ action.summary }}</div>
    <ul v-if="action.details" class="cy-receipt-details">
      <li v-for="(d, i) in action.details" :key="i">
        <strong>{{ d.step || "—" }}</strong> · {{ d.status }}: {{ d.message }}
      </li>
    </ul>
    <div v-if="action.artifacts" class="cy-artifacts">
      <a
        v-for="(a, i) in action.artifacts"
        :key="i"
        :href="a.url"
        target="_blank"
        class="cy-artifact"
      >
        ⬇ {{ a.title }}
      </a>
    </div>
  </div>

  <!-- Progress -->
  <div v-else-if="isProgress" class="cy-card">
    <div class="cy-card-title">{{ action.title || action.progress?.label || "进度" }}</div>
    <div class="cy-progress-bar">
      <div
        class="cy-progress-fill"
        :style="{ width: ((action.progress?.current || 0) / Math.max(action.progress?.total || 1, 1) * 100) + '%' }"
      ></div>
    </div>
    <div class="cy-progress-text">
      {{ action.progress?.current }}/{{ action.progress?.total }} · {{ action.status }}
    </div>
  </div>

  <!-- 其它（Confirm/Choice/Input/Form/Upload/Plan）：JSON 兜底 -->
  <details v-else class="cy-card">
    <summary class="cy-card-title">
      {{ action.type }}.{{ action.subtype }} {{ action.title ? "· " + action.title : "" }}
    </summary>
    <pre class="cy-code-body">{{ JSON.stringify(action, null, 2) }}</pre>
  </details>
</template>

<style scoped>
.cy-card {
  border: 1px solid #e5e7eb;
  border-radius: 6px;
  padding: 12px;
  background: #fff;
}
.cy-card-title {
  font-weight: 600;
  font-size: 13px;
  margin-bottom: 8px;
  color: #1f2937;
}
.cy-link {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 8px 12px;
  border: 1px solid #e5e7eb;
  border-radius: 4px;
  text-decoration: none;
  color: #1f2937;
  background: #fff;
}
.cy-link:hover {
  border-color: #2563eb;
  color: #2563eb;
}
.cy-arrow { color: #6b7280; }
.cy-summary {
  margin-top: 8px;
  padding-top: 8px;
  border-top: 1px dashed #e5e7eb;
  font-size: 12px;
  color: #6b7280;
}
.cy-kv-list {
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 6px 16px;
  margin: 8px 0 0;
}
.cy-kv-key {
  color: #6b7280;
  font-size: 12px;
  align-self: center;
}
.cy-kv-val {
  margin: 0;
  font-size: 13px;
  color: #1f2937;
  word-break: break-all;
}
.cy-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}
.cy-table th, .cy-table td {
  padding: 6px 10px;
  border-bottom: 1px solid #e5e7eb;
  text-align: left;
}
.cy-table th { background: #f9fafb; font-weight: 600; }
.cy-empty { text-align: center; color: #9ca3af; padding: 16px 0; }
.cy-pagination {
  font-size: 11.5px;
  color: #6b7280;
  text-align: right;
  margin-top: 6px;
}
.cy-metric-row { display: flex; align-items: baseline; gap: 6px; }
.cy-metric-value { font-size: 28px; font-weight: 600; }
.cy-metric-unit { font-size: 13px; color: #6b7280; }
.cy-trend { font-size: 12px; color: #10b981; margin-top: 4px; }
.cy-text-body { font-size: 13.5px; white-space: pre-wrap; }
.cy-code-lang { font-size: 11px; color: #6b7280; text-transform: uppercase; font-weight: 600; }
.cy-code-body {
  margin: 0;
  padding: 8px 10px;
  background: #f7f7f9;
  border-radius: 4px;
  font-size: 11.5px;
  font-family: ui-monospace, monospace;
  overflow-x: auto;
  white-space: pre-wrap;
  max-height: 280px;
  overflow-y: auto;
}
.cy-receipt-success { border-left: 3px solid #10b981; }
.cy-receipt-failed { border-left: 3px solid #ef4444; }
.cy-receipt-partial_success { border-left: 3px solid #f59e0b; }
.cy-receipt-details { margin: 6px 0; padding-left: 16px; font-size: 12px; }
.cy-artifacts { display: flex; gap: 6px; flex-wrap: wrap; margin-top: 6px; }
.cy-artifact {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 4px 10px;
  border: 1px solid #e5e7eb;
  border-radius: 4px;
  font-size: 12px;
  text-decoration: none;
  color: #1f2937;
}
.cy-artifact:hover { border-color: #2563eb; color: #2563eb; }
.cy-progress-bar {
  height: 6px;
  background: #f3f4f6;
  border-radius: 3px;
  overflow: hidden;
}
.cy-progress-fill {
  height: 100%;
  background: #2563eb;
  transition: width 0.25s ease;
}
.cy-progress-text { font-size: 12px; color: #6b7280; margin-top: 4px; }
.cy-pg-details { margin-top: 8px; font-size: 11.5px; }
.cy-pg-details summary { cursor: pointer; color: #6b7280; }
.cy-chart-series { font-size: 12.5px; margin-top: 4px; }
.cy-chart-xaxis { font-size: 12.5px; margin-top: 4px; }
.cy-embed { display: flex; flex-direction: column; gap: 6px; }
</style>
