<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from "vue";
import {
  NBadge,
  NButton,
  NCard,
  NDataTable,
  NDrawer,
  NDrawerContent,
  NInput,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  useMessage,
  type DataTableColumns,
} from "naive-ui";
import { h } from "vue";
import { LogsApi, type LogEntry, type LogDetail } from "@/api/logs";

const message = useMessage();

const loading = ref(false);
const logs = ref<LogEntry[]>([]);

const filters = ref({
  app: "",
  tool: "",
  status: null as "ok" | "error" | null,
});

const drawerOpen = ref(false);
const drawerLoading = ref(false);
const traceItems = ref<LogDetail[]>([]);
const drawerTitle = ref("");

const statusOptions = [
  { label: "全部", value: null },
  { label: "成功", value: "ok" },
  { label: "错误", value: "error" },
];

// ── 实时模式 ────────────────────────────────
const liveMode = ref(false);
const liveCount = ref(0);
let ws: WebSocket | null = null;

function startLive() {
  if (ws) return;
  // vite proxy /admin → ws：根据当前页面协议拼 ws://
  const proto = location.protocol === "https:" ? "wss:" : "ws:";
  const params = new URLSearchParams();
  if (filters.value.app) params.set("app", filters.value.app);
  if (filters.value.status) params.set("status_", filters.value.status);
  const url = `${proto}//${location.host}/admin/logs/stream?${params.toString()}`;
  ws = new WebSocket(url);
  ws.onopen = () => message.success("实时日志已连接");
  ws.onmessage = (e) => {
    try {
      const msg = JSON.parse(e.data);
      if (msg.type === "log") {
        // 把新事件 prepend 到列表头
        logs.value = [msg.data, ...logs.value].slice(0, 200);
        liveCount.value += 1;
      }
    } catch (_) { /* ignore */ }
  };
  ws.onerror = () => message.error("WebSocket 出错");
  ws.onclose = () => { ws = null; };
}

function stopLive() {
  if (ws) { try { ws.close(); } catch (_) {} ws = null; }
}

function toggleLive(v: boolean) {
  liveMode.value = v;
  if (v) startLive(); else stopLive();
}

onBeforeUnmount(() => stopLive());

async function load() {
  loading.value = true;
  try {
    logs.value = await LogsApi.list({
      app: filters.value.app || undefined,
      tool: filters.value.tool || undefined,
      status: filters.value.status || undefined,
      limit: 100,
    });
    liveCount.value = 0;
  } catch (err: any) {
    message.error(err.uiMessage || "加载失败");
  } finally {
    loading.value = false;
  }
}

async function showTrace(traceId: string) {
  drawerOpen.value = true;
  drawerLoading.value = true;
  drawerTitle.value = `Trace ${traceId.slice(0, 16)}…`;
  try {
    traceItems.value = await LogsApi.byTrace(traceId);
  } catch (err: any) {
    message.error(err.uiMessage || "加载 trace 失败");
  } finally {
    drawerLoading.value = false;
  }
}

const columns: DataTableColumns<LogEntry> = [
  { title: "ID", key: "id", width: 60 },
  {
    title: "时间",
    key: "created_at",
    width: 160,
    render: (r) => r.created_at?.replace("T", " ").slice(0, 19),
  },
  { title: "App", key: "app_name", width: 100 },
  { title: "工具", key: "tool_name", width: 200 },
  {
    title: "模式",
    key: "semantic_mode",
    width: 80,
    render: (r) => h(NTag, { size: "small" }, () => r.semantic_mode),
  },
  {
    title: "Action",
    key: "action_type",
    width: 140,
    render: (r) => r.action_type || "—",
  },
  {
    title: "状态",
    key: "status",
    width: 80,
    render: (r) =>
      h(
        NTag,
        { size: "small", type: r.status === "ok" ? "success" : "error" },
        () => r.status,
      ),
  },
  { title: "耗时", key: "duration_ms", width: 80, render: (r) => `${r.duration_ms}ms` },
  {
    title: "Trace",
    key: "trace_id",
    width: 110,
    render: (r) =>
      h(
        NButton,
        { size: "tiny", text: true, type: "primary", onClick: () => showTrace(r.trace_id) },
        () => r.trace_id.slice(0, 12),
      ),
  },
];

onMounted(load);
</script>

<template>
  <div>
    <NSpace justify="space-between" align="center" style="margin-bottom: 16px;">
      <h2 style="margin: 0; font-size: 20px;">调用日志</h2>
      <NSpace align="center" :size="12">
        <NBadge :value="liveCount" :max="99" :show="liveCount > 0" type="success">
          <span style="font-size: 12px; color: #555;">
            {{ liveMode ? "🟢 实时模式" : "⚪ 离线" }}
          </span>
        </NBadge>
        <NSwitch :value="liveMode" @update:value="toggleLive" />
      </NSpace>
    </NSpace>

    <NCard :bordered="false" style="margin-bottom: 16px;">
      <NSpace align="center">
        <NInput v-model:value="filters.app" placeholder="App 名" clearable style="width: 160px;" />
        <NInput v-model:value="filters.tool" placeholder="工具名" clearable style="width: 200px;" />
        <NSelect
          v-model:value="filters.status"
          :options="statusOptions"
          placeholder="状态"
          style="width: 120px;"
          clearable
        />
        <NButton type="primary" @click="load">查询</NButton>
      </NSpace>
    </NCard>

    <NCard :bordered="false">
      <NDataTable
        :columns="columns"
        :data="logs"
        :loading="loading"
        :row-key="(r: LogEntry) => r.id"
        size="small"
        :max-height="600"
      />
    </NCard>

    <NDrawer v-model:show="drawerOpen" :width="720">
      <NDrawerContent :title="drawerTitle" closable>
        <NSpace vertical :loading="drawerLoading" :size="12">
          <div v-if="!traceItems.length" style="color: #888;">无数据</div>
          <NCard
            v-for="item in traceItems"
            :key="item.id"
            size="small"
            :title="`#${item.id} ${item.tool_name}`"
          >
            <template #header-extra>
              <NTag :type="item.status === 'ok' ? 'success' : 'error'" size="small">
                {{ item.status }}
              </NTag>
            </template>
            <div style="font-size: 12px; color: #666;">
              {{ item.action_type }} · {{ item.duration_ms }}ms · {{ item.semantic_mode }}
              <span v-if="item.tool_call_seq"> · seq #{{ item.tool_call_seq }}</span>
              <span v-if="item.external_url"> · {{ item.external_url }}</span>
            </div>

            <!-- v0.3：用户原话 + LLM 推理 -->
            <div v-if="item.user_message" style="margin-top: 8px; font-size: 12px;">
              <strong style="color:#1e6fcf;">用户原话：</strong>
              <span style="background: #f0f9ff; padding: 2px 6px; border-radius: 3px;">
                {{ item.user_message }}
              </span>
            </div>
            <details v-if="item.assistant_reasoning" style="margin-top: 6px; font-size: 12px;">
              <summary style="cursor: pointer; color: #555;">
                💭 LLM 推理（thought / reasoning）
              </summary>
              <div style="background: #fff7e6; padding: 8px; border-radius: 4px; white-space: pre-wrap; margin-top: 4px;">
                {{ item.assistant_reasoning }}
              </div>
            </details>

            <div v-if="item.error_message" style="color: #d33; font-size: 12px; margin-top: 6px;">
              {{ item.error_code }}: {{ item.error_message }}
            </div>
            <details style="margin-top: 8px; font-size: 12px;">
              <summary style="cursor: pointer; color: #555;">参数 / payload</summary>
              <pre style="background: #f7f7f7; padding: 8px; border-radius: 4px; overflow-x: auto;">{{
                JSON.stringify({ args: item.arguments, payload: item.action_payload }, null, 2)
              }}</pre>
            </details>
          </NCard>
        </NSpace>
      </NDrawerContent>
    </NDrawer>
  </div>
</template>
