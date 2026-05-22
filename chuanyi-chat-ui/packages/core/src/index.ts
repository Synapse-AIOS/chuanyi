/**
 * @chuanyi/chat-ui-core
 *
 * 协议层：Action 类型 + SSE 客户端 + Feedback API。
 * 不依赖任何前端框架，可被 Vue / React 等任意上层使用。
 */

export * from "./types/action";
export * from "./types/chat";
export * from "./types/tool";
export { streamChat } from "./client/chat";
export { submitFeedback } from "./client/feedback";

export const VERSION = "0.1.0";
