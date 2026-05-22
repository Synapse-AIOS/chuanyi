<script setup lang="ts">
import { computed, ref } from "vue";
import type { TableAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: TableAction }>();

const sortKey = ref<string | null>(null);
const sortDir = ref<"asc" | "desc">("asc");

const columns = computed(() => props.action.config.columns || []);
const rawRows = computed(() => props.action.config.rows || []);
const pagination = computed(() => props.action.config.pagination);

const sortedRows = computed(() => {
  if (!sortKey.value) return rawRows.value;
  const key = sortKey.value;
  const dir = sortDir.value === "asc" ? 1 : -1;
  return [...rawRows.value].sort((a, b) => {
    const av = (a as Record<string, unknown>)[key];
    const bv = (b as Record<string, unknown>)[key];
    if (av === bv) return 0;
    if (av === undefined || av === null) return 1;
    if (bv === undefined || bv === null) return -1;
    return (av as number | string) < (bv as number | string) ? -dir : dir;
  });
});

function toggleSort(key: string) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === "asc" ? "desc" : "asc";
  } else {
    sortKey.value = key;
    sortDir.value = "asc";
  }
}

function fmt(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (typeof v === "object") return JSON.stringify(v);
  return String(v);
}
</script>

<template>
  <div class="cy-table-card">
    <div v-if="action.title" class="cy-table-title">{{ action.title }}</div>
    <div class="cy-table-wrap">
      <table class="cy-table">
        <thead>
          <tr>
            <th
              v-for="col in columns"
              :key="col.key"
              :style="{ width: typeof col.width === 'number' ? `${col.width}px` : col.width, textAlign: (col.align as any) || 'left' }"
              class="cy-th"
              @click="toggleSort(col.key)"
            >
              {{ col.label }}
              <span v-if="sortKey === col.key" class="cy-sort">{{ sortDir === "asc" ? "▲" : "▼" }}</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(row, i) in sortedRows" :key="i" class="cy-tr">
            <td
              v-for="col in columns"
              :key="col.key"
              :style="{ textAlign: (col.align as any) || 'left' }"
              class="cy-td"
            >
              {{ fmt((row as Record<string, unknown>)[col.key]) }}
            </td>
          </tr>
          <tr v-if="!sortedRows.length">
            <td :colspan="columns.length" class="cy-empty">无数据</td>
          </tr>
        </tbody>
      </table>
    </div>
    <div v-if="pagination" class="cy-table-pagination">
      第 {{ pagination.page }} 页 · 每页 {{ pagination.page_size }} · 共 {{ pagination.total }} 条
    </div>
    <div v-if="action.summary" class="cy-table-summary">{{ action.summary }}</div>
  </div>
</template>

<style>
.cy-table-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cy-table-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--cy-text, #1f2937);
}
.cy-table-wrap {
  overflow-x: auto;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
}
.cy-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
.cy-th,
.cy-td {
  padding: 8px 12px;
  border-bottom: 1px solid var(--cy-border, #e5e7eb);
}
.cy-th {
  background: var(--cy-bg-secondary, #f9fafb);
  font-weight: 600;
  color: var(--cy-text, #1f2937);
  cursor: pointer;
  user-select: none;
  white-space: nowrap;
}
.cy-tr:hover {
  background: var(--cy-bg-secondary, #f9fafb);
}
.cy-sort {
  margin-left: 4px;
  color: var(--cy-primary, #2563eb);
  font-size: 10px;
}
.cy-empty {
  text-align: center;
  color: var(--cy-text-muted, #6b7280);
  padding: 24px 0;
}
.cy-table-pagination {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
  text-align: right;
}
.cy-table-summary {
  font-size: 12px;
  color: var(--cy-text-muted, #6b7280);
  border-top: 1px dashed var(--cy-border, #e5e7eb);
  padding-top: 8px;
}
</style>
