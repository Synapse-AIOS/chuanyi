/**
 * @chuanyi/chat-ui-vue —— Vue 3 组件入口
 *
 * 用法：
 *   import { ChuanYiChat } from '@chuanyi/chat-ui-vue'
 *   import '@chuanyi/chat-ui-vue/style.css'
 *
 *   <ChuanYiChat
 *     api-base-url="https://chuanyi.example.com"
 *     api-key="sk-app-xxx"
 *     app="demo-app"
 *     :user-context="{ user_id: 'u1' }"
 *     layout="sidebar"
 *   />
 */

export { default as ChuanYiChat } from "./components/ChuanYiChat.vue";
export { default as ChatComposer } from "./components/ChatComposer.vue";
export { default as MessageList } from "./components/MessageList.vue";
export { default as ActionRenderer } from "./components/ActionRenderer.vue";
export { default as LinkCard } from "./components/actions/LinkCard.vue";
export { default as EmbedCard } from "./components/actions/EmbedCard.vue";
export { default as ChartCard } from "./components/actions/ChartCard.vue";
export { default as TableCard } from "./components/actions/TableCard.vue";
export { default as MetricCard } from "./components/actions/MetricCard.vue";
export { default as TextCard } from "./components/actions/TextCard.vue";
export { default as CodeCard } from "./components/actions/CodeCard.vue";
export { default as JsonCard } from "./components/actions/JsonCard.vue";
export { default as ConfirmCard } from "./components/actions/ConfirmCard.vue";
export { default as ChoiceCard } from "./components/actions/ChoiceCard.vue";
export { default as InputCard } from "./components/actions/InputCard.vue";
export { default as FormCard } from "./components/actions/FormCard.vue";
export { default as FileUploadCard } from "./components/actions/FileUploadCard.vue";
export { default as PlanCard } from "./components/actions/PlanCard.vue";
export { default as ProgressCard } from "./components/actions/ProgressCard.vue";
export { default as ReceiptCard } from "./components/actions/ReceiptCard.vue";
export { default as FeedbackBar } from "./components/FeedbackBar.vue";
export { default as SidebarLayout } from "./components/layouts/SidebarLayout.vue";

export const VERSION = "0.1.0";
