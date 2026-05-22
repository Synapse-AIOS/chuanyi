<script setup lang="ts">
import { computed, reactive, ref } from "vue";
import type { FormAction, FormField } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: FormAction; disabled?: boolean }>();
const emit = defineEmits<{
  (e: "respond", payload: { promptId: string; values: Record<string, unknown> }): void;
}>();

const values = reactive<Record<string, unknown>>({});
const errors = reactive<Record<string, string | null>>({});
const submitted = ref(false);

// 初始化默认值
for (const f of props.action.fields) {
  if (f.default_value !== undefined && f.default_value !== null) {
    values[f.name] = f.default_value;
  } else if (f.type === "checkbox") {
    values[f.name] = false;
  } else if (f.type === "multiselect") {
    values[f.name] = [];
  } else {
    values[f.name] = "";
  }
}

function validateOne(f: FormField): boolean {
  const v = values[f.name];
  if (f.required) {
    if (v === undefined || v === null || v === "" || (Array.isArray(v) && v.length === 0)) {
      errors[f.name] = "必填";
      return false;
    }
  }
  const val = f.validation;
  if (val && typeof v === "string" && v) {
    if (val.pattern) {
      try {
        if (!new RegExp(val.pattern).test(v)) {
          errors[f.name] = "格式不合规";
          return false;
        }
      } catch {
        // ignore
      }
    }
    if (val.max_length && v.length > val.max_length) {
      errors[f.name] = `不超过 ${val.max_length} 字`;
      return false;
    }
  }
  if (val && f.type === "number" && v !== "") {
    const num = Number(v);
    if (Number.isNaN(num)) {
      errors[f.name] = "需要数字";
      return false;
    }
    if (val.min !== undefined && num < val.min) {
      errors[f.name] = `不小于 ${val.min}`;
      return false;
    }
    if (val.max !== undefined && num > val.max) {
      errors[f.name] = `不大于 ${val.max}`;
      return false;
    }
  }
  errors[f.name] = null;
  return true;
}

function submit() {
  if (submitted.value || props.disabled) return;
  let ok = true;
  for (const f of props.action.fields) {
    if (!validateOne(f)) ok = false;
  }
  if (!ok) return;
  submitted.value = true;
  emit("respond", { promptId: props.action.prompt_id, values: { ...values } });
}

const layoutClass = computed(() => `cy-form-${props.action.layout || "vertical"}`);
</script>

<template>
  <div :class="['cy-form-card', layoutClass]">
    <div v-if="action.title" class="cy-form-title">{{ action.title }}</div>
    <div v-if="action.description" class="cy-form-desc">{{ action.description }}</div>

    <div class="cy-form-fields">
      <div v-for="f in action.fields" :key="f.name" class="cy-field">
        <label class="cy-field-label">
          {{ f.label }}<span v-if="f.required" class="cy-required">*</span>
        </label>

        <input
          v-if="['text', 'email', 'number', 'date'].includes(f.type)"
          v-model="values[f.name]"
          :type="f.type === 'number' ? 'number' : f.type"
          :placeholder="f.placeholder || ''"
          :disabled="submitted || disabled"
          class="cy-field-input"
        />

        <textarea
          v-else-if="f.type === 'textarea'"
          v-model="values[f.name]"
          :placeholder="f.placeholder || ''"
          :disabled="submitted || disabled"
          class="cy-field-input cy-field-textarea"
          rows="3"
        />

        <select
          v-else-if="f.type === 'select'"
          v-model="values[f.name]"
          :disabled="submitted || disabled"
          class="cy-field-input"
        >
          <option value="">请选择…</option>
          <option v-for="o in f.options || []" :key="o.value" :value="o.value">
            {{ o.label }}
          </option>
        </select>

        <div v-else-if="f.type === 'multiselect'" class="cy-field-multi">
          <label v-for="o in f.options || []" :key="o.value" class="cy-checkbox-row">
            <input
              type="checkbox"
              :value="o.value"
              :checked="(values[f.name] as string[])?.includes(o.value)"
              :disabled="submitted || disabled"
              @change="(e) => {
                const arr = (values[f.name] as string[]) || [];
                if ((e.target as HTMLInputElement).checked) {
                  if (!arr.includes(o.value)) arr.push(o.value);
                } else {
                  const idx = arr.indexOf(o.value);
                  if (idx >= 0) arr.splice(idx, 1);
                }
                values[f.name] = [...arr];
              }"
            />
            <span>{{ o.label }}</span>
          </label>
        </div>

        <div v-else-if="f.type === 'radio'" class="cy-field-multi">
          <label v-for="o in f.options || []" :key="o.value" class="cy-radio-row">
            <input
              type="radio"
              :name="f.name"
              :value="o.value"
              :checked="values[f.name] === o.value"
              :disabled="submitted || disabled"
              @change="values[f.name] = o.value"
            />
            <span>{{ o.label }}</span>
          </label>
        </div>

        <label v-else-if="f.type === 'checkbox'" class="cy-checkbox-row">
          <input
            type="checkbox"
            :checked="!!values[f.name]"
            :disabled="submitted || disabled"
            @change="(e) => (values[f.name] = (e.target as HTMLInputElement).checked)"
          />
          <span>{{ f.description || f.label }}</span>
        </label>

        <div v-if="f.description && f.type !== 'checkbox'" class="cy-field-desc">
          {{ f.description }}
        </div>
        <div v-if="errors[f.name]" class="cy-field-error">{{ errors[f.name] }}</div>
      </div>
    </div>

    <div class="cy-form-actions">
      <button
        type="button"
        class="cy-btn"
        :disabled="submitted || disabled"
        @click="emit('respond', { promptId: action.prompt_id, values: { _cancelled: true } })"
      >
        {{ action.cancel_label || "取消" }}
      </button>
      <button
        type="button"
        class="cy-btn cy-btn-confirm"
        :disabled="submitted || disabled"
        @click="submit"
      >
        {{ action.submit_label || "提交" }}
      </button>
    </div>
  </div>
</template>

<style>
.cy-form-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cy-form-title {
  font-weight: 600;
  font-size: 14px;
}
.cy-form-desc {
  font-size: 12.5px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-form-fields {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cy-form-grid .cy-form-fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px 16px;
}
.cy-field {
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.cy-form-horizontal .cy-field {
  flex-direction: row;
  align-items: center;
  gap: 12px;
}
.cy-field-label {
  font-size: 12.5px;
  color: var(--cy-text, #1f2937);
  font-weight: 500;
}
.cy-required {
  color: var(--cy-color-danger, #ef4444);
  margin-left: 2px;
}
.cy-field-input {
  padding: 6px 10px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 13px;
  font-family: inherit;
  background: var(--cy-bg, #ffffff);
}
.cy-field-input:focus {
  outline: none;
  border-color: var(--cy-primary, #2563eb);
}
.cy-field-textarea {
  resize: vertical;
}
.cy-field-multi {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 16px;
  font-size: 13px;
}
.cy-checkbox-row,
.cy-radio-row {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
}
.cy-field-desc {
  font-size: 11.5px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-field-error {
  font-size: 12px;
  color: var(--cy-color-danger, #ef4444);
}
.cy-form-actions {
  display: flex;
  justify-content: flex-end;
  gap: 8px;
  margin-top: 4px;
}
</style>
