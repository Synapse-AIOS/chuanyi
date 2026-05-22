<script setup lang="ts">
import type { Action } from "@chuanyi/chat-ui-core";
import LinkCard from "./actions/LinkCard.vue";
import EmbedCard from "./actions/EmbedCard.vue";
import ChartCard from "./actions/ChartCard.vue";
import TableCard from "./actions/TableCard.vue";
import MetricCard from "./actions/MetricCard.vue";
import TextCard from "./actions/TextCard.vue";
import CodeCard from "./actions/CodeCard.vue";
import JsonCard from "./actions/JsonCard.vue";
import ConfirmCard from "./actions/ConfirmCard.vue";
import ChoiceCard from "./actions/ChoiceCard.vue";
import InputCard from "./actions/InputCard.vue";
import FormCard from "./actions/FormCard.vue";
import FileUploadCard from "./actions/FileUploadCard.vue";
import PlanCard from "./actions/PlanCard.vue";
import ProgressCard from "./actions/ProgressCard.vue";
import ReceiptCard from "./actions/ReceiptCard.vue";

defineProps<{ action: Action; disabled?: boolean }>();
defineEmits<{
  (e: "link-click", action: Action): void;
  (
    e: "prompt-response",
    payload: {
      promptId: string;
      kind: "confirm" | "choice" | "input" | "form" | "upload";
      value: unknown;
    },
  ): void;
}>();
</script>

<template>
  <!-- Navigation -->
  <LinkCard
    v-if="action.type === 'navigation' && action.subtype === 'link'"
    :action="action as any"
    @click="$emit('link-click', action)"
  />
  <EmbedCard
    v-else-if="action.type === 'navigation' && action.subtype === 'embed'"
    :action="action as any"
  />

  <!-- Render -->
  <ChartCard
    v-else-if="action.type === 'render' && action.subtype === 'chart'"
    :action="action as any"
  />
  <TableCard
    v-else-if="action.type === 'render' && action.subtype === 'table'"
    :action="action as any"
  />
  <MetricCard
    v-else-if="action.type === 'render' && action.subtype === 'card'"
    :action="action as any"
  />
  <TextCard
    v-else-if="action.type === 'render' && action.subtype === 'text'"
    :action="action as any"
  />
  <CodeCard
    v-else-if="action.type === 'render' && action.subtype === 'code'"
    :action="action as any"
  />
  <JsonCard
    v-else-if="action.type === 'render' && action.subtype === 'json'"
    :action="action as any"
  />

  <!-- Interactive -->
  <ConfirmCard
    v-else-if="action.type === 'interactive' && action.subtype === 'confirm'"
    :action="action as any"
    :disabled="disabled"
    @respond="(p) => $emit('prompt-response', { promptId: p.promptId, kind: 'confirm', value: p.choice })"
  />
  <ChoiceCard
    v-else-if="action.type === 'interactive' && action.subtype === 'choice'"
    :action="action as any"
    :disabled="disabled"
    @respond="(p) => $emit('prompt-response', { promptId: p.promptId, kind: 'choice', value: p.values })"
  />
  <InputCard
    v-else-if="action.type === 'interactive' && action.subtype === 'input'"
    :action="action as any"
    :disabled="disabled"
    @respond="(p) => $emit('prompt-response', { promptId: p.promptId, kind: 'input', value: p.value })"
  />
  <FormCard
    v-else-if="action.type === 'interactive' && action.subtype === 'form'"
    :action="action as any"
    :disabled="disabled"
    @respond="(p) => $emit('prompt-response', { promptId: p.promptId, kind: 'form', value: p.values })"
  />
  <FileUploadCard
    v-else-if="action.type === 'interactive' && action.subtype === 'file_upload'"
    :action="action as any"
    :disabled="disabled"
    @respond="(p) => $emit('prompt-response', { promptId: p.promptId, kind: 'upload', value: p.uploaded })"
  />

  <!-- Workflow -->
  <PlanCard
    v-else-if="action.type === 'workflow' && action.subtype === 'plan'"
    :action="action as any"
  />
  <ProgressCard
    v-else-if="action.type === 'workflow' && action.subtype === 'progress'"
    :action="action as any"
  />
  <ReceiptCard
    v-else-if="action.type === 'workflow' && action.subtype === 'receipt'"
    :action="action as any"
  />

  <pre v-else class="cy-unknown-action">{{ JSON.stringify(action, null, 2) }}</pre>
</template>

<style>
.cy-unknown-action {
  font-size: 11px;
  background: var(--cy-bg-secondary, #f3f4f6);
  padding: 8px;
  border-radius: var(--cy-radius-sm, 4px);
  overflow-x: auto;
  margin: 0;
}
</style>
