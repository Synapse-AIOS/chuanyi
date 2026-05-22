/**
 * Chat API 请求 / 响应类型
 *
 * 详见 docs/v3/api/chat-api.md 与 docs/v4/02-Action协议.md §7
 */

export interface UserContext {
  user_id: string;
  tenant?: string;
  roles?: string[];
  [key: string]: unknown;
}

export interface ChatRequest {
  app: string;
  session_id: string;
  message: string;
  user_context: UserContext;
  options?: {
    stream?: boolean;
    trace?: boolean;
    max_tool_iterations?: number;
  };
}

export type SseEventName = "text" | "action" | "action_update" | "interrupt" | "trace" | "error" | "done";

export interface SseEvent<T = unknown> {
  event: SseEventName;
  data: T;
}
