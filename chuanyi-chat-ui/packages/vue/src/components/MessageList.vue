<script setup lang="ts">
import { ref, watch, nextTick } from "vue";
import type { Action } from "@chuanyi/chat-ui-core";
import ActionRenderer from "./ActionRenderer.vue";

interface Message {
  role: "user" | "assistant";
  content?: string;
  actions?: Action[];
  trace_id?: string;
}

const props = defineProps<{
  messages: Message[];
  greeting?: string;
  isLoading?: boolean;
}>();

defineEmits<{ (e: "link-click", action: Action): void }>();

const scrollEl = ref<HTMLDivElement | null>(null);

watch(
  () => props.messages.length,
  async () => {
    await nextTick();
    if (scrollEl.value) {
      scrollEl.value.scrollTop = scrollEl.value.scrollHeight;
    }
  },
);
</script>

<template>
  <div ref="scrollEl" class="cy-message-list">
    <div v-if="messages.length === 0 && greeting" class="cy-bubble cy-bubble--assistant cy-greeting">
      {{ greeting }}
    </div>

    <div
      v-for="(msg, idx) in messages"
      :key="idx"
      :class="[
        'cy-bubble',
        msg.role === 'user' ? 'cy-bubble--user' : 'cy-bubble--assistant',
      ]"
    >
      <div v-if="msg.content" class="cy-content">{{ msg.content }}</div>
      <div v-if="msg.actions?.length" class="cy-actions">
        <ActionRenderer
          v-for="action in msg.actions"
          :key="action.id"
          :action="action"
          @link-click="$emit('link-click', $event)"
        />
      </div>
    </div>

    <div v-if="isLoading" class="cy-loading">
      <span class="cy-dot"></span>
      <span class="cy-dot"></span>
      <span class="cy-dot"></span>
    </div>
  </div>
</template>

<style>
.cy-message-list {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.cy-bubble {
  max-width: 85%;
  padding: 10px 14px;
  border-radius: var(--cy-radius-md, 8px);
  word-wrap: break-word;
  white-space: pre-wrap;
  line-height: 1.5;
}
.cy-bubble--user {
  align-self: flex-end;
  background: var(--cy-primary, #2563eb);
  color: #fff;
}
.cy-bubble--assistant {
  align-self: flex-start;
  background: var(--cy-bg-secondary, #f3f4f6);
}
.cy-greeting {
  opacity: 0.85;
  font-style: italic;
}
.cy-actions {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 8px;
}
.cy-content { white-space: pre-wrap; }

.cy-loading {
  display: flex;
  gap: 6px;
  padding: 12px 14px;
  align-self: flex-start;
}
.cy-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--cy-text-muted, #9ca3af);
  animation: cy-blink 1.2s infinite ease-in-out both;
}
.cy-dot:nth-child(2) { animation-delay: 0.2s; }
.cy-dot:nth-child(3) { animation-delay: 0.4s; }
@keyframes cy-blink {
  0%, 80%, 100% { opacity: 0.3; }
  40% { opacity: 1; }
}
</style>
