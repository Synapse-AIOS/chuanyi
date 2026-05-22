<script setup lang="ts">
import { ref } from "vue";

defineProps<{ disabled?: boolean; placeholder?: string }>();

const emit = defineEmits<{ (e: "send", text: string): void }>();

const input = ref("");

function handleSubmit(e: Event) {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  emit("send", text);
  input.value = "";
}

function handleKeydown(e: KeyboardEvent) {
  // Enter 发送，Shift+Enter 换行
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    handleSubmit(e);
  }
}
</script>

<template>
  <form class="cy-composer" @submit="handleSubmit">
    <textarea
      v-model="input"
      :disabled="disabled"
      :placeholder="placeholder || '请输入消息...'"
      rows="2"
      class="cy-input"
      @keydown="handleKeydown"
    />
    <button
      type="submit"
      :disabled="disabled || !input.trim()"
      class="cy-send-btn"
    >
      发送
    </button>
  </form>
</template>

<style>
.cy-composer {
  display: flex;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid var(--cy-border, #e5e7eb);
  background: var(--cy-bg, #ffffff);
}
.cy-input {
  flex: 1;
  resize: none;
  padding: 8px 12px;
  border: 1px solid var(--cy-border, #d1d5db);
  border-radius: var(--cy-radius-md, 8px);
  font-family: inherit;
  font-size: inherit;
  outline: none;
}
.cy-input:focus {
  border-color: var(--cy-primary, #2563eb);
}
.cy-input:disabled {
  background: var(--cy-bg-secondary, #f9fafb);
  cursor: not-allowed;
}
.cy-send-btn {
  padding: 0 16px;
  border: 0;
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-primary, #2563eb);
  color: #fff;
  font-weight: 500;
  cursor: pointer;
}
.cy-send-btn:disabled {
  opacity: 0.4;
  cursor: not-allowed;
}
.cy-send-btn:hover:not(:disabled) {
  background: var(--cy-primary-hover, #1d4ed8);
}
</style>
