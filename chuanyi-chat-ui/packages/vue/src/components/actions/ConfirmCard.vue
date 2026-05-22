<script setup lang="ts">
import { ref } from "vue";
import type { ConfirmAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: ConfirmAction; disabled?: boolean }>();
const emit = defineEmits<{
  (e: "respond", payload: { promptId: string; choice: "confirm" | "cancel" }): void;
}>();

const submitted = ref(false);

function respond(choice: "confirm" | "cancel") {
  if (submitted.value || props.disabled) return;
  submitted.value = true;
  emit("respond", { promptId: props.action.prompt_id, choice });
}
</script>

<template>
  <div :class="['cy-confirm-card', `cy-variant-${action.variant || 'default'}`]">
    <div v-if="action.title" class="cy-confirm-title">{{ action.title }}</div>
    <div class="cy-confirm-body">{{ action.body }}</div>
    <ul v-if="action.details && action.details.length" class="cy-confirm-details">
      <li v-for="(d, i) in action.details" :key="i">
        <span class="cy-detail-key">{{ d.key }}</span>
        <span class="cy-detail-value">{{ d.value }}</span>
      </li>
    </ul>
    <div class="cy-confirm-actions">
      <button
        type="button"
        class="cy-btn cy-btn-cancel"
        :disabled="submitted || disabled"
        @click="respond('cancel')"
      >
        {{ action.cancel_label || "取消" }}
      </button>
      <button
        type="button"
        class="cy-btn cy-btn-confirm"
        :disabled="submitted || disabled"
        @click="respond('confirm')"
      >
        {{ action.confirm_label || "确认" }}
      </button>
    </div>
  </div>
</template>

<style>
.cy-confirm-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cy-variant-warning {
  border-left: 3px solid var(--cy-color-warning, #f59e0b);
}
.cy-variant-danger {
  border-left: 3px solid var(--cy-color-danger, #ef4444);
}
.cy-confirm-title {
  font-weight: 600;
  font-size: 14px;
  color: var(--cy-text, #1f2937);
}
.cy-confirm-body {
  font-size: 13.5px;
  color: var(--cy-text, #1f2937);
  line-height: 1.5;
}
.cy-confirm-details {
  margin: 0;
  padding: 8px 12px;
  background: var(--cy-bg-secondary, #f9fafb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 12.5px;
  list-style: none;
  display: grid;
  grid-template-columns: max-content 1fr;
  gap: 4px 12px;
}
.cy-confirm-details li {
  display: contents;
}
.cy-detail-key {
  color: var(--cy-text-muted, #6b7280);
}
.cy-detail-value {
  color: var(--cy-text, #1f2937);
}
.cy-confirm-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 4px;
}
.cy-btn {
  padding: 6px 14px;
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 13px;
  cursor: pointer;
  border: 1px solid var(--cy-border, #e5e7eb);
  background: var(--cy-bg, #ffffff);
  color: var(--cy-text, #1f2937);
  transition: all 0.12s ease;
}
.cy-btn:disabled {
  cursor: not-allowed;
  opacity: 0.55;
}
.cy-btn-confirm {
  background: var(--cy-primary, #2563eb);
  border-color: var(--cy-primary, #2563eb);
  color: #fff;
}
.cy-btn-confirm:hover:not(:disabled) {
  filter: brightness(0.95);
}
.cy-variant-danger .cy-btn-confirm {
  background: var(--cy-color-danger, #ef4444);
  border-color: var(--cy-color-danger, #ef4444);
}
.cy-variant-warning .cy-btn-confirm {
  background: var(--cy-color-warning, #f59e0b);
  border-color: var(--cy-color-warning, #f59e0b);
}
</style>
