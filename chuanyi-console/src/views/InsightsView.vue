<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import {
  NCard,
  NDataTable,
  NRadioButton,
  NRadioGroup,
  NSelect,
  NSpace,
  NSpin,
  NStatistic,
  NTag,
  useMessage,
  type DataTableColumns,
} from "naive-ui";
import { h } from "vue";
import { AppsApi, type AppDetail } from "@/api/apps";
import {
  InsightsApi,
  type Period,
  type SummaryResponse,
  type ToolStat,
  type StatusStat,
} from "@/api/insights";

const message = useMessage();

const apps = ref<AppDetail[]>([]);
const selectedApp = ref<string | null>(null);
const period = ref<Period>("24h");
const loading = ref(false);

const summary = ref<SummaryResponse | null>(null);
const byTool = ref<ToolStat[]>([]);
const byStatus = ref<StatusStat[]>([]);

async function loadAll() {
  loading.value = true;
  try {
    const params = { app: selectedApp.value || undefined, period: period.value };
    const [s, t, st] = await Promise.all([
      InsightsApi.summary(params),
      InsightsApi.byTool({ ...params, limit: 20 }),
      InsightsApi.byStatus(params),
    ]);
    summary.value = s;
    byTool.value = t;
    byStatus.value = st;
  } catch (err: any) {
    message.error(err.uiMessage || "加载 Insights 失败");
  } finally {
    loading.value = false;
  }
}

async function loadApps() {
  try {
    apps.value = await AppsApi.list();
  } catch (err: any) {
    console.warn("AppsApi.list failed", err);
  }
}

const appOptions = computed(() => [
  { label: "全部 App", value: null },
  ...apps.value.map((a) => ({ label: a.name, value: a.name })),
]);

const toolColumns: DataTableColumns<ToolStat> = [
  { title: "工具", key: "tool_name", width: 220 },
  {
    title: "Mode",
    key: "semantic_mode",
    width: 80,
    render: (r) => h(NTag, { size: "small" }, () => r.semantic_mode),
  },
  { title: "调用数", key: "calls", width: 90, sorter: "default" },
  {
    title: "错误数",
    key: "errors",
    width: 90,
    render: (r) =>
      h(
        NTag,
        { type: r.errors === 0 ? "success" : "error", size: "small" },
        () => String(r.errors),
      ),
  },
  {
    title: "错误率",
    key: "error_rate",
    width: 90,
    render: (r) => `${(r.error_rate * 100).toFixed(1)}%`,
  },
  {
    title: "平均耗时",
    key: "avg_duration_ms",
    width: 110,
    render: (r) => `${Math.round(r.avg_duration_ms)} ms`,
  },
];

const statusColumns: DataTableColumns<StatusStat> = [
  { title: "错误码", key: "error_code", width: 240 },
  { title: "次数", key: "count" },
];

watch([selectedApp, period], () => loadAll());

onMounted(async () => {
  await loadApps();
  await loadAll();
});

function fmtMs(ms: number): string {
  if (ms < 1000) return `${Math.round(ms)} ms`;
  return `${(ms / 1000).toFixed(2)} s`;
}
</script>

<template>
  <div>
    <NSpace justify="space-between" align="center" style="margin-bottom: 16px;">
      <h2 style="margin: 0; font-size: 20px;">📊 Insights</h2>
      <NSpace>
        <NSelect
          v-model:value="selectedApp"
          :options="appOptions"
          placeholder="选 App"
          style="width: 180px;"
        />
        <NRadioGroup v-model:value="period">
          <NRadioButton value="24h">24h</NRadioButton>
          <NRadioButton value="7d">7d</NRadioButton>
          <NRadioButton value="30d">30d</NRadioButton>
        </NRadioGroup>
      </NSpace>
    </NSpace>

    <NSpin :show="loading">
      <!-- 4 张核心 KPI 卡片 -->
      <div class="cy-kpi-grid">
        <NCard :bordered="false">
          <NStatistic
            label="总调用数"
            :value="summary?.total_calls ?? 0"
          />
        </NCard>
        <NCard :bordered="false">
          <NStatistic
            label="错误率"
            :value="summary ? (summary.error_rate * 100).toFixed(1) + '%' : '0.0%'"
          >
            <template #suffix>
              <span style="font-size: 12px; color: #999;">
                {{ summary?.error_calls ?? 0 }} 次
              </span>
            </template>
          </NStatistic>
        </NCard>
        <NCard :bordered="false">
          <NStatistic
            label="平均耗时"
            :value="summary ? fmtMs(summary.avg_duration_ms) : '0 ms'"
          />
        </NCard>
        <NCard :bordered="false">
          <NStatistic label="反馈数">
            <template #default>
              {{ summary?.total_feedback ?? 0 }}
            </template>
            <template #suffix>
              <span v-if="summary?.avg_rating" style="font-size: 12px; color: #999;">
                平均 ⭐ {{ summary.avg_rating.toFixed(2) }}
              </span>
              <span v-else-if="summary?.thumbs_up_rate !== null && summary?.thumbs_up_rate !== undefined" style="font-size: 12px; color: #999;">
                👍 {{ ((summary.thumbs_up_rate ?? 0) * 100).toFixed(0) }}%
              </span>
            </template>
          </NStatistic>
        </NCard>
      </div>

      <!-- 成本卡片 -->
      <NCard :bordered="false" title="Token 成本（按 LLM 调用记录）" style="margin-top: 16px;">
        <NSpace justify="space-around">
          <NStatistic label="Prompt Tokens" :value="(summary?.total_prompt_tokens ?? 0).toLocaleString()" />
          <NStatistic label="Completion Tokens" :value="(summary?.total_completion_tokens ?? 0).toLocaleString()" />
          <NStatistic label="预估成本">
            ¥{{ (summary?.estimated_cost_cny ?? 0).toFixed(2) }}
          </NStatistic>
        </NSpace>
      </NCard>

      <!-- 按工具维度 -->
      <NCard :bordered="false" title="按工具聚合（Top 20）" style="margin-top: 16px;">
        <NDataTable
          :columns="toolColumns"
          :data="byTool"
          :row-key="(r: ToolStat) => r.tool_name"
          size="small"
          :max-height="400"
        />
      </NCard>

      <!-- 按错误码 -->
      <NCard
        v-if="byStatus.length"
        :bordered="false"
        title="错误码分布"
        style="margin-top: 16px;"
      >
        <NDataTable
          :columns="statusColumns"
          :data="byStatus"
          :row-key="(r: StatusStat) => r.error_code"
          size="small"
          :max-height="240"
        />
      </NCard>
    </NSpin>
  </div>
</template>

<style>
.cy-kpi-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
  gap: 12px;
}
</style>
