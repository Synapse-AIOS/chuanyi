<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import {
  NAlert,
  NButton,
  NCard,
  NEmpty,
  NCheckbox,
  NInput,
  NSpace,
  NSpin,
  NStep,
  NSteps,
  NTag,
  useMessage,
} from "naive-ui";
import {
  SetupApi,
  type CategoryEntry,
  type ModelCatalogEntry,
  type ProbeResponse,
  type TestConnectionResponse,
} from "@/api/setup";
import {
  ModelsApi,
  type ModelEntry,
  type SyncOllamaItem,
  type SyncOllamaResponse,
} from "@/api/models";
import { NModal } from "naive-ui";

const router = useRouter();
const message = useMessage();

// ========== state ==========
const step = ref<1 | 2 | 3 | 4>(1);

const probe = ref<ProbeResponse | null>(null);
const catalog = ref<CategoryEntry[]>([]);
const loading = ref(false);

const chosenCategory = ref<CategoryEntry | null>(null);
const chosenModel = ref<ModelCatalogEntry | null>(null);

// 自定义模式的字段
const custom = ref({
  name: "",
  provider: "openai_compat",
  model_id: "",
  base_url: "",
  api_key_env: "CUSTOM_API_KEY",
  description: "",
});

// 第 3 步 API Key 输入
const apiKeyValue = ref("");
const apiKeyVisible = ref(false);

// 第 4 步连接测试
const testing = ref(false);
const testResult = ref<TestConnectionResponse | null>(null);
const applying = ref(false);
const applyDone = ref(false);

// ========== load ==========

async function loadAll() {
  loading.value = true;
  try {
    const [c, p] = await Promise.all([SetupApi.catalog(), SetupApi.probe()]);
    catalog.value = c.categories;
    probe.value = p;
  } catch (err: any) {
    message.error(err.uiMessage || "加载失败：先确保后端在跑");
  } finally {
    loading.value = false;
  }
}

onMounted(loadAll);

// ========== Step 1 helpers ==========

function categoryRecommended(cat: CategoryEntry): string {
  if (!probe.value) return "";
  if (cat.id === "local") {
    if (probe.value.has_ollama) return "已检测到 Ollama";
    if (probe.value.is_apple_silicon) return "Mac 推荐";
    if (probe.value.gpu_kind === "nvidia") return "GPU 充足";
  }
  if (cat.id === "cn_cloud" && probe.value.can_reach_cn) {
    return probe.value.configured_api_keys.length > 0
      ? `${probe.value.configured_api_keys.length} 个 key 已配置`
      : "网络可达";
  }
  if (cat.id === "global_cloud") {
    return probe.value.can_reach_global ? "网络可达" : "⚠ 网络不可达";
  }
  return "";
}

function pickCategory(cat: CategoryEntry) {
  chosenCategory.value = cat;
  if (cat.id === "custom") {
    chosenModel.value = null;
  }
  step.value = 2;
}

// 回退到指定 step（不允许往未填完的未来跳）
function goToStep(target: 1 | 2 | 3 | 4) {
  if (target >= step.value) return; // 不允许跳到当前/未来
  // 回退时清掉后续 step 已选的状态，避免污染
  if (target === 1) {
    chosenCategory.value = null;
    chosenModel.value = null;
    apiKeyValue.value = "";
    testResult.value = null;
  } else if (target === 2) {
    chosenModel.value = null;
    apiKeyValue.value = "";
    testResult.value = null;
  } else if (target === 3) {
    testResult.value = null;
  }
  step.value = target;
}

// ========== Step 2 helpers ==========

function isOllamaModelInstalled(m: ModelCatalogEntry): boolean {
  if (!m.is_local) return true; // 非本地不检查
  const base = m.model_id.split(":")[0];
  return !!probe.value?.ollama_models.some((x) => x.startsWith(base));
}

// 判断错误是否是"本地模型没拉"
function isModelNotPulledError(r: TestConnectionResponse | null | undefined): boolean {
  if (!r || r.ok) return false;
  if (r.error_code === "model_not_pulled") return true;
  const msg = (r.error_message || "").toLowerCase();
  return (
    msg.includes("not found") ||
    msg.includes("not_found") ||
    msg.includes("model does not exist") ||
    msg.includes("没有找到") ||
    msg.includes("404")
  );
}

// 复制 ollama pull 命令
async function copyPullCmd() {
  if (!chosenModel.value) return;
  const cmd = `ollama pull ${chosenModel.value.model_id}`;
  try {
    await navigator.clipboard.writeText(cmd);
    message.success(`已复制：${cmd}`);
  } catch {
    message.warning("复制失败，请手动复制：" + cmd);
  }
}

// 错误猜测（API key 错 / 网络问题 / endpoint 错）
const errorHint = computed<string | null>(() => {
  const r = testResult.value;
  if (!r || r.ok) return null;
  const msg = (r.error_message || "").toLowerCase();
  if (msg.includes("401") || msg.includes("unauthorized") || msg.includes("invalid api key")) {
    return "API Key 错或过期。点'← 改 Key'重填一次试试。";
  }
  if (msg.includes("connection") || msg.includes("timeout") || msg.includes("refused")) {
    const m = chosenModel.value;
    if (m?.is_local) return "Ollama 服务可能没启动。在 Mac 终端跑 `ollama serve`，或检查 11434 端口。";
    return "网络连不通目标 API。检查 base_url + 代理设置。";
  }
  if (msg.includes("403") || msg.includes("forbidden")) {
    return "API 拒绝访问（Key 没权限 / 账号余额不足 / 限频）。";
  }
  if (msg.includes("rate") || msg.includes("429")) {
    return "API 限频了。等一会再试，或换个模型。";
  }
  return null;
});

function pickModel(m: ModelCatalogEntry) {
  chosenModel.value = m;

  // v0.4.3：本地模型 + 没下载 → 警告并停在 step 4（让用户看到 pull 命令）
  if (m.is_local && !isOllamaModelInstalled(m)) {
    step.value = 4;
    testResult.value = {
      ok: false,
      duration_ms: 0,
      error_code: "model_not_pulled",
      error_message: `Ollama 里还没下载 ${m.model_id}，请先在终端拉取。`,
    };
    testing.value = false;
    return;
  }

  // 如果已经有 key，跳过 step 3
  if (m.api_key_env && probe.value?.configured_api_keys.includes(m.api_key_env)) {
    apiKeyValue.value = ""; // 用现有的（不展示）
    step.value = 4;
    runTest();
  } else if (!m.api_key_env) {
    // 本地不要 key
    step.value = 4;
    runTest();
  } else {
    step.value = 3;
  }
}

function applyCustom() {
  if (!custom.value.name || !custom.value.model_id || !custom.value.base_url) {
    message.warning("name / model_id / base_url 都必填");
    return;
  }
  chosenModel.value = {
    name: custom.value.name,
    provider: custom.value.provider,
    model_id: custom.value.model_id,
    base_url: custom.value.base_url,
    api_key_env: custom.value.api_key_env,
    description: custom.value.description || "自定义 endpoint",
    cost_hint: "—",
    region: "cn",
    register_url: "",
  };
  step.value = custom.value.api_key_env ? 3 : 4;
  if (step.value === 4) runTest();
}

const modelsToShow = computed(() => chosenCategory.value?.models || []);

// ========== Step 3 ==========

function step3Continue() {
  if (chosenModel.value?.api_key_env && !apiKeyValue.value.trim()) {
    if (probe.value?.configured_api_keys.includes(chosenModel.value.api_key_env)) {
      // 复用已有的（不重新填）
      step.value = 4;
      runTest();
      return;
    }
    message.warning(`${chosenModel.value.api_key_env} 是必填的`);
    return;
  }
  step.value = 4;
  runTest();
}

// ========== Step 4 ==========

async function runTest() {
  if (!chosenModel.value) return;
  testing.value = true;
  testResult.value = null;
  try {
    const m = chosenModel.value;
    const r = await SetupApi.testConnection({
      provider: m.provider,
      model_id: m.model_id,
      base_url: m.base_url || "",
      api_key: apiKeyValue.value || "",
      timeout_seconds: 15,
    });
    testResult.value = r;
  } catch (err: any) {
    testResult.value = {
      ok: false,
      duration_ms: 0,
      error_code: "request_failed",
      error_message: err.uiMessage || err.message || "请求失败",
    };
  } finally {
    testing.value = false;
  }
}

async function applyAndFinish() {
  if (!chosenModel.value) return;
  applying.value = true;
  try {
    const m = chosenModel.value;
    const r = await SetupApi.apply({
      model_name: m.name,
      provider: m.provider,
      model_id: m.model_id,
      base_url: m.base_url,
      api_key_env: m.api_key_env || undefined,
      api_key_value: apiKeyValue.value || undefined,
      description: m.description,
      switch_app: "demo-app",
    });
    if (r.ok) {
      applyDone.value = true;
      message.success(`已配置：${m.name}${r.switched_app ? `（已切换到 ${r.switched_app}）` : ""}`);
      // v0.4.4：刷新「已配置模型」列表，让用户立刻看到新增的行（之前要手动刷新页面）
      await loadInstalledModels();
    } else {
      message.error("保存失败");
    }
  } catch (err: any) {
    message.error(err.uiMessage || "保存失败");
  } finally {
    applying.value = false;
  }
}

function goPlayground() {
  router.push({ name: "playground" });
}

// ────────── Dev Key 管理（替代 Playground 里那个混合的输入框）──────────
const devKey = ref<{ key: string; masked: string; has_db_record: boolean } | null>(null);
const devKeyVisible = ref(false);
const devKeyLoading = ref(false);

async function loadDevKey() {
  devKeyLoading.value = true;
  try {
    const r = await fetch("/admin/dev-key");
    if (r.ok) {
      devKey.value = await r.json();
    } else {
      devKey.value = null;
    }
  } catch {
    devKey.value = null;
  } finally {
    devKeyLoading.value = false;
  }
}

async function rotateDevKey() {
  if (!confirm("重新生成会让旧 dev_key 立刻失效。继续？")) return;
  devKeyLoading.value = true;
  try {
    const r = await fetch("/admin/dev-key/rotate", { method: "POST" });
    if (r.ok) {
      devKey.value = await r.json();
      devKeyVisible.value = true;
      message.success("已生成新 dev_key");
    } else {
      message.error("重新生成失败");
    }
  } finally {
    devKeyLoading.value = false;
  }
}

async function copyDevKey() {
  if (!devKey.value?.key) return;
  try {
    await navigator.clipboard.writeText(devKey.value.key);
    message.success("已复制");
  } catch {
    message.warning("复制失败，请手动选中");
  }
}

// ───────────────── 已配置模型列表（state machine view） ─────────────────
const installedModels = ref<ModelEntry[]>([]);
const installedLoading = ref(false);
const testingModel = ref<string | null>(null);

async function loadInstalledModels() {
  installedLoading.value = true;
  try {
    installedModels.value = await ModelsApi.list({ status: "all" });
  } catch (err: any) {
    message.error(err.uiMessage || "加载已配置模型失败");
  } finally {
    installedLoading.value = false;
  }
}

async function testInstalledModel(name: string) {
  testingModel.value = name;
  try {
    const res = await ModelsApi.test(name, 60);
    if (res.ok) {
      message.success(`✓ 测试通过（${res.duration_ms}ms）`);
    } else {
      message.error(`✗ ${res.error_code}: ${res.error_message}`);
    }
    await loadInstalledModels();
  } catch (err: any) {
    message.error(err.uiMessage || "测试失败");
  } finally {
    testingModel.value = null;
  }
}

async function activateInstalled(name: string) {
  // v0.3 多激活：直接激活，不影响其它模型；App 可自选要用哪个
  try {
    await ModelsApi.activate(name);
    message.success(`已激活 [${name}]`);
    await loadInstalledModels();
  } catch (err: any) {
    message.error(err.uiMessage || "激活失败");
  }
}

async function onToggleActive(m: ModelEntry, checked: boolean) {
  // v0.3 多激活：checkbox 切 active/deactive，互不影响
  if (m.last_test_status !== "ok") {
    message.warning("先点【测试】并通过后才能激活");
    return;
  }
  if (checked && !m.is_active) {
    await activateInstalled(m.name);
  } else if (!checked && m.is_active) {
    await deactivateInstalled(m.name);
  }
}

async function deactivateInstalled(name: string) {
  // 检查有没有 App 还在用这个 model
  const m = installedModels.value.find((x) => x.name === name);
  const apps = m?.used_by_apps || [];
  if (apps.length > 0) {
    if (!confirm(
      `[${name}] 被以下 App 引用，停用后这些 App 的 chat 会失败：\n  - ${apps.join("\n  - ")}\n\n确定停用？`
    )) return;
  }
  try {
    await ModelsApi.deactivate(name);
    message.warning(`已停用 [${name}]`);
    await loadInstalledModels();
  } catch (err: any) {
    message.error(err.uiMessage || "停用失败");
  }
}

async function deleteInstalled(name: string, usedByApps: string[]) {
  if (usedByApps.length > 0) {
    alert(`模型 [${name}] 还被 ${usedByApps.length} 个 App 引用：${usedByApps.join(", ")}。\n请先去 App 管理把它们切到别的 model。`);
    return;
  }
  if (!confirm(`确认删除模型 [${name}]？此操作不可逆。`)) return;
  try {
    await ModelsApi.delete(name);
    message.success("已删除");
    await loadInstalledModels();
  } catch (err: any) {
    message.error(err.uiMessage || "删除失败");
  }
}

function statusBadge(m: ModelEntry): { type: "success" | "info" | "warning"; label: string } {
  if (m.status_label === "active") return { type: "success", label: "✓ 已激活" };
  if (m.status_label === "configured") return { type: "info", label: "⚪ 已配置 / 未激活" };
  return { type: "warning", label: m.last_test_status === "failed" ? "✗ 测试失败" : "○ 未配置" };
}

function fmtTime(s: string | null): string {
  if (!s) return "—";
  return new Date(s).toLocaleString("zh-CN", { hour12: false });
}

// ───────────────── Ollama 同步 ─────────────────
const syncModalShow = ref(false);
const syncLoading = ref(false);
const syncApplying = ref(false);
const syncData = ref<SyncOllamaResponse | null>(null);
const syncRegister = ref<Set<string>>(new Set()); // 选中要注册的 tag
const syncDelete = ref<Set<string>>(new Set()); // 选中要删的 name

async function openSyncModal() {
  syncModalShow.value = true;
  syncRegister.value = new Set();
  syncDelete.value = new Set();
  syncLoading.value = true;
  try {
    syncData.value = await ModelsApi.syncOllamaPreview();
    // 默认勾上"new"项（用户最常用）
    syncRegister.value = new Set(
      (syncData.value.items || [])
        .filter((it) => it.kind === "new" && it.tag)
        .map((it) => it.tag as string),
    );
  } catch (err: any) {
    message.error(err.uiMessage || "拉取 Ollama 状态失败");
    syncModalShow.value = false;
  } finally {
    syncLoading.value = false;
  }
}

function syncItemKindLabel(k: SyncOllamaItem["kind"]): { label: string; type: any } {
  switch (k) {
    case "synced":
      return { label: "✓ 已同步", type: "success" };
    case "new":
      return { label: "✨ 新发现", type: "info" };
    case "orphan":
      return { label: "👻 孤立（本机已删）", type: "warning" };
    case "duplicate":
      return { label: "🔁 重复", type: "error" };
  }
}

function toggleSyncRegister(tag: string, checked: boolean) {
  const s = new Set(syncRegister.value);
  if (checked) s.add(tag);
  else s.delete(tag);
  syncRegister.value = s;
}

function toggleSyncDelete(name: string, checked: boolean) {
  const s = new Set(syncDelete.value);
  if (checked) s.add(name);
  else s.delete(name);
  syncDelete.value = s;
}

async function applySyncOllama() {
  if (syncRegister.value.size === 0 && syncDelete.value.size === 0) {
    message.warning("没勾选任何变更");
    return;
  }
  syncApplying.value = true;
  try {
    const res = await ModelsApi.syncOllamaApply({
      register_tags: Array.from(syncRegister.value),
      delete_names: Array.from(syncDelete.value),
    });
    const parts: string[] = [];
    if (res.registered.length) parts.push(`注册 ${res.registered.length}`);
    if (res.deleted.length) parts.push(`删除 ${res.deleted.length}`);
    if (res.skipped.length) parts.push(`跳过 ${res.skipped.length}`);
    message.success(parts.join(" / ") || "无变更");
    if (res.skipped.length) {
      console.warn("[sync skipped]", res.skipped);
    }
    syncModalShow.value = false;
    await loadInstalledModels();
  } catch (err: any) {
    message.error(err.uiMessage || "应用同步失败");
  } finally {
    syncApplying.value = false;
  }
}

onMounted(() => {
  loadDevKey();
  loadInstalledModels();
});
</script>

<template>
  <div class="cy-setup">
    <h2 style="margin: 0 0 16px; font-size: 22px;">🧙 模型配置向导</h2>

    <!-- ─────── Dev Key 管理（API 凭据 - 设置归这里）─────── -->
    <NCard
      title="🔑 ChuanYi Dev Key"
      size="small"
      :bordered="false"
      style="margin-bottom: 18px; background: #fafbfc;"
    >
      <template #header-extra>
        <NSpace size="small">
          <NButton
            v-if="devKey"
            size="tiny"
            @click="devKeyVisible = !devKeyVisible"
          >
            {{ devKeyVisible ? "隐藏" : "显示明文" }}
          </NButton>
          <NButton size="tiny" @click="copyDevKey" :disabled="!devKey">复制</NButton>
          <NButton size="tiny" type="warning" ghost @click="rotateDevKey" :loading="devKeyLoading">
            重新生成
          </NButton>
        </NSpace>
      </template>
      <div v-if="devKey" style="font-size: 12.5px;">
        <div>
          <strong style="color:#666;">当前 Key：</strong>
          <code style="font-family: ui-monospace, monospace;">
            {{ devKeyVisible ? devKey.key : devKey.masked }}
          </code>
        </div>
        <div style="margin-top:6px; color:#888; font-size: 11.5px;">
          这是业务系统调 <code>/v1/chat</code> 用的 Bearer Token。Playground / SDK 自动使用，不需要手填。
          <NTag v-if="!devKey.has_db_record" size="tiny" type="warning" style="margin-left:8px;">
            DB 记录与文件不匹配，请重新生成
          </NTag>
        </div>
      </div>
      <div v-else-if="!devKeyLoading" style="font-size: 12.5px; color:#cf1322;">
        ⚠ dev_key 未找到，点【重新生成】创建一个。
      </div>
    </NCard>

    <!-- ─────── 已配置模型列表（状态机视图）─────── -->
    <NCard
      title="🤖 已配置的模型"
      size="small"
      :bordered="false"
      style="margin-bottom: 18px;"
    >
      <template #header-extra>
        <NSpace size="small">
          <span style="font-size: 11px; color:#888;">
            <strong>多激活</strong>：可同时激活多个模型，App 自由选用 ·
            <NTag :bordered="false" size="tiny" type="success">已激活</NTag>
            可被 App 选用 ·
            <NTag :bordered="false" size="tiny" type="info">已配置</NTag>
            测试通过待激活 ·
            <NTag :bordered="false" size="tiny" type="warning">未配置</NTag>
            未测试 / 失败
          </span>
          <NButton size="tiny" type="primary" ghost @click="openSyncModal">
            🔄 同步本机 Ollama
          </NButton>
          <NButton size="tiny" @click="loadInstalledModels" :loading="installedLoading">
            刷新
          </NButton>
        </NSpace>
      </template>

      <NEmpty
        v-if="!installedLoading && !installedModels.length"
        description="还没有已配置的模型 —— 跑一次下方向导 4 步配置"
        size="small"
      />
      <div v-else>
        <div style="font-size: 11.5px; color:#888; margin-bottom: 6px;">
          💡 勾选 checkbox 切换<strong>激活 / 停用</strong>；测试未通过的不能勾选；
          已激活行有<span style="background:#e8f5e9; padding:0 4px;">绿色背景</span>；
          多个模型可同时激活，App 自由选用。
        </div>
        <table class="cy-installed-table">
          <thead>
            <tr>
              <th style="width: 36px;"></th>
              <th>名称</th>
              <th>Provider</th>
              <th>Model ID</th>
              <th>状态</th>
              <th>最近测试</th>
              <th>被使用</th>
              <th style="text-align:right;">操作</th>
            </tr>
          </thead>
          <tbody>
            <tr
              v-for="m in installedModels"
              :key="m.name"
              :class="{ 'cy-row-active': m.is_active }"
            >
              <td style="text-align:center;">
                <NCheckbox
                  :checked="m.is_active"
                  :disabled="m.last_test_status !== 'ok' || testingModel === m.name"
                  @update:checked="onToggleActive(m, $event)"
                  :title="
                    m.last_test_status !== 'ok'
                      ? '先点【测试】并通过后才能激活'
                      : (m.is_active ? '已激活，点击停用' : '点击激活')
                  "
                />
              </td>
              <td>
                <strong>{{ m.name }}</strong>
                <NTag
                  v-if="m.is_active"
                  type="success"
                  size="tiny"
                  :bordered="false"
                  style="margin-left:6px;"
                >
                  当前在用
                </NTag>
              </td>
              <td>{{ m.provider }}</td>
              <td><code style="font-size: 11.5px;">{{ m.model_id }}</code></td>
              <td>
                <NTag :type="statusBadge(m).type" size="small">
                  {{ statusBadge(m).label }}
                </NTag>
                <div
                  v-if="m.last_test_error"
                  style="font-size: 11px; color:#cf1322; margin-top:2px;"
                  :title="m.last_test_error"
                >
                  {{ m.last_test_error.slice(0, 60) }}{{ m.last_test_error.length > 60 ? "…" : "" }}
                </div>
              </td>
              <td style="font-size: 11.5px; color:#666;">{{ fmtTime(m.last_tested_at) }}</td>
              <td>
                <NTag
                  v-for="app in m.used_by_apps"
                  :key="app"
                  size="tiny"
                  style="margin-right:4px;"
                >
                  {{ app }}
                </NTag>
                <span v-if="!m.used_by_apps.length" style="color:#bbb; font-size: 11.5px;">—</span>
              </td>
              <td style="text-align:right; white-space: nowrap;">
                <NButton
                  size="tiny"
                  :loading="testingModel === m.name"
                  @click="testInstalledModel(m.name)"
                >
                  测试
                </NButton>
                <!-- v0.4.3：未激活但测试通过 → 显式"激活"按钮 -->
                <NButton
                  v-if="!m.is_active && m.last_test_status === 'ok'"
                  size="tiny"
                  type="primary"
                  style="margin-left:4px;"
                  @click="activateInstalled(m.name)"
                >
                  ✓ 激活
                </NButton>
                <!-- 未测试 / 测试失败 → 灰色禁用的激活按钮 + 提示 -->
                <NButton
                  v-else-if="!m.is_active"
                  size="tiny"
                  disabled
                  style="margin-left:4px;"
                  :title="m.last_test_status === 'failed' ? '测试未通过，先点【测试】并通过' : '先点【测试】并通过后才能激活'"
                >
                  ✓ 激活
                </NButton>
                <NButton
                  v-if="m.is_active"
                  size="tiny"
                  type="warning"
                  ghost
                  style="margin-left:4px;"
                  @click="deactivateInstalled(m.name)"
                >
                  停用
                </NButton>
                <NButton
                  size="tiny"
                  type="error"
                  ghost
                  style="margin-left:4px;"
                  :disabled="m.is_active"
                  :title="m.is_active ? '当前在用，不能直接删，先选别的模型激活' : '删除'"
                  @click="deleteInstalled(m.name, m.used_by_apps)"
                >
                  删除
                </NButton>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </NCard>

    <NSpin :show="loading">
      <!-- 顶部步骤条：点已完成的步骤可回退（点未完成的无效） -->
      <NSteps :current="step" size="medium" style="margin-bottom: 24px;" class="cy-clickable-steps">
        <NStep title="选类型"     @click="goToStep(1)" style="cursor: pointer;" />
        <NStep title="选模型"     @click="goToStep(2)" :style="{ cursor: step > 2 ? 'pointer' : 'default' }" />
        <NStep title="填 Key"     @click="goToStep(3)" :style="{ cursor: step > 3 ? 'pointer' : 'default' }" />
        <NStep title="测试 + 保存" />
      </NSteps>

      <!-- ============ Step 1: 选大类 ============ -->
      <div v-if="step === 1" class="cy-step1-grid">
        <NCard
          v-for="cat in catalog"
          :key="cat.id"
          :class="['cy-cat-card', { 'cy-disabled': cat.id === 'global_cloud' && !probe?.can_reach_global }]"
          hoverable
          @click="pickCategory(cat)"
        >
          <div class="cy-cat-icon">{{ cat.icon }}</div>
          <div class="cy-cat-title">{{ cat.label }}</div>
          <div class="cy-cat-desc">{{ cat.description }}</div>
          <div v-if="categoryRecommended(cat)" class="cy-cat-tag">
            <NTag
              :type="cat.id === 'global_cloud' && !probe?.can_reach_global ? 'warning' : 'success'"
              size="small"
            >
              {{ categoryRecommended(cat) }}
            </NTag>
          </div>
        </NCard>
      </div>

      <!-- ============ Step 2: 选具体模型 ============ -->
      <div v-else-if="step === 2 && chosenCategory && chosenCategory.id !== 'custom'">
        <NSpace align="center" style="margin-bottom: 12px;">
          <NButton ghost size="small" @click="goToStep(1)">← 重选类型</NButton>
          <h3 style="margin: 0;">{{ chosenCategory.icon }} {{ chosenCategory.label }}</h3>
        </NSpace>
        <NEmpty v-if="!modelsToShow.length" description="本类暂无候选" />
        <div v-else class="cy-model-grid">
          <NCard
            v-for="m in modelsToShow"
            :key="m.name"
            class="cy-model-card"
            hoverable
            @click="pickModel(m)"
          >
            <div class="cy-model-name">{{ m.name }}</div>
            <div class="cy-model-desc">{{ m.description }}</div>
            <div class="cy-model-meta">
              <NTag size="small">{{ m.cost_hint }}</NTag>
              <NTag
                v-if="m.api_key_env && probe?.configured_api_keys.includes(m.api_key_env)"
                size="small"
                type="success"
              >
                ✓ Key 已配
              </NTag>
              <NTag v-if="m.is_local" size="small" type="info">
                {{ m.size_gb }}GB / {{ m.min_ram_gb }}GB RAM
              </NTag>
              <NTag v-if="m.is_local && probe?.ollama_models.some(x => x.startsWith(m.model_id.split(':')[0]))" size="small" type="success">
                ✓ 已下载
              </NTag>
            </div>
          </NCard>
        </div>
      </div>

      <!-- ============ Step 2 (custom): 自定义 endpoint ============ -->
      <div v-else-if="step === 2 && chosenCategory?.id === 'custom'">
        <NSpace align="center" style="margin-bottom: 12px;">
          <NButton ghost size="small" @click="goToStep(1)">← 重选类型</NButton>
          <h3 style="margin: 0;">🔧 自定义 endpoint</h3>
        </NSpace>
        <NCard>
          <NSpace vertical>
            <div>
              <label class="cy-label">逻辑模型名</label>
              <NInput v-model:value="custom.name" placeholder="如 my-vllm-qwen" />
            </div>
            <div>
              <label class="cy-label">model_id（API 实际 model 字段）</label>
              <NInput v-model:value="custom.model_id" placeholder="如 Qwen/Qwen3-32B" />
            </div>
            <div>
              <label class="cy-label">base_url</label>
              <NInput v-model:value="custom.base_url" placeholder="如 http://10.0.0.5:8000/v1" />
            </div>
            <div>
              <label class="cy-label">API Key 环境变量名（无 key 留空）</label>
              <NInput v-model:value="custom.api_key_env" placeholder="如 MY_API_KEY" />
            </div>
            <div>
              <label class="cy-label">说明（可选）</label>
              <NInput v-model:value="custom.description" placeholder="" />
            </div>
            <NButton type="primary" @click="applyCustom">下一步 →</NButton>
          </NSpace>
        </NCard>
      </div>

      <!-- ============ Step 3: 填 Key ============ -->
      <div v-else-if="step === 3 && chosenModel">
        <NSpace align="center" style="margin-bottom: 12px;">
          <NButton ghost size="small" @click="goToStep(2)">← 重选模型</NButton>
          <h3 style="margin: 0;">填 {{ chosenModel.name }} 的 API Key</h3>
        </NSpace>

        <NCard>
          <NSpace vertical :size="14">
            <div class="cy-keyhelper">
              <div>
                <strong>需要环境变量：</strong>
                <code>{{ chosenModel.api_key_env }}</code>
              </div>
              <div v-if="chosenModel.register_url" style="margin-top: 6px;">
                还没有 Key？
                <a :href="chosenModel.register_url" target="_blank" rel="noopener noreferrer">
                  → 去 {{ chosenModel.register_url.replace(/^https?:\/\//, '').split('/')[0] }} 注册 / 生成
                </a>
              </div>
              <div style="margin-top: 6px; color: #888; font-size: 12px;">
                填进来会保存到项目的 <code>.env</code> 文件 + 同步到当前进程；不会上传到任何地方。
              </div>
            </div>

            <NInput
              v-model:value="apiKeyValue"
              :type="apiKeyVisible ? 'text' : 'password'"
              :placeholder="`粘贴 ${chosenModel.api_key_env} 的值`"
              show-password-on="click"
            />

            <NSpace>
              <NButton type="primary" @click="step3Continue">下一步：测试连接 →</NButton>
              <NButton
                v-if="probe?.configured_api_keys.includes(chosenModel.api_key_env)"
                @click="apiKeyValue = ''; step = 4; runTest()"
              >
                直接用已有 Key
              </NButton>
            </NSpace>
          </NSpace>
        </NCard>
      </div>

      <!-- ============ Step 4: 测试 + 保存 ============ -->
      <div v-else-if="step === 4 && chosenModel">
        <NSpace align="center" style="margin-bottom: 12px;">
          <NButton ghost size="small" @click="goToStep(chosenModel.api_key_env ? 3 : 2)">← 上一步</NButton>
          <h3 style="margin: 0;">测试 {{ chosenModel.name }}</h3>
        </NSpace>

        <NCard>
          <div v-if="testing" class="cy-testing">
            <NSpin size="small" />
            <span style="margin-left: 8px;">
              正在调用 {{ chosenModel.name }} 发一句话测试...
              <span v-if="chosenModel.is_local" style="color:#888; font-size: 12px;">
                <br/>本地模型首次推理需要 cold start 加载权重，可能要等 1-3 分钟，请耐心。
              </span>
            </span>
          </div>

          <div v-else-if="testResult?.ok">
            <NAlert type="success" title="✓ 连接成功">
              <div>耗时：{{ testResult.duration_ms }}ms</div>
              <div style="margin-top: 6px;">
                <strong>模型回复：</strong>{{ testResult.sample_reply }}
              </div>
            </NAlert>
            <NSpace style="margin-top: 16px;">
              <NButton
                v-if="!applyDone"
                type="primary"
                size="large"
                :loading="applying"
                @click="applyAndFinish"
              >
                ✓ 保存并启用
              </NButton>
              <NButton v-if="applyDone" type="primary" size="large" @click="goPlayground">
                去 Playground 试试 →
              </NButton>
              <NButton v-if="!applyDone" @click="runTest">重新测试</NButton>
            </NSpace>
          </div>

          <div v-else-if="testResult && !testResult.ok">
            <!-- 本地模型没拉的特殊提示（model_not_pulled 或包含 'not found' 的错误） -->
            <NAlert
              v-if="isModelNotPulledError(testResult)"
              type="warning"
              title="⚠ Ollama 里还没下载这个模型"
            >
              <div style="margin-bottom: 10px;">
                请在 Mac 终端先拉取，再回这里点"重新测试"：
              </div>
              <div class="cy-pull-cmd">
                <code>ollama pull {{ chosenModel.model_id }}</code>
                <NButton size="small" @click="copyPullCmd">复制</NButton>
              </div>
              <div style="margin-top: 10px; font-size: 12px; color: #888;">
                耗时取决于模型大小（{{ chosenModel.size_gb || '?' }} GB）+ 你的网速。
                Apple Silicon 推荐 4B 以下 / Intel Mac 推荐 1.7B 以下。
              </div>
            </NAlert>

            <!-- 一般错误 -->
            <NAlert v-else type="error" title="✗ 连接失败">
              <div><strong>错误码：</strong>{{ testResult.error_code }}</div>
              <div style="margin-top: 6px;">{{ testResult.error_message }}</div>
              <!-- 常见错误的猜测 + 自助跳转 -->
              <div v-if="errorHint" style="margin-top: 10px; padding: 8px; background: #fff7ed; border-radius: 4px; font-size: 12.5px;">
                💡 可能原因：{{ errorHint }}
              </div>
            </NAlert>
            <NSpace style="margin-top: 16px;">
              <NButton type="primary" @click="runTest">重新测试</NButton>
              <NButton @click="goToStep(chosenModel.api_key_env ? 3 : 2)">← 改 Key / 改模型</NButton>
              <NButton @click="runTest">重试</NButton>
            </NSpace>
          </div>
        </NCard>
      </div>
    </NSpin>

    <!-- ============ Ollama 同步对话框 ============ -->
    <NModal
      :show="syncModalShow"
      preset="card"
      title="🔄 同步本机 Ollama 模型"
      style="width: 760px;"
      :closable="!syncApplying"
      @close="syncModalShow = false"
    >
      <NSpin :show="syncLoading">
        <div v-if="syncData">
          <NAlert
            v-if="!syncData.ollama_running"
            type="warning"
            :show-icon="false"
            style="margin-bottom: 12px;"
          >
            本机 Ollama 服务（{{ syncData.ollama_base_url }}）连不上。
            装：<code>brew install ollama && brew services start ollama</code>
          </NAlert>
          <NAlert v-else type="info" :show-icon="false" style="margin-bottom: 12px; font-size: 12.5px;">
            对账：DB <strong>{{ syncData.summary.synced }}</strong> 已同步 ·
            <strong>{{ syncData.summary.new }}</strong> 新发现 ·
            <strong>{{ syncData.summary.orphan }}</strong> 孤立 ·
            <strong>{{ syncData.summary.duplicate }}</strong> 重复 ·
            勾选要操作的项 → 应用
          </NAlert>

          <NEmpty
            v-if="!syncData.items.length"
            description="本机没装 Ollama 模型；先 ollama pull <model> 拉一个"
            size="small"
          />
          <table v-else class="cy-sync-table">
            <thead>
              <tr>
                <th style="width: 36px;"></th>
                <th>Ollama Tag / DB Name</th>
                <th>状态</th>
                <th style="width: 200px;">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="(it, idx) in syncData.items" :key="idx">
                <td style="text-align: center;">
                  <!-- new 项：勾选 = 注册 -->
                  <NCheckbox
                    v-if="it.kind === 'new' && it.tag"
                    :checked="syncRegister.has(it.tag)"
                    @update:checked="(v) => toggleSyncRegister(it.tag!, v)"
                    title="勾选 = 注册到 ChuanYi"
                  />
                  <!-- orphan/duplicate 项：勾选 = 删 db_rows -->
                  <NCheckbox
                    v-else-if="(it.kind === 'orphan' || it.kind === 'duplicate') && it.db_rows.length"
                    :checked="it.db_rows.every((r) => syncDelete.has(r.name))"
                    :indeterminate="
                      it.db_rows.some((r) => syncDelete.has(r.name))
                      && !it.db_rows.every((r) => syncDelete.has(r.name))
                    "
                    @update:checked="(v) => {
                      // 全选/全反选 db_rows
                      it.db_rows.forEach((r) => toggleSyncDelete(r.name, v));
                    }"
                    :title="it.kind === 'orphan' ? '勾选 = 删除孤立行' : '勾选 = 删除重复行（建议保留 active 那行）'"
                  />
                  <span v-else style="color: #ccc;">—</span>
                </td>
                <td>
                  <code v-if="it.tag" style="font-weight: bold;">{{ it.tag }}</code>
                  <div v-if="it.db_rows.length" style="font-size: 11.5px; margin-top: 2px;">
                    <span
                      v-for="(r, ri) in it.db_rows"
                      :key="r.name"
                      style="margin-right: 8px;"
                    >
                      <NCheckbox
                        v-if="it.kind === 'duplicate' || it.kind === 'orphan'"
                        :checked="syncDelete.has(r.name)"
                        @update:checked="(v) => toggleSyncDelete(r.name, v)"
                        size="small"
                        style="margin-right: 4px;"
                      />
                      <code>{{ r.name }}</code>
                      <NTag v-if="r.is_active" size="tiny" type="success" :bordered="false" style="margin-left:2px;">
                        active
                      </NTag>
                      <NTag
                        v-if="r.used_by_apps.length"
                        size="tiny"
                        :bordered="false"
                        style="margin-left:2px; background:#fff3e0;"
                      >
                        {{ r.used_by_apps.join(",") }}
                      </NTag>
                      <span v-if="ri < it.db_rows.length - 1">·</span>
                    </span>
                  </div>
                  <div v-if="it.kind === 'new' && it.suggested_name" style="font-size: 11.5px; color:#888; margin-top: 2px;">
                    建议名：<code>{{ it.suggested_name }}</code>
                  </div>
                </td>
                <td>
                  <NTag :type="syncItemKindLabel(it.kind).type" size="small">
                    {{ syncItemKindLabel(it.kind).label }}
                  </NTag>
                </td>
                <td style="font-size: 11.5px; color:#666;">
                  <span v-if="it.kind === 'synced'">无需操作</span>
                  <span v-else-if="it.kind === 'new'">注册后到列表点【测试】</span>
                  <span v-else-if="it.kind === 'orphan'" style="color:#cf1322;">本机 Ollama 已无此 tag</span>
                  <span v-else-if="it.kind === 'duplicate'" style="color:#cf1322;">建议留 1 行删多余</span>
                </td>
              </tr>
            </tbody>
          </table>
        </div>
      </NSpin>

      <template #action>
        <NSpace justify="end">
          <NButton @click="syncModalShow = false" :disabled="syncApplying">取消</NButton>
          <NButton
            type="primary"
            :loading="syncApplying"
            :disabled="!syncData?.ollama_running || (syncRegister.size === 0 && syncDelete.size === 0)"
            @click="applySyncOllama"
          >
            应用（注册 {{ syncRegister.size }} · 删除 {{ syncDelete.size }}）
          </NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>

<style>
.cy-setup {
  max-width: 1200px;
}

/* v0.4.3：ollama pull 命令展示 */
.cy-pull-cmd {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  background: #1f2937;
  color: #e5e7eb;
  padding: 8px 12px;
  border-radius: 6px;
  font-family: ui-monospace, "SF Mono", Consolas, monospace;
  font-size: 13px;
}
.cy-pull-cmd code {
  background: transparent;
  color: inherit;
}

/* v0.4.3：步骤条已完成步骤可点击回退 hover 提示 */
.cy-clickable-steps :deep(.n-step--finish-status:hover .n-step-indicator),
.cy-clickable-steps :deep(.n-step--finish-status:hover .n-step-content) {
  filter: brightness(0.92);
  transition: filter 0.15s;
}
.cy-clickable-steps :deep(.n-step--finish-status) {
  cursor: pointer;
}
.cy-clickable-steps :deep(.n-step--wait-status),
.cy-clickable-steps :deep(.n-step--process-status) {
  cursor: default;
}
.cy-installed-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}
.cy-installed-table th,
.cy-installed-table td {
  padding: 6px 10px;
  border-bottom: 1px solid #f0f0f3;
  text-align: left;
  vertical-align: middle;
}
.cy-installed-table th {
  font-weight: 600;
  color: #666;
  background: #fafafb;
  font-size: 11.5px;
}
.cy-installed-table tr:hover td {
  background: #f9fafb;
}
.cy-installed-table tr.cy-row-active td {
  background: #e8f5e9;
}
.cy-installed-table tr.cy-row-active:hover td {
  background: #d8eddb;
}
.cy-sync-table {
  width: 100%;
  border-collapse: collapse;
  font-size: 12.5px;
}
.cy-sync-table th,
.cy-sync-table td {
  padding: 8px 10px;
  border-bottom: 1px solid #f0f0f3;
  text-align: left;
  vertical-align: top;
}
.cy-sync-table th {
  font-weight: 600;
  color: #666;
  background: #fafafb;
  font-size: 11.5px;
}
.cy-step1-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: 16px;
}
.cy-cat-card {
  cursor: pointer;
  transition: all 0.15s ease;
}
.cy-cat-card:hover {
  border-color: var(--cy-primary, #2563eb);
  transform: translateY(-2px);
}
.cy-disabled {
  opacity: 0.6;
}
.cy-cat-icon {
  font-size: 36px;
  margin-bottom: 6px;
}
.cy-cat-title {
  font-size: 16px;
  font-weight: 600;
  margin-bottom: 4px;
}
.cy-cat-desc {
  font-size: 12.5px;
  color: #666;
  margin-bottom: 10px;
  line-height: 1.5;
}
.cy-cat-tag {
  margin-top: 6px;
}
.cy-model-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
  gap: 12px;
}
.cy-model-card {
  cursor: pointer;
  transition: all 0.15s ease;
}
.cy-model-card:hover {
  border-color: #2563eb;
}
.cy-model-name {
  font-weight: 600;
  font-size: 14px;
  margin-bottom: 4px;
}
.cy-model-desc {
  font-size: 12.5px;
  color: #555;
  margin-bottom: 10px;
  line-height: 1.5;
}
.cy-model-meta {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.cy-keyhelper code {
  background: #f0f0f4;
  padding: 1px 6px;
  border-radius: 3px;
  font-family: ui-monospace, monospace;
  font-size: 12px;
}
.cy-testing {
  display: flex;
  align-items: center;
  padding: 16px 0;
}
.cy-label {
  display: block;
  font-size: 12.5px;
  color: #555;
  margin-bottom: 4px;
}
</style>
