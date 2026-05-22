<script setup lang="ts">
import { onMounted, ref } from "vue";
import { useRoute, useRouter } from "vue-router";
import {
  NButton,
  NCard,
  NDataTable,
  NDescriptions,
  NDescriptionsItem,
  NEmpty,
  NInput,
  NModal,
  NSpace,
  NSwitch,
  NTag,
  useMessage,
  type DataTableColumns,
} from "naive-ui";
import { h } from "vue";
import {
  AppsApi,
  type AppDetail,
  type ToolListItem,
  type ToolsetSummary,
} from "@/api/apps";
import OpenApiImportWizard from "@/components/OpenApiImportWizard.vue";
import PromptsManager from "@/components/PromptsManager.vue";

// v0.3：Prompts 管理（每个 tool 一行 → 弹抽屉编辑）
interface ToolPromptsRow {
  toolset_id: number;
  toolset_name: string;
  tool_id: number;
  operation_id: string;
  method: string;
  path: string;
  summary: string | null;
  test_prompts: any[];
}
const promptsTools = ref<ToolPromptsRow[]>([]);
const promptsLoading = ref(false);
const promptsManagerShow = ref(false);
const promptsManagerToolId = ref<number | null>(null);
const promptsManagerOpId = ref("");
const promptsManagerInitial = ref<any[]>([]);

async function loadPromptsTools() {
  promptsLoading.value = true;
  try {
    const r = await fetch(`/admin/apps/${encodeURIComponent(appName)}/test-prompts`);
    if (!r.ok) {
      promptsTools.value = [];
      return;
    }
    const data = await r.json();
    // 展平 toolsets[].tools[] → 一行一个 tool
    // 因 GET /admin/apps/.../test-prompts 现在只返"已有 prompts 的 tool"，
    // 我们额外取所有 tools 列表（含没 prompts 的）
    const r2 = await fetch(`/admin/apps/${encodeURIComponent(appName)}/all-tools`);
    if (r2.ok) {
      const all = await r2.json();
      promptsTools.value = all.tools || [];
    } else {
      // 兜底：仅显示有 prompts 的（旧端点）
      const flat: ToolPromptsRow[] = [];
      for (const ts of data.toolsets || []) {
        for (const t of ts.tools || []) {
          flat.push({
            toolset_id: ts.toolset_id,
            toolset_name: ts.toolset_name,
            tool_id: t.tool_id ?? 0,  // 旧端点没 tool_id，前端没法触发管理；要后端补
            operation_id: t.operation_id,
            method: t.method,
            path: t.path,
            summary: t.summary,
            test_prompts: t.test_prompts || [],
          });
        }
      }
      promptsTools.value = flat;
    }
  } finally {
    promptsLoading.value = false;
  }
}

function openPromptsManager(row: ToolPromptsRow) {
  if (!row.tool_id) {
    message.warning("此工具暂无 ID，请先刷新或重新导入 OpenAPI");
    return;
  }
  promptsManagerToolId.value = row.tool_id;
  promptsManagerOpId.value = row.operation_id;
  promptsManagerInitial.value = row.test_prompts || [];
  promptsManagerShow.value = true;
}

async function onPromptsSaved() {
  promptsManagerShow.value = false;
  await loadPromptsTools();
}

const promptsCols: DataTableColumns<ToolPromptsRow> = [
  { title: "工具集", key: "toolset_name", width: 120 },
  {
    title: "Operation",
    key: "operation_id",
    render: (row) => h("code", { style: "font-size: 11.5px;" }, `${row.method} ${row.path}`),
  },
  { title: "摘要", key: "summary", render: (row) => row.summary || "—" },
  {
    title: "Prompts",
    key: "prompts_count",
    width: 240,
    render: (row) => {
      const cnt: Record<string, number> = {};
      for (const p of row.test_prompts || []) {
        const s = (p.source || "human_authored");
        cnt[s] = (cnt[s] || 0) + 1;
      }
      const total = (row.test_prompts || []).length;
      const tagFor = (s: string, label: string, type: any) =>
        cnt[s] ? h(NTag, { size: "tiny", type, bordered: false }, () => `${label} ${cnt[s]}`) : null;
      return h(NSpace, { size: 4 }, () => [
        h("strong", {}, `${total}`),
        tagFor("human_authored", "人工", "default"),
        tagFor("from_logs", "日志", "success"),
        tagFor("ai_generated_then_edited", "AI审", "info"),
        tagFor("ai_generated", "AI待审", "warning"),
      ].filter(Boolean));
    },
  },
  {
    title: "操作",
    key: "actions",
    width: 100,
    render: (row) =>
      h(NButton, { size: "small", onClick: () => openPromptsManager(row) }, () => "管理"),
  },
];

const route = useRoute();
const router = useRouter();
const message = useMessage();

const appName = (route.params.name as string) || "";
const detail = ref<AppDetail | null>(null);
const loading = ref(false);
const showWizard = ref(false);

async function load() {
  loading.value = true;
  try {
    detail.value = await AppsApi.get(appName);
  } catch (err: any) {
    message.error(err.uiMessage || "加载失败");
  } finally {
    loading.value = false;
  }
}

// ───── Toolset / Tool 激活开关（v0.3）─────
const toolsModalShow = ref(false);
const toolsModalToolset = ref<ToolsetSummary | null>(null);
const toolsList = ref<ToolListItem[]>([]);
const toolsListLoading = ref(false);
const reasonInputs = ref<Record<number, string>>({}); // 记录每个 tool 的"待停用原因"输入

async function toggleToolsetActive(ts: ToolsetSummary, isActive: boolean) {
  try {
    await AppsApi.setToolsetActive(appName, ts.id, isActive);
    ts.is_active = isActive;
    message.success(isActive ? `已激活工具集 ${ts.name}` : `已停用工具集 ${ts.name}`);
  } catch (err: any) {
    message.error(err.uiMessage || "切换失败");
  }
}

async function openToolsModal(ts: ToolsetSummary) {
  toolsModalToolset.value = ts;
  toolsModalShow.value = true;
  toolsListLoading.value = true;
  reasonInputs.value = {};
  try {
    toolsList.value = await AppsApi.listToolsetTools(appName, ts.id);
    // 把已有的 inactive_reason 作为初值塞进输入框
    for (const t of toolsList.value) {
      if (t.inactive_reason) reasonInputs.value[t.id] = t.inactive_reason;
    }
  } catch (err: any) {
    message.error(err.uiMessage || "加载工具失败");
  } finally {
    toolsListLoading.value = false;
  }
}

async function toggleToolActive(t: ToolListItem, isActive: boolean) {
  if (!toolsModalToolset.value) return;
  // 停用时如果用户填了原因就一起带上
  const reason = isActive ? undefined : (reasonInputs.value[t.id] || "").trim() || undefined;
  try {
    const updated = await AppsApi.setToolActive(
      appName,
      toolsModalToolset.value.id,
      t.id,
      isActive,
      reason,
    );
    t.is_active = updated.is_active;
    t.inactive_reason = updated.inactive_reason;
    message.success(isActive ? `已激活 ${t.operation_id}` : `已停用 ${t.operation_id}`);
  } catch (err: any) {
    message.error(err.uiMessage || "切换失败");
  }
}

const tsColumns: DataTableColumns<ToolsetSummary> = [
  { title: "ID", key: "id", width: 60 },
  { title: "名称", key: "name" },
  { title: "来源", key: "source_type", width: 110 },
  { title: "Base URL", key: "base_url" },
  {
    title: "刷新",
    key: "refresh_status",
    width: 90,
    render: (row) => {
      const t = row.refresh_status;
      const type = t === "success" ? "success" : t === "error" ? "error" : "default";
      return h(NTag, { type, size: "small" }, () => t);
    },
  },
  { title: "工具数", key: "tools_count", width: 80 },
  {
    title: "激活",
    key: "is_active",
    width: 100,
    render: (row) => {
      return h(NSwitch, {
        value: row.is_active,
        size: "small",
        onUpdateValue: (v: boolean) => toggleToolsetActive(row, v),
      }, {
        checked: () => "激活",
        unchecked: () => "停用",
      });
    },
  },
  {
    title: "操作",
    key: "actions",
    width: 110,
    render: (row) =>
      h(
        NButton,
        { size: "small", onClick: () => openToolsModal(row) },
        () => "管理工具",
      ),
  },
];

function onWizardDone() {
  showWizard.value = false;
  message.success("导入完成");
  load();
}

onMounted(async () => {
  await load();
  await loadPromptsTools();
});
</script>

<template>
  <div>
    <NSpace justify="space-between" align="center" style="margin-bottom: 16px;">
      <NSpace align="center">
        <NButton text @click="router.push('/apps')">‹ 返回列表</NButton>
        <h2 style="margin: 0; font-size: 20px;">App: {{ appName }}</h2>
      </NSpace>
      <NButton type="primary" @click="showWizard = true">导入 OpenAPI</NButton>
    </NSpace>

    <NCard v-if="detail" :bordered="false" title="基础信息" style="margin-bottom: 16px;">
      <NDescriptions :column="2" size="small">
        <NDescriptionsItem label="名称">{{ detail.name }}</NDescriptionsItem>
        <NDescriptionsItem label="模型">{{ detail.model_name }}</NDescriptionsItem>
        <NDescriptionsItem label="描述" :span="2">
          {{ detail.description || "—" }}
        </NDescriptionsItem>
        <NDescriptionsItem label="Fallback 链" :span="2">
          {{ detail.fallback_chain.length ? detail.fallback_chain.join(" → ") : "—" }}
        </NDescriptionsItem>
      </NDescriptions>
    </NCard>

    <NCard :bordered="false" title="工具集" :loading="loading">
      <NEmpty v-if="!loading && !detail?.toolsets?.length" description="还没有工具集">
        <template #extra>
          <NButton size="small" type="primary" @click="showWizard = true">导入第一个 OpenAPI</NButton>
        </template>
      </NEmpty>
      <NDataTable
        v-else-if="detail"
        :columns="tsColumns"
        :data="detail.toolsets"
        :row-key="(row: ToolsetSummary) => row.id"
        size="small"
      />
    </NCard>

    <NCard
      :bordered="false"
      title="📋 测试提示语管理"
      style="margin-top: 16px;"
      :loading="promptsLoading"
    >
      <template #header-extra>
        <span style="font-size: 11.5px; color:#888;">
          每个工具至少 3 条 prompts；推荐【从日志归纳】（质量最高）
        </span>
      </template>
      <NEmpty v-if="!promptsLoading && !promptsTools.length" description="还没有工具" />
      <NDataTable
        v-else
        :columns="promptsCols"
        :data="promptsTools"
        :row-key="(row: ToolPromptsRow) => row.tool_id"
        size="small"
      />
    </NCard>

    <PromptsManager
      v-model:show="promptsManagerShow"
      :tool-id="promptsManagerToolId"
      :operation-id="promptsManagerOpId"
      :initial-prompts="promptsManagerInitial"
      @saved="onPromptsSaved"
    />

    <OpenApiImportWizard
      v-if="showWizard"
      :app-name="appName"
      @close="showWizard = false"
      @done="onWizardDone"
    />

    <!-- 单个 tool 激活/停用管理（v0.3）-->
    <NModal
      v-model:show="toolsModalShow"
      preset="card"
      :title="toolsModalToolset ? `🔧 工具管理 — ${toolsModalToolset.name}` : ''"
      style="width: 920px;"
    >
      <div v-if="toolsModalToolset && !toolsModalToolset.is_active" style="margin-bottom: 12px;">
        <NTag type="warning" :bordered="false">
          ⚠️ 该工具集已停用，下面所有工具不会被 LLM 调用（即使单工具激活也无效）
        </NTag>
      </div>
      <div style="font-size: 11.5px; color:#888; margin-bottom: 8px;">
        💡 关 = LLM 看不到该工具；停用前可在右侧填原因（便于团队协作时知道为什么停的）
        ·
        🚫 标记 = 开发者在 OpenAPI 里 <code>x-cy-ignored=true</code>，永久忽略（这里管不了）
      </div>
      <NDataTable
        :data="toolsList"
        :loading="toolsListLoading"
        :row-key="(row: ToolListItem) => row.id"
        size="small"
        max-height="520"
        :columns="[
          {
            title: '激活',
            key: 'is_active',
            width: 100,
            render: (row: ToolListItem) =>
              row.ignored
                ? h(NTag, { size: 'tiny', type: 'error', bordered: false }, () => '🚫 ignored')
                : h(NSwitch, {
                    value: row.is_active,
                    size: 'small',
                    onUpdateValue: (v: boolean) => toggleToolActive(row, v),
                  }, { checked: () => '激活', unchecked: () => '停用' }),
          },
          {
            title: 'Operation',
            key: 'operation_id',
            render: (row: ToolListItem) =>
              h('div', {}, [
                h('strong', { style: 'font-size: 12.5px;' }, row.operation_id),
                h('div', { style: 'font-size: 11.5px; color:#888;' }, `${row.method} ${row.path}`),
              ]),
          },
          {
            title: '摘要',
            key: 'summary',
            render: (row: ToolListItem) => row.summary || '—',
          },
          {
            title: 'Mode',
            key: 'semantic_mode',
            width: 80,
            render: (row: ToolListItem) =>
              h(NTag, { size: 'tiny', type: 'info', bordered: false }, () => row.semantic_mode),
          },
          {
            title: '停用原因（运营备注）',
            key: 'inactive_reason',
            width: 280,
            render: (row: ToolListItem) =>
              h(NInput, {
                value: reasonInputs[row.id] ?? row.inactive_reason ?? '',
                placeholder: row.is_active ? '激活中无原因' : '可填，留空也可',
                size: 'small',
                disabled: row.ignored,
                onUpdateValue: (v: string) => { reasonInputs[row.id] = v; },
                onBlur: () => {
                  // 失焦时如果该工具是 inactive 且 reason 变了，自动保存
                  if (!row.is_active && reasonInputs[row.id] !== row.inactive_reason) {
                    toggleToolActive(row, false);
                  }
                },
              }),
          },
        ]"
      />
      <template #action>
        <NSpace justify="end">
          <NButton @click="toolsModalShow = false">关闭</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>
