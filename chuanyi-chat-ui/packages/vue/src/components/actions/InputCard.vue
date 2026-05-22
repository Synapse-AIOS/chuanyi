<script setup lang="ts">
import { computed, ref } from "vue";
import type { InputAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: InputAction; disabled?: boolean }>();
const emit = defineEmits<{
  (e: "respond", payload: { promptId: string; value: string | number }): void;
}>();

const value = ref<string>(
  props.action.default_value !== undefined && props.action.default_value !== null
    ? String(props.action.default_value)
    : "",
);
const submitted = ref(false);
const error = ref<string | null>(null);

const inputType = computed(() => props.action.input_type || "text");

function validate(): boolean {
  const raw = value.value.trim();
  if (props.action.required && !raw) {
    error.value = "此项必填";
    return false;
  }
  const v = props.action.validation;
  if (v) {
    if (v.pattern) {
      try {
        const re = new RegExp(v.pattern);
        if (raw && !re.test(raw)) {
          error.value = "格式不合规";
          return false;
        }
      } catch {
        // ignore bad pattern
      }
    }
    if (v.max_length && raw.length > v.max_length) {
      error.value = `长度不超过 ${v.max_length}`;
      return false;
    }
    if (inputType.value === "number") {
      const num = Number(raw);
      if (Number.isNaN(num)) {
        error.value = "需要数字";
        return false;
      }
      if (v.min !== undefined && num < v.min) {
        error.value = `不小于 ${v.min}`;
        return false;
      }
      if (v.max !== undefined && num > v.max) {
        error.value = `不大于 ${v.max}`;
        return false;
      }
    }
  }
  error.value = null;
  return true;
}

function submit() {
  if (submitted.value || props.disabled) return;
  if (!validate()) return;
  submitted.value = true;
  const out =
    inputType.value === "number" && value.value !== ""
      ? Number(value.value)
      : value.value;
  emit("respond", { promptId: props.action.prompt_id, value: out });
}
</script>

<template>
  <div class="cy-input-card">
    <div v-if="action.title" class="cy-input-title">{{ action.title }}</div>
    <div v-if="action.body" class="cy-input-body">{{ action.body }}</div>

    <textarea
      v-if="inputType === 'textarea'"
      v-model="value"
      class="cy-input-field cy-textarea"
      :placeholder="action.placeholder || ''"
      :disabled="submitted || disabled"
      rows="4"
    />
    <input
      v-else
      v-model="value"
      class="cy-input-field"
      :type="inputType"
      :placeholder="action.placeholder || ''"
      :disabled="submitted || disabled"
      @keyup.enter="submit"
    />

    <div v-if="error" class="cy-input-error">{{ error }}</div>

    <div class="cy-input-actions">
      <button
        type="button"
        class="cy-btn cy-btn-confirm"
        :disabled="submitted || disabled"
        @click="submit"
      >
        {{ submitted ? "已提交" : "提交" }}
      </button>
    </div>
  </div>
</template>

<style>
.cy-input-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.cy-input-title {
  font-weight: 600;
  font-size: 14px;
}
.cy-input-body {
  font-size: 13px;
  color: var(--cy-text, #1f2937);
}
.cy-input-field {
  padding: 8px 10px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 13px;
  font-family: inherit;
  background: var(--cy-bg, #ffffff);
  color: var(--cy-text, #1f2937);
}
.cy-input-field:focus {
  outline: none;
  border-color: var(--cy-primary, #2563eb);
  box-shadow: 0 0 0 2px color-mix(in srgb, var(--cy-primary, #2563eb) 20%, transparent);
}
.cy-textarea {
  resize: vertical;
  min-height: 80px;
}
.cy-input-error {
  color: var(--cy-color-danger, #ef4444);
  font-size: 12px;
}
.cy-input-actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 4px;
}
</style>
