<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { RouterLink } from "vue-router";
import {
  NButton,
  NCard,
  NEmpty,
  NInput,
  NSelect,
  NSpace,
  NSwitch,
  NTag,
  useMessage,
} from "naive-ui";
import { AppsApi, type AppDetail } from "@/api/apps";
import { ModelsApi, type ModelEntry } from "@/api/models";
import InlineActionRenderer from "@/components/playground/InlineActionRenderer.vue";

const message = useMessage();

const apps = ref<AppDetail[]>([]);
const selectedApp = ref<string | null>(null);
// dev_key 不再让用户在功能页输入 —— 由 /admin/dev-key 自动取，纯设置归"模型配置"页管。
const apiKey = ref<string>("");
const apiKeyMissing = ref(false);
const showTrace = ref(true);

// v0.3 多激活：显示当前 App 用的 model（取决于所选 App）
const currentAppModel = ref<ModelEntry | null>(null);
const anyActiveModel = ref<boolean>(false);  // 至少有一个激活 model

// v0.4.3：所有激活的 model 列表，给 Playground 临时切 model 用
const activeModels = ref<ModelEntry[]>([]);
// model_override：null = 用 App 配置的 model；非空 = 临时覆盖（仅 Playground 生效，不改 App）
const modelOverride = ref<string | null>(null);

// 测试提示语（按 App 拉，分组展示）
interface TestPromptItem {
  text: string;
  source: "human_authored" | "ai_generated" | "ai_generated_then_edited" | "from_logs";
  created_at?: string | null;
  edited_by?: string | null;
}
interface ToolPromptGroup {
  operation_id: string;
  summary: string | null;
  method: string;
  path: string;
  test_prompts: TestPromptItem[];
}
interface ToolsetPromptGroup {
  toolset_id: number;
  toolset_name: string;
  base_url: string;
  tools: ToolPromptGroup[];
}
const testPrompts = ref<{ toolsets: ToolsetPromptGroup[]; total_prompts: number }>({
  toolsets: [],
  total_prompts: 0,
});
const testPromptsLoading = ref(false);
const expandedToolset = ref<Set<number>>(new Set());

interface ChatEvent {
  ts: number;
  event: string;
  data: any;
}

const userMsg = ref("");
const sending = ref(false);
const events = ref<ChatEvent[]>([]);
const tokens = ref<string>("");
const actions = ref<any[]>([]);
const error = ref<string | null>(null);
const sessionId = ref<string>(`pg_${Date.now()}`);

// 计时 + 取消
const elapsed = ref(0);
let elapsedTimer: number | null = null;
let abortController: AbortController | null = null;

// v0.4.3：App 选项不再带 model 名（避免跟下面的 model override 下拉重复），
// 当前 App 的 model 信息通过右边的 Tag 单独展示。
const appOptions = computed(() =>
  apps.value.map((a) => ({ label: `📦 ${a.name}`, value: a.name })),
);

async function loadApps() {
  try {
    apps.value = await AppsApi.list();
    if (apps.value.length && !selectedApp.value) {
      selectedApp.value = apps.value[0].name;
    }
  } catch (err: any) {
    message.error(err.uiMessage || "无法加载 App 列表");
  }
}

async function loadDevKey() {
  // 静默从后端读 dev_key（admin 同源，无需鉴权）
  // 找不到就提示用户去模型配置页生成（设置归设置）
  try {
    const r = await fetch("/admin/dev-key");
    if (r.ok) {
      const j = await r.json();
      apiKey.value = j.key || "";
      apiKeyMissing.value = !apiKey.value;
    } else if (r.status === 404) {
      apiKeyMissing.value = true;
    }
  } catch {
    apiKeyMissing.value = true;
  }
}

async function loadActiveModel() {
  // v0.3 多激活：取当前 App 引用的 model + 是否还有其它 active model
  // v0.4.3：同时把所有 active model 装进 activeModels，给下拉用
  try {
    const all = await ModelsApi.list({ status: "active" });
    anyActiveModel.value = all.length > 0;
    activeModels.value = all;
    if (selectedApp.value) {
      const app = apps.value.find((a) => a.name === selectedApp.value);
      currentAppModel.value = all.find((m) => m.name === app?.model_name) || null;
    } else {
      currentAppModel.value = null;
    }
    // 换 App 时清掉之前的 override
    modelOverride.value = null;
  } catch {
    anyActiveModel.value = false;
    activeModels.value = [];
    currentAppModel.value = null;
  }
}

// 模型下拉选项：null = "用 App 配置" + 所有激活 model
const modelOptions = computed(() => [
  {
    label: currentAppModel.value
      ? `📌 用 App 的 model（${currentAppModel.value.name}）`
      : "📌 用 App 的 model",
    value: null as string | null,
  },
  ...activeModels.value.map((m) => ({
    label: `${m.name}  (${m.provider} / ${m.model_id})`,
    value: m.name as string | null,
  })),
]);

async function loadTestPrompts() {
  if (!selectedApp.value) {
    testPrompts.value = { toolsets: [], total_prompts: 0 };
    return;
  }
  testPromptsLoading.value = true;
  try {
    const r = await fetch(
      `/admin/apps/${encodeURIComponent(selectedApp.value)}/test-prompts`,
    );
    if (r.ok) {
      testPrompts.value = await r.json();
      // 默认展开第一个 toolset，便于一进来就看到
      expandedToolset.value = new Set(
        testPrompts.value.toolsets.slice(0, 1).map((t) => t.toolset_id),
      );
    }
  } catch (err) {
    console.warn("loadTestPrompts failed", err);
  } finally {
    testPromptsLoading.value = false;
  }
}

function toggleToolset(id: number) {
  const s = new Set(expandedToolset.value);
  if (s.has(id)) s.delete(id);
  else s.add(id);
  expandedToolset.value = s;
}

function pickPrompt(prompt: string) {
  userMsg.value = prompt;
  // 滚动到输入框
  setTimeout(() => {
    const ta = document.querySelector(".cy-pg-input textarea") as HTMLTextAreaElement | null;
    ta?.focus();
  }, 50);
}

async function send() {
  if (!selectedApp.value) {
    message.warning("先选择 App");
    return;
  }
  if (!userMsg.value.trim()) {
    message.warning("先输入消息");
    return;
  }
  if (!apiKey.value.trim()) {
    apiKeyMissing.value = true;
    message.warning("dev_key 未配置——请去『模型配置』页一键生成");
    return;
  }

  events.value = [];
  tokens.value = "";
  actions.value = [];
  error.value = null;
  sending.value = true;

  // 经过的秒数（前端可视化）
  elapsed.value = 0;
  if (elapsedTimer !== null) clearInterval(elapsedTimer);
  elapsedTimer = window.setInterval(() => {
    elapsed.value += 1;
  }, 1000);

  // 可取消的请求（abort）
  abortController = new AbortController();

  try {
    const resp = await fetch("/v1/chat", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${apiKey.value.trim()}`,
      },
      body: JSON.stringify({
        app: selectedApp.value,
        session_id: sessionId.value,
        message: userMsg.value,
        user_context: { user_id: "playground" },
        options: { stream: true, trace: true },
        // v0.4.3：null/undefined 则后端用 App.model_name，否则用 override
        model_override: modelOverride.value || undefined,
      }),
      signal: abortController.signal,
    });

    if (!resp.ok) {
      const text = await resp.text();
      error.value = `HTTP ${resp.status}: ${text}`;
      return;
    }
    if (!resp.body) {
      error.value = "响应没 body";
      return;
    }

    const reader = resp.body.getReader();
    const decoder = new TextDecoder();
    let buf = "";
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buf += decoder.decode(value, { stream: true });
      // 拆 SSE
      const blocks = buf.split("\n\n");
      buf = blocks.pop() || "";
      for (const block of blocks) {
        const lines = block.split("\n");
        let evName = "message";
        let dataStr = "";
        for (const ln of lines) {
          if (ln.startsWith("event:")) evName = ln.slice(6).trim();
          else if (ln.startsWith("data:")) dataStr += ln.slice(5).trim();
        }
        let data: any = dataStr;
        try {
          data = JSON.parse(dataStr);
        } catch {
          /* 文本流 */
        }
        events.value.push({ ts: Date.now(), event: evName, data });
        if (evName === "token" && typeof data === "object" && data.text) {
          tokens.value += data.text;
        } else if (evName === "action") {
          actions.value.push(data);
        } else if (evName === "error") {
          error.value = `${data.code}: ${data.message}`;
        }
      }
    }
  } catch (err: any) {
    if (err?.name === "AbortError") {
      error.value = "已取消（用户中止）";
    } else {
      error.value = err.message || String(err);
    }
  } finally {
    sending.value = false;
    if (elapsedTimer !== null) {
      clearInterval(elapsedTimer);
      elapsedTimer = null;
    }
    abortController = null;
  }
}

function cancelSend() {
  if (abortController) {
    abortController.abort();
  }
}

function clear() {
  events.value = [];
  tokens.value = "";
  actions.value = [];
  error.value = null;
  userMsg.value = "";
  elapsed.value = 0;
}

const presets = [
  "今天的销售数据怎么样？",
  "查一下订单 ORD-1003",
  "帮我打开客户档案 42",
  "把订单 ORD-1005 删掉",
  "通知所有 VIP 客户：新品上线",
];

onMounted(async () => {
  await loadApps();
  loadDevKey();
  loadActiveModel();
  await loadTestPrompts();
});

// 切 App 时同步刷测试提示 + 重算 currentAppModel
import { watch } from "vue";
watch(selectedApp, () => {
  loadTestPrompts();
  loadActiveModel();
});
</script>

<template>
  <div class="cy-playground">
    <h2 style="margin: 0 0 16px; font-size: 20px;">Playground</h2>

    <NCard :bordered="false" style="margin-bottom: 16px;">
      <NSpace align="center" :wrap="true">
        <div style="display:inline-flex; align-items:center; gap:6px;">
          <span style="font-size: 11.5px; color:#888;">App:</span>
          <NSelect
            v-model:value="selectedApp"
            :options="appOptions"
            placeholder="选 App"
            style="width: 200px;"
          />
        </div>
        <div style="display:inline-flex; align-items:center; gap:6px;">
          <span style="font-size: 11.5px; color:#888;">model:</span>
          <NSelect
            v-model:value="modelOverride"
            :options="modelOptions"
            placeholder="用 App 配置的 model"
            style="width: 300px;"
            :disabled="!activeModels.length"
            clearable
          />
        </div>
        <span v-if="modelOverride" style="font-size: 12px;">
          <NTag type="warning" :bordered="false" size="small">
            ⚡ 临时用：{{ modelOverride }}
          </NTag>
          <span style="color:#888; margin-left: 4px;">（不影响 App 配置）</span>
        </span>
        <span v-else-if="currentAppModel" style="font-size: 12px;">
          当前 App 用：
          <NTag type="success" :bordered="false" size="small">
            ✓ {{ currentAppModel.name }}
          </NTag>
          <span style="color:#888; margin-left: 4px;">
            ({{ currentAppModel.provider }} / {{ currentAppModel.model_id }})
          </span>
        </span>
        <!-- v0.4.3：modelOverride 在场时不需要警告（覆盖会用 override 不用 App 的 model） -->
        <span v-else-if="anyActiveModel && selectedApp && !modelOverride" style="font-size: 12px; color:#cf1322;">
          ⚠ 此 App 关联的 model 未激活，请到
          <RouterLink :to="`/apps/${selectedApp}`">App 详情</RouterLink>
          切换、到【模型配置】激活，或在上面 model 下拉里临时选一个
        </span>
        <RouterLink
          v-else-if="!anyActiveModel"
          to="/setup"
          style="font-size: 12px; color:#cf1322; font-weight: 500;"
        >
          ⚠ 没有任何激活的模型 → 去模型配置激活
        </RouterLink>
        <NSpace align="center" :size="6">
          <NSwitch v-model:value="showTrace" />
          <span style="font-size: 12px;">显示 trace</span>
        </NSpace>
        <span v-if="apiKey" style="font-size: 11.5px; color:#888;">
          dev_key 已自动加载
        </span>
        <RouterLink
          v-if="apiKeyMissing"
          to="/setup"
          style="font-size: 12px; color:#cf1322;"
        >
          ⚠ dev_key 未配置 → 去模型配置生成
        </RouterLink>
      </NSpace>
    </NCard>

    <div class="cy-pg-body">
      <!-- 左：输入 -->
      <NCard title="发送消息" :bordered="false" class="cy-pg-input">
        <NSpace vertical>
          <NInput
            v-model:value="userMsg"
            type="textarea"
            :rows="4"
            placeholder="问 ChuanYi 一些事情……"
          />
          <!-- 测试提示语：按 App 的 toolset → tool 分组（来自 OpenAPI x-cy-test-prompts）-->
          <div v-if="testPrompts.toolsets.length > 0" class="cy-test-prompts">
            <div style="font-size: 11.5px; color:#666; margin-bottom: 6px;">
              📋 该 App 的测试提示（{{ testPrompts.total_prompts }} 条 / {{ testPrompts.toolsets.length }} 个工具集）
            </div>
            <div v-for="ts in testPrompts.toolsets" :key="ts.toolset_id" class="cy-tp-toolset">
              <div class="cy-tp-toolset-head" @click="toggleToolset(ts.toolset_id)">
                <span>
                  {{ expandedToolset.has(ts.toolset_id) ? "▼" : "▶" }}
                  <strong>{{ ts.toolset_name }}</strong>
                  <span style="font-size: 11px; color:#888;">
                    ({{ ts.tools.length }} 工具，{{ ts.tools.reduce((a, b) => a + b.test_prompts.length, 0) }} 条)
                  </span>
                </span>
              </div>
              <div v-if="expandedToolset.has(ts.toolset_id)" class="cy-tp-tools">
                <div v-for="t in ts.tools" :key="t.operation_id" class="cy-tp-tool">
                  <div class="cy-tp-tool-name">
                    <code>{{ t.method }} {{ t.path }}</code>
                    <span style="color:#666; margin-left: 6px;">{{ t.summary }}</span>
                  </div>
                  <div class="cy-tp-prompts">
                    <NTag
                      v-for="(p, i) in t.test_prompts"
                      :key="t.operation_id + '-' + i"
                      checkable
                      size="small"
                      :type="
                        p.source === 'human_authored' ? 'default'
                        : p.source === 'from_logs' ? 'success'
                        : p.source === 'ai_generated_then_edited' ? 'info'
                        : 'warning'
                      "
                      :title="
                        'source: ' + p.source +
                        (p.source === 'ai_generated' ? ' （AI 生成未审核，谨慎使用）' : '')
                      "
                      @update:checked="pickPrompt(p.text)"
                    >
                      {{ p.text }}
                    </NTag>
                  </div>
                </div>
              </div>
            </div>
          </div>
          <!-- 兜底：若 App 没写 test_prompts，给一些静态的演示提示 -->
          <div v-else style="font-size: 11.5px; color:#888;">
            <span v-if="testPromptsLoading">加载测试提示中...</span>
            <span v-else>
              ℹ 此 App 的工具未配置 test_prompts。请在业务系统的 OpenAPI 文档里给关键端点加
              <code style="font-size: 11px;">x-cy-test-prompts: ["...", "..."]</code>
              扩展，可以同时帮 LLM 理解业务（详见集成文档）。
              <NTag
                v-for="p in presets"
                :key="p"
                checkable
                size="small"
                style="margin-right: 4px;"
                @update:checked="userMsg = p"
              >
                {{ p }}
              </NTag>
            </span>
          </div>
          <NSpace>
            <NButton
              type="primary"
              :loading="sending"
              :disabled="!userMsg || sending || (!currentAppModel && !modelOverride)"
              @click="send"
            >
              {{
                sending
                  ? `进行中 (${elapsed}s)`
                  : (currentAppModel || modelOverride
                      ? (modelOverride ? `发送（用 ${modelOverride}）` : "发送")
                      : "App 模型未激活")
              }}
            </NButton>
            <NButton v-if="sending" type="error" ghost @click="cancelSend">
              取消
            </NButton>
            <NButton @click="clear" :disabled="sending">清空</NButton>
          </NSpace>
          <div v-if="sending && elapsed > 30" style="font-size: 11.5px; color: #888;">
            等了 {{ elapsed }} 秒还没回复 ——
            <template v-if="elapsed > 60">
              本地模型 + 工具调用很慢；
              <NButton
                size="tiny"
                type="primary"
                ghost
                @click="cancelSend(); modelOverride = 'deepseek-v3'"
                style="margin-left: 4px;"
              >
                ⚡ 取消 + 切 DeepSeek 重试
              </NButton>
            </template>
            <template v-else>
              本地模型 cold start 加载权重需要时间；或点取消后切其它 model 重试
            </template>
          </div>
        </NSpace>
      </NCard>

      <!-- 中：渲染输出 -->
      <NCard title="LLM 输出 + Action" :bordered="false" class="cy-pg-output">
        <div v-if="error" class="cy-pg-error">{{ error }}</div>
        <div v-if="tokens" class="cy-pg-tokens">{{ tokens }}</div>
        <div v-if="actions.length" class="cy-pg-actions">
          <InlineActionRenderer
            v-for="(a, i) in actions"
            :key="i"
            :action="a"
            style="margin-bottom: 12px; display:block;"
          />
        </div>
        <NEmpty
          v-if="!sending && !error && !tokens && !actions.length"
          description="等待你发送消息……"
        />
      </NCard>

      <!-- 右：trace -->
      <NCard
        v-if="showTrace"
        title="Trace 事件流"
        :bordered="false"
        class="cy-pg-trace"
      >
        <div v-for="(e, i) in events" :key="i" class="cy-pg-event">
          <span :class="['cy-evt-tag', `cy-evt-${e.event}`]">{{ e.event }}</span>
          <pre>{{ typeof e.data === 'string' ? e.data : JSON.stringify(e.data, null, 2) }}</pre>
        </div>
        <NEmpty v-if="!events.length" description="无事件" />
      </NCard>
    </div>
  </div>
</template>

<style>
.cy-playground {
  height: 100%;
}
.cy-pg-body {
  display: grid;
  grid-template-columns: minmax(280px, 1fr) minmax(360px, 1.5fr) minmax(320px, 1.2fr);
  gap: 12px;
}
.cy-pg-trace .n-card__content,
.cy-pg-output .n-card__content {
  max-height: calc(100vh - 280px);
  overflow-y: auto;
}
.cy-pg-tokens {
  white-space: pre-wrap;
  background: #f7f7f9;
  padding: 12px;
  border-radius: 6px;
  font-size: 13px;
  margin-bottom: 12px;
}
.cy-pg-error {
  background: #fff1f0;
  color: #cf1322;
  padding: 10px;
  border-radius: 4px;
  font-size: 12.5px;
  border-left: 3px solid #cf1322;
  margin-bottom: 8px;
}
.cy-pg-event {
  border-left: 2px solid #e0e0e6;
  padding: 4px 0 4px 8px;
  margin-bottom: 6px;
  font-size: 11.5px;
}
.cy-pg-event pre {
  margin: 4px 0 0;
  padding: 4px 6px;
  background: #f7f7f9;
  border-radius: 3px;
  overflow-x: auto;
  white-space: pre-wrap;
  font-family: ui-monospace, monospace;
  font-size: 11px;
}
.cy-evt-tag {
  display: inline-block;
  font-weight: 600;
  font-size: 10px;
  padding: 1px 6px;
  border-radius: 3px;
  background: #e0e0e6;
  color: #666;
  text-transform: uppercase;
}
.cy-test-prompts {
  background: #f9fafb;
  border-radius: 6px;
  padding: 8px 10px;
  max-height: 280px;
  overflow-y: auto;
}
.cy-tp-toolset { margin-bottom: 6px; }
.cy-tp-toolset-head {
  cursor: pointer;
  padding: 4px 6px;
  border-radius: 4px;
  user-select: none;
  font-size: 12.5px;
}
.cy-tp-toolset-head:hover { background: #eef0f3; }
.cy-tp-tools { padding: 4px 0 4px 16px; }
.cy-tp-tool { margin-bottom: 6px; }
.cy-tp-tool-name { font-size: 11px; color: #444; margin-bottom: 3px; }
.cy-tp-tool-name code { font-size: 10.5px; background: #fff; padding: 1px 4px; border-radius: 2px; }
.cy-tp-prompts { display: flex; flex-wrap: wrap; gap: 4px; }
.cy-evt-token { background: #e6f7ff; color: #1890ff; }
.cy-evt-action { background: #f6ffed; color: #389e0d; }
.cy-evt-error { background: #fff1f0; color: #cf1322; }
.cy-evt-trace { background: #fff7e6; color: #d48806; }
.cy-evt-done { background: #f0f0ff; color: #722ed1; }
</style>
