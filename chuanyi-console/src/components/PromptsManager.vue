<script setup lang="ts">
import { ref, watch } from "vue";
import {
  NAlert,
  NButton,
  NCard,
  NDrawer,
  NDrawerContent,
  NIcon,
  NInput,
  NSpace,
  NTag,
  useMessage,
} from "naive-ui";
import { PromptsApi, type PromptItem } from "@/api/prompts";

/**
 * 一个 tool 的 test_prompts 管理面板。
 *
 * 功能：
 * - 显示当前 prompts（按 source 着色）
 * - 编辑 / 删除 / 添加（textarea）
 * - 【AI 建议】生成草稿，强制审核（删≥1 + 改≥1 才能保存）
 * - 【从日志归纳】用真实 tool_calls.user_message 让 LLM 总结
 * - 假名提示：检测到"客户ABC"等假名给红字警告
 */
const props = defineProps<{
  show: boolean;
  toolId: number | null;
  operationId: string;
  initialPrompts: PromptItem[];
}>();

const emit = defineEmits<{
  (e: "update:show", v: boolean): void;
  (e: "saved", saved: PromptItem[]): void;
}>();

const message = useMessage();

const localPrompts = ref<PromptItem[]>([]);
const newText = ref("");
const generating = ref(false);
const savingNow = ref(false);
const draftCount = ref(0);  // 本次 AI 生成的草稿条数（用来判强制审核）
const draftEditedCount = ref(0);  // 改过的草稿数

// FAKE_NAME_PATTERN：假名/假数据检测
const FAKE_PATTERNS = [
  /客户\s*[A-Za-z]/, /用户\s*[A-Za-z]/,
  /商品\s*[A-Z]/, /\bxxx\b/i, /\bABC\b/, /\bfoo\b/i, /\btest\b/i,
];

function detectFakeNames(text: string): boolean {
  return FAKE_PATTERNS.some((re) => re.test(text));
}

// 监听 show 变化，重置本地数据
watch(() => props.show, (v) => {
  if (v) {
    localPrompts.value = JSON.parse(JSON.stringify(props.initialPrompts));
    newText.value = "";
    draftCount.value = 0;
    draftEditedCount.value = 0;
  }
});

function close() { emit("update:show", false); }

function addPrompt() {
  const text = newText.value.trim();
  if (!text) return;
  if (text.length > 200) {
    message.warning("单条不能超过 200 字");
    return;
  }
  if (localPrompts.value.some((p) => p.text === text)) {
    message.warning("已存在相同 prompt");
    return;
  }
  localPrompts.value.push({ text, source: "human_authored" });
  newText.value = "";
}

function removePrompt(idx: number) {
  const p = localPrompts.value[idx];
  if (p.source === "ai_generated") {
    // 删除 AI 草稿不算"改过"，但减计数（依然算审核行为）
  }
  localPrompts.value.splice(idx, 1);
}

function editPrompt(idx: number, newVal: string) {
  const p = localPrompts.value[idx];
  if (p.text === newVal.trim()) return;
  if (p.source === "ai_generated") {
    p.source = "ai_generated_then_edited";
    draftEditedCount.value += 1;
  }
  p.text = newVal.trim();
}

async function suggestByAI() {
  if (props.toolId == null) return;
  generating.value = true;
  try {
    const res = await PromptsApi.suggest(props.toolId, 10);
    // 把草稿追加到 localPrompts，标 ai_generated
    res.drafts.forEach((d) => {
      if (!localPrompts.value.some((p) => p.text === d.text)) {
        localPrompts.value.push({ text: d.text, source: "ai_generated" });
        draftCount.value += 1;
      }
    });
    message.info(`已生成 ${res.drafts.length} 条草稿，请审核：删除不准的 + 改不通顺的，然后保存`);
  } catch (err: any) {
    message.error(err.uiMessage || "AI 建议失败：" + err.message);
  } finally {
    generating.value = false;
  }
}

async function suggestFromLogs() {
  if (props.toolId == null) return;
  generating.value = true;
  try {
    const res = await PromptsApi.fromLogs(props.toolId, 30, 10);
    res.drafts.forEach((d) => {
      if (!localPrompts.value.some((p) => p.text === d.text)) {
        localPrompts.value.push({ text: d.text, source: "from_logs" });
      }
    });
    message.success(res.note);
  } catch (err: any) {
    const detail = err.response?.data?.detail;
    if (detail?.code === "not_enough_samples") {
      message.warning(detail.message);
    } else {
      message.error(err.uiMessage || "从日志归纳失败");
    }
  } finally {
    generating.value = false;
  }
}

async function save() {
  if (props.toolId == null) return;

  // 强制审核校验：如果有 AI 草稿，至少删 1 条或改 1 条
  const aiDrafts = localPrompts.value.filter((p) => p.source === "ai_generated").length;
  if (aiDrafts > 0) {
    const totalEdited = draftEditedCount.value + (draftCount.value - aiDrafts);
    if (totalEdited < 1) {
      message.warning(
        `还有 ${aiDrafts} 条 AI 草稿未审核。至少删 1 条不准的，或改 1 条不通顺的，再保存。`
      );
      return;
    }
  }

  // 假名检测
  const fakes = localPrompts.value.filter((p) => detectFakeNames(p.text));
  if (fakes.length > 0) {
    if (!confirm(
      `检测到 ${fakes.length} 条 prompt 含可能的假名/占位词（如"客户ABC"/"xxx"/"test"），LLM 学这些会污染。\n` +
      `示例：${fakes[0].text}\n\n确定还要保存吗？`
    )) return;
  }

  savingNow.value = true;
  try {
    const res = await PromptsApi.save(props.toolId, localPrompts.value);
    message.success(`已保存 ${res.saved_count} 条`);
    emit("saved", localPrompts.value);
    close();
  } catch (err: any) {
    message.error(err.uiMessage || "保存失败");
  } finally {
    savingNow.value = false;
  }
}

function badgeType(source: string): "default" | "success" | "info" | "warning" {
  if (source === "from_logs") return "success";
  if (source === "ai_generated_then_edited") return "info";
  if (source === "ai_generated") return "warning";
  return "default";
}

function badgeLabel(source: string): string {
  return {
    human_authored: "人工",
    ai_generated: "AI 草稿（待审）",
    ai_generated_then_edited: "AI 已审",
    from_logs: "日志归纳",
  }[source] || source;
}
</script>

<template>
  <NDrawer :show="show" :width="640" @update:show="emit('update:show', $event)">
    <NDrawerContent :title="`📋 ${operationId} 的测试提示语`" closable>
      <NSpace vertical :size="12">
        <NAlert v-if="localPrompts.some(p => p.source === 'ai_generated')" type="warning" :show-icon="false">
          有 <strong>{{ localPrompts.filter(p => p.source === 'ai_generated').length }}</strong> 条 AI 草稿未审核。
          至少改 1 条或删 1 条才能保存。
        </NAlert>

        <NCard size="small" title="操作">
          <NSpace>
            <NButton size="small" :loading="generating" @click="suggestByAI">
              🤖 AI 建议（基于 schema）
            </NButton>
            <NButton size="small" type="primary" :loading="generating" @click="suggestFromLogs">
              📊 从日志归纳（推荐）
            </NButton>
          </NSpace>
        </NCard>

        <NCard size="small" :title="`当前 ${localPrompts.length} 条`">
          <NSpace vertical :size="6">
            <div
              v-for="(p, i) in localPrompts"
              :key="i"
              style="display: flex; gap: 8px; align-items: flex-start;"
            >
              <NTag :type="badgeType(p.source)" size="small" style="margin-top: 6px; min-width: 90px;">
                {{ badgeLabel(p.source) }}
              </NTag>
              <NInput
                :value="p.text"
                size="small"
                style="flex: 1;"
                :status="detectFakeNames(p.text) ? 'warning' : undefined"
                @update:value="editPrompt(i, $event)"
              />
              <NButton size="tiny" type="error" ghost @click="removePrompt(i)">删</NButton>
            </div>
          </NSpace>
        </NCard>

        <NCard size="small" title="新增（人工）">
          <NSpace>
            <NInput
              v-model:value="newText"
              size="small"
              placeholder="输入一条 prompt（< 30 字最佳，模拟真实用户语气）"
              style="width: 400px;"
              @keyup.enter="addPrompt"
            />
            <NButton size="small" @click="addPrompt">添加</NButton>
          </NSpace>
        </NCard>
      </NSpace>

      <template #footer>
        <NSpace justify="end">
          <NButton @click="close">取消</NButton>
          <NButton type="primary" :loading="savingNow" @click="save">保存</NButton>
        </NSpace>
      </template>
    </NDrawerContent>
  </NDrawer>
</template>
