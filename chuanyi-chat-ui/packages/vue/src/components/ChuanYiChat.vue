<script setup lang="ts">
/**
 * ChuanYiChat —— 主组件。
 *
 * 默认白标：不显示任何 ChuanYi 品牌（除非 brand.show=true）。
 * 4 种布局：sidebar / popup / fullscreen / inline。
 * 默认 sidebar。
 */
import { ref, computed, provide } from "vue";
import type { Action, ChatRequest, UserContext, ChatEvent } from "@chuanyi/chat-ui-core";
import { streamChat } from "@chuanyi/chat-ui-core";

import SidebarLayout from "./layouts/SidebarLayout.vue";
import MessageList from "./MessageList.vue";
import ChatComposer from "./ChatComposer.vue";

interface Props {
  apiBaseUrl: string;
  apiKey: string;
  app: string;
  userContext: UserContext;
  sessionId?: string;
  layout?: "sidebar" | "popup" | "fullscreen" | "inline";
  greeting?: string;
  placeholder?: string;
  brand?: { show: boolean; name?: string };
  /** 嵌入主区域 iframe URL（外部业务页面）。可由 EmbedAction 自动设置。 */
  initialEmbedUrl?: string;
}

const props = withDefaults(defineProps<Props>(), {
  layout: "sidebar",
  greeting: "你好！我可以帮你做什么？",
  placeholder: "请输入消息...",
  brand: () => ({ show: false }),
});

interface Message {
  role: "user" | "assistant";
  content?: string;
  actions?: Action[];
  trace_id?: string;
}

const messages = ref<Message[]>([]);
const isLoading = ref(false);
const currentSessionId = ref(props.sessionId || `sess_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`);
const embedUrl = ref<string | undefined>(props.initialEmbedUrl);

// 给子组件注入 chat 上下文
provide("chuanyi:embedUrl", embedUrl);

async function sendMessage(text: string) {
  if (!text.trim() || isLoading.value) return;

  messages.value.push({ role: "user", content: text });
  isLoading.value = true;

  const assistantMsg: Message = { role: "assistant", content: "", actions: [] };
  messages.value.push(assistantMsg);

  const req: ChatRequest = {
    app: props.app,
    session_id: currentSessionId.value,
    message: text,
    user_context: props.userContext,
    options: { stream: true, trace: false },
  };

  await streamChat({
    apiBaseUrl: props.apiBaseUrl,
    apiKey: props.apiKey,
    request: req,
    onEvent: (ev: ChatEvent) => handleEvent(ev, assistantMsg),
    onError: (err) => {
      assistantMsg.content = (assistantMsg.content || "") + `\n[错误: ${err.message}]`;
    },
  });

  isLoading.value = false;
}

function handleEvent(ev: ChatEvent, msg: Message) {
  if (ev.event === "text") {
    const data = ev.data as { content?: string };
    msg.content = (msg.content || "") + (data.content || "");
  } else if (ev.event === "action") {
    const action = ev.data as Action;
    msg.actions = [...(msg.actions || []), action];
    // EmbedAction 自动嵌入主区域
    if (action.type === "navigation" && action.subtype === "embed") {
      embedUrl.value = (action as any).url;
    }
  } else if (ev.event === "done") {
    const data = ev.data as { trace_id?: string };
    if (data.trace_id) msg.trace_id = data.trace_id;
  } else if (ev.event === "error") {
    const data = ev.data as { message?: string };
    msg.content = (msg.content || "") + `\n[错误: ${data.message || "unknown"}]`;
  }
}

function handleLinkClick(action: Action) {
  // 默认行为：a 标签 target=_blank。子组件已处理。
  console.debug("link clicked:", action);
}
</script>

<template>
  <SidebarLayout v-if="layout === 'sidebar'" :embed-url="embedUrl">
    <template #chat>
      <div class="cy-chat">
        <div v-if="brand.show" class="cy-brand">{{ brand.name || "ChuanYi" }}</div>
        <MessageList
          :messages="messages"
          :greeting="greeting"
          :is-loading="isLoading"
          @link-click="handleLinkClick"
        />
        <ChatComposer
          :disabled="isLoading"
          :placeholder="placeholder"
          @send="sendMessage"
        />
      </div>
    </template>
  </SidebarLayout>

  <div v-else class="cy-chat cy-chat--standalone">
    <MessageList
      :messages="messages"
      :greeting="greeting"
      :is-loading="isLoading"
      @link-click="handleLinkClick"
    />
    <ChatComposer
      :disabled="isLoading"
      :placeholder="placeholder"
      @send="sendMessage"
    />
  </div>
</template>

<style>
.cy-chat {
  display: flex;
  flex-direction: column;
  height: 100%;
  font-family: var(--cy-font-family, -apple-system, BlinkMacSystemFont, "Segoe UI", "PingFang SC", sans-serif);
  font-size: var(--cy-font-size-base, 14px);
  color: var(--cy-text, #1f2937);
  background: var(--cy-bg, #ffffff);
}
.cy-chat--standalone {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
}
.cy-brand {
  padding: 12px 16px;
  font-weight: 600;
  border-bottom: 1px solid var(--cy-border, #e5e7eb);
  background: var(--cy-bg-secondary, #f9fafb);
}
</style>
