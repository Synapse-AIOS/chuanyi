/**
 * @chuanyi/chat-ui-react
 *
 * DEPRECATED（v0.3）：此包已废弃，不再维护。
 *
 * 决策依据：
 * - LittleMart Demo 没用 SDK，是 80 行手撸 JS
 * - Vue 包仍在维护（@chuanyi/chat-ui-vue）
 * - 维护两套 SDK 投入大、用户少
 *
 * 接 React 应用的方案：
 * - 短期：参考 demos/littlemart/littlemart/templates/_layout.html 的 80 行实现
 * - 长期：基于 @chuanyi/chat-ui-core 的协议层自行实现 React 包装（150 行）
 *
 * 如果你确实需要 React SDK，请在 GitHub 提 issue。
 */

export const VERSION = "0.1.0-deprecated";
export const DEPRECATED = true;
