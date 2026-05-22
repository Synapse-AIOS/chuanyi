<script setup lang="ts">
import { ref } from "vue";
import type { ChoiceAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: ChoiceAction; disabled?: boolean }>();
const emit = defineEmits<{
  (e: "respond", payload: { promptId: string; values: string[] }): void;
}>();

const selected = ref<Set<string>>(new Set());
const submitted = ref(false);

function toggle(value: string) {
  if (submitted.value) return;
  if (props.action.multi_select) {
    if (selected.value.has(value)) selected.value.delete(value);
    else selected.value.add(value);
  } else {
    submitted.value = true;
    selected.value = new Set([value]);
    emit("respond", {
      promptId: props.action.prompt_id,
      values: [value],
    });
  }
}

function submitMulti() {
  if (submitted.value || !selected.value.size) return;
  submitted.value = true;
  emit("respond", {
    promptId: props.action.prompt_id,
    values: Array.from(selected.value),
  });
}
</script>

<template>
  <div :class="['cy-choice-card', `cy-choice-variant-${action.variant || 'buttons'}`]">
    <div v-if="action.title" class="cy-choice-title">{{ action.title }}</div>
    <div v-if="action.body" class="cy-choice-body">{{ action.body }}</div>

    <!-- buttons / radio -->
    <div v-if="action.variant !== 'select'" class="cy-choice-options">
      <button
        v-for="opt in action.options"
        :key="opt.value"
        type="button"
        :class="['cy-choice-opt', { 'cy-selected': selected.has(opt.value) }]"
        :disabled="submitted || disabled"
        @click="toggle(opt.value)"
      >
        <span v-if="opt.icon" class="cy-choice-icon">{{ opt.icon }}</span>
        <span class="cy-choice-content">
          <span class="cy-choice-label">{{ opt.label }}</span>
          <span v-if="opt.description" class="cy-choice-desc">{{ opt.description }}</span>
        </span>
        <span v-if="action.multi_select && selected.has(opt.value)" class="cy-choice-check">✓</span>
      </button>
    </div>

    <!-- select 兜底 -->
    <select
      v-else
      class="cy-choice-select"
      :disabled="submitted || disabled"
      @change="(e) => toggle((e.target as HTMLSelectElement).value)"
    >
      <option value="">请选择…</option>
      <option v-for="opt in action.options" :key="opt.value" :value="opt.value">
        {{ opt.label }}
      </option>
    </select>

    <div v-if="action.multi_select" class="cy-choice-actions">
      <button
        type="button"
        class="cy-btn cy-btn-confirm"
        :disabled="submitted || !selected.size"
        @click="submitMulti"
      >
        提交（{{ selected.size }}）
      </button>
    </div>
  </div>
</template>

<style>
.cy-choice-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cy-choice-title {
  font-weight: 600;
  font-size: 14px;
}
.cy-choice-body {
  font-size: 13px;
  color: var(--cy-text, #1f2937);
}
.cy-choice-options {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.cy-choice-opt {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 8px 12px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
  background: var(--cy-bg, #ffffff);
  font-size: 13px;
  cursor: pointer;
  color: var(--cy-text, #1f2937);
}
.cy-choice-opt:hover:not(:disabled) {
  border-color: var(--cy-primary, #2563eb);
  background: var(--cy-bg-secondary, #f9fafb);
}
.cy-choice-opt:disabled {
  cursor: not-allowed;
  opacity: 0.6;
}
.cy-choice-opt.cy-selected {
  border-color: var(--cy-primary, #2563eb);
  background: color-mix(in srgb, var(--cy-primary, #2563eb) 10%, transparent);
}
.cy-choice-icon {
  font-size: 14px;
}
.cy-choice-content {
  display: flex;
  flex-direction: column;
  text-align: left;
}
.cy-choice-label {
  font-weight: 500;
}
.cy-choice-desc {
  font-size: 11.5px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-choice-check {
  margin-left: 4px;
  color: var(--cy-primary, #2563eb);
  font-weight: bold;
}
.cy-choice-select {
  padding: 6px 10px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 13px;
  background: var(--cy-bg, #ffffff);
}
.cy-choice-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}
</style>
