/**
 * SSE Chat 客户端（基于 fetch + ReadableStream）
 *
 * 浏览器原生 EventSource 不支持自定义 header，所以用 fetch。
 *
 * 详见 docs/v3/api/chat-api.md §9.3
 */
import type { Action } from "../types/action";
import type { ChatRequest, SseEventName } from "../types/chat";

export interface ChatEvent {
  event: SseEventName;
  data: unknown;
}

export interface StreamChatOptions {
  apiBaseUrl: string;
  apiKey: string;
  request: ChatRequest;
  onEvent: (event: ChatEvent) => void;
  onError?: (error: Error) => void;
  signal?: AbortSignal;
}

export async function streamChat(options: StreamChatOptions): Promise<void> {
  const { apiBaseUrl, apiKey, request, onEvent, onError, signal } = options;

  try {
    const resp = await fetch(`${apiBaseUrl}/v1/chat`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "text/event-stream",
        Authorization: `Bearer ${apiKey}`,
      },
      body: JSON.stringify(request),
      signal,
    });

    if (!resp.ok) {
      const body = await resp.text();
      throw new Error(`HTTP ${resp.status}: ${body}`);
    }
    if (!resp.body) {
      throw new Error("No response body");
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";

    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      let idx;
      while ((idx = buffer.indexOf("\n\n")) >= 0) {
        const block = buffer.slice(0, idx);
        buffer = buffer.slice(idx + 2);
        const ev = parseBlock(block);
        if (ev) onEvent(ev);
      }
    }
  } catch (err) {
    if (onError) onError(err as Error);
    else throw err;
  }
}

function parseBlock(block: string): ChatEvent | null {
  let event: SseEventName = "text";
  let dataLine = "";
  for (const line of block.split("\n")) {
    if (line.startsWith(":")) continue; // 注释（keepalive）
    if (line.startsWith("event:")) event = line.slice(6).trim() as SseEventName;
    else if (line.startsWith("data:")) dataLine = line.slice(5).trim();
  }
  if (!dataLine) return null;
  try {
    return { event, data: JSON.parse(dataLine) };
  } catch {
    return { event, data: dataLine };
  }
}

// 便利类型守卫（前端按 type/subtype 分发渲染器用）
export function isAction(data: unknown): data is Action {
  return (
    typeof data === "object" &&
    data !== null &&
    "type" in data &&
    "subtype" in data
  );
}
