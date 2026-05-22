<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import {
  NAlert,
  NButton,
  NCard,
  NDataTable,
  NDrawer,
  NDrawerContent,
  NEmpty,
  NForm,
  NFormItem,
  NInput,
  NInputNumber,
  NModal,
  NSpace,
  NSwitch,
  NTag,
  useMessage,
  type DataTableColumns,
} from "naive-ui";
import { h } from "vue";
import {
  ScriptsApi,
  type ScriptDetail,
  type ScriptEntry,
  type ScriptVersionEntry,
  type VersionContent,
} from "@/api/scripts";

const message = useMessage();

const scripts = ref<ScriptEntry[]>([]);
const loading = ref(false);

// 创建对话框
const showCreate = ref(false);
const createForm = ref({
  name: "",
  description: "",
  timeout_seconds: 30,
  content: SAMPLE_SCRIPT(),
  note: "v1（首版）",
});

function SAMPLE_SCRIPT(): string {
  return `__chuanyi_name__ = "示例脚本"
__chuanyi_description__ = "演示自定义 Python 工具的最简形式"
__chuanyi_render__ = "card"

def chuanyi_run(ctx, args):
    """ChuanYi 会调用这个函数。

    ctx: 含 ctx.tool / ctx.args / ctx.user_context / ctx.trace_id / ctx.log()
    args: LLM 解析后的参数 dict

    返回:
      - dict 形如 {"value": ..., "title": ...}
      - 或 {"status": "success", "summary": "..."}（自动包成 ReceiptAction）
      - 或自构造的 Action dict（含 type/subtype）
    """
    name = args.get("name", "World")
    return {
        "value": f"Hello, {name}!",
        "title": "示例响应",
        "unit": "条",
    }
`;
}

// 详情抽屉
const detailOpen = ref(false);
const detail = ref<ScriptDetail | null>(null);
const detailLoading = ref(false);
const versionContent = ref<string>("");
const selectedVersion = ref<number | null>(null);

// 测试
const showTest = ref(false);
const testArgs = ref<string>('{"name": "ChuanYi"}');
const testResult = ref<any>(null);
const testing = ref(false);

// 新版本
const showAddVersion = ref(false);
const newVersionForm = ref({
  content: "",
  note: "",
  set_active: true,
});

async function loadList() {
  loading.value = true;
  try {
    scripts.value = await ScriptsApi.list();
  } catch (err: any) {
    message.error(err.uiMessage || "加载脚本失败");
  } finally {
    loading.value = false;
  }
}

async function openDetail(id: number) {
  detailOpen.value = true;
  detailLoading.value = true;
  try {
    detail.value = await ScriptsApi.get(id);
    if (detail.value.active_version !== null) {
      await loadVersionContent(detail.value.active_version);
    }
  } catch (err: any) {
    message.error(err.uiMessage || "加载详情失败");
  } finally {
    detailLoading.value = false;
  }
}

async function loadVersionContent(version: number) {
  if (!detail.value) return;
  selectedVersion.value = version;
  try {
    const v = await ScriptsApi.getVersion(detail.value.id, version);
    versionContent.value = v.content;
  } catch (err: any) {
    message.error(err.uiMessage || "加载版本失败");
  }
}

async function activate(version: number) {
  if (!detail.value) return;
  try {
    detail.value = await ScriptsApi.activate(detail.value.id, version);
    message.success(`已切换到 v${version}`);
    loadList();
  } catch (err: any) {
    message.error(err.uiMessage || "切换失败");
  }
}

async function submitCreate() {
  if (!createForm.value.name || !createForm.value.content) {
    message.warning("name 和内容必填");
    return;
  }
  try {
    await ScriptsApi.create({
      name: createForm.value.name,
      description: createForm.value.description || undefined,
      timeout_seconds: createForm.value.timeout_seconds,
      content: createForm.value.content,
      note: createForm.value.note || undefined,
    });
    message.success("已创建");
    showCreate.value = false;
    createForm.value = {
      name: "",
      description: "",
      timeout_seconds: 30,
      content: SAMPLE_SCRIPT(),
      note: "v1（首版）",
    };
    loadList();
  } catch (err: any) {
    message.error(err.uiMessage || "创建失败");
  }
}

async function submitNewVersion() {
  if (!detail.value || !newVersionForm.value.content) return;
  try {
    detail.value = await ScriptsApi.addVersion(detail.value.id, {
      content: newVersionForm.value.content,
      note: newVersionForm.value.note || undefined,
      set_active: newVersionForm.value.set_active,
    });
    message.success("新版本已上传");
    showAddVersion.value = false;
    loadList();
  } catch (err: any) {
    message.error(err.uiMessage || "上传失败");
  }
}

async function runTest() {
  if (!detail.value) return;
  let args: any = {};
  try {
    args = JSON.parse(testArgs.value);
  } catch {
    message.error("args 不是合法 JSON");
    return;
  }
  testing.value = true;
  testResult.value = null;
  try {
    testResult.value = await ScriptsApi.test(detail.value.id, { args });
  } catch (err: any) {
    testResult.value = { ok: false, error_message: err.uiMessage || err.message };
  } finally {
    testing.value = false;
  }
}

async function removeScript(id: number) {
  if (!confirm("确认删除？所有版本都会一起删除。")) return;
  try {
    await ScriptsApi.remove(id);
    message.success("已删除");
    detailOpen.value = false;
    loadList();
  } catch (err: any) {
    message.error(err.uiMessage || "删除失败");
  }
}

const columns: DataTableColumns<ScriptEntry> = [
  { title: "ID", key: "id", width: 60 },
  { title: "名称", key: "name", width: 180 },
  { title: "描述", key: "description", render: (r) => r.description || "—" },
  { title: "Active", key: "active_version", width: 80, render: (r) => r.active_version ? `v${r.active_version}` : "—" },
  { title: "版本数", key: "versions_count", width: 80 },
  {
    title: "状态",
    key: "enabled",
    width: 80,
    render: (r) => h(NTag, { size: "small", type: r.enabled ? "success" : "warning" }, () => r.enabled ? "启用" : "禁用"),
  },
  {
    title: "操作",
    key: "actions",
    width: 200,
    render: (r) => h(NSpace, {}, () => [
      h(NButton, { size: "small", onClick: () => openDetail(r.id) }, () => "详情 / 调试"),
      h(NButton, { size: "small", type: "error", ghost: true, onClick: () => removeScript(r.id) }, () => "删除"),
    ]),
  },
];

onMounted(loadList);
</script>

<template>
  <div>
    <NSpace justify="space-between" align="center" style="margin-bottom: 16px;">
      <h2 style="margin: 0; font-size: 20px;">🐍 自定义 Python 脚本</h2>
      <NButton type="primary" @click="showCreate = true">+ 新建脚本</NButton>
    </NSpace>

    <NCard :bordered="false">
      <NEmpty v-if="!loading && !scripts.length" description="还没有自定义脚本">
        <template #extra>
          <NButton size="small" type="primary" @click="showCreate = true">创建第一个</NButton>
        </template>
      </NEmpty>
      <NDataTable
        v-else
        :columns="columns"
        :data="scripts"
        :loading="loading"
        :row-key="(r: ScriptEntry) => r.id"
        size="small"
      />
    </NCard>

    <!-- 新建对话框 -->
    <NModal v-model:show="showCreate" preset="card" title="新建 Python 脚本" style="width: 880px;">
      <NForm label-placement="left" label-width="120">
        <NFormItem label="名称" required>
          <NInput v-model:value="createForm.name" placeholder="如 my-tool（字母/数字/-/_）" />
        </NFormItem>
        <NFormItem label="描述">
          <NInput v-model:value="createForm.description" type="textarea" :rows="2" />
        </NFormItem>
        <NFormItem label="超时(秒)">
          <NInputNumber v-model:value="createForm.timeout_seconds" :min="1" :max="600" />
        </NFormItem>
        <NFormItem label="脚本内容" required>
          <NInput
            v-model:value="createForm.content"
            type="textarea"
            :rows="14"
            style="font-family: ui-monospace, monospace; font-size: 12.5px;"
          />
        </NFormItem>
        <NFormItem label="提交说明">
          <NInput v-model:value="createForm.note" />
        </NFormItem>
      </NForm>
      <template #action>
        <NSpace justify="end">
          <NButton @click="showCreate = false">取消</NButton>
          <NButton type="primary" @click="submitCreate">创建</NButton>
        </NSpace>
      </template>
    </NModal>

    <!-- 详情抽屉 -->
    <NDrawer v-model:show="detailOpen" :width="900">
      <NDrawerContent v-if="detail" :title="`脚本：${detail.name}`" closable>
        <NSpace vertical :size="14">
          <NCard size="small" title="基础信息">
            <div style="font-size: 13px;">
              <div>名称：<strong>{{ detail.name }}</strong></div>
              <div>描述：{{ detail.description || "—" }}</div>
              <div>Active：v{{ detail.active_version || "—" }}（共 {{ detail.versions_count }} 个版本）</div>
              <div>超时：{{ detail.timeout_seconds }}s</div>
            </div>
          </NCard>

          <NCard size="small" title="版本">
            <template #header-extra>
              <NButton size="small" @click="showAddVersion = true">+ 上传新版本</NButton>
            </template>
            <NSpace :size="6">
              <NTag
                v-for="v in detail.versions"
                :key="v.id"
                :type="v.version === detail.active_version ? 'success' : 'default'"
                checkable
                :checked="v.version === selectedVersion"
                @click="loadVersionContent(v.version)"
              >
                v{{ v.version }}
                <span v-if="v.version === detail.active_version" style="font-size: 10px;"> · active</span>
              </NTag>
            </NSpace>
            <div v-if="selectedVersion !== null" style="margin-top: 12px;">
              <NSpace align="center" style="margin-bottom: 6px;">
                <strong>v{{ selectedVersion }}</strong>
                <NButton
                  v-if="selectedVersion !== detail.active_version"
                  size="tiny"
                  type="primary"
                  @click="activate(selectedVersion)"
                >设为 active</NButton>
              </NSpace>
              <pre style="background:#f7f7f9; padding:10px; border-radius:4px; font-size:12px; overflow-x:auto; max-height: 320px; overflow-y: auto;">{{ versionContent }}</pre>
            </div>
          </NCard>

          <NCard size="small" title="🧪 调试">
            <NSpace vertical>
              <div style="font-size: 12px; color:#666;">
                args（JSON）—— 模拟 LLM 传给脚本的参数：
              </div>
              <NInput
                v-model:value="testArgs"
                type="textarea"
                :rows="3"
                style="font-family: ui-monospace, monospace; font-size: 12px;"
              />
              <NButton type="primary" :loading="testing" @click="runTest">运行 active 版本</NButton>
              <div v-if="testResult">
                <NAlert
                  :type="testResult.ok ? 'success' : 'error'"
                  :title="testResult.ok ? `✓ v${testResult.version} 跑通` : `✗ ${testResult.error_code || '失败'}`"
                >
                  <pre style="margin:0; font-size:11px; white-space:pre-wrap;">{{ JSON.stringify(testResult.action || testResult.error_message, null, 2) }}</pre>
                </NAlert>
              </div>
            </NSpace>
          </NCard>
        </NSpace>
      </NDrawerContent>
    </NDrawer>

    <!-- 新版本对话框 -->
    <NModal v-model:show="showAddVersion" preset="card" title="上传新版本" style="width: 880px;">
      <NForm label-placement="left" label-width="100">
        <NFormItem label="脚本内容" required>
          <NInput
            v-model:value="newVersionForm.content"
            type="textarea"
            :rows="16"
            style="font-family: ui-monospace, monospace; font-size: 12.5px;"
          />
        </NFormItem>
        <NFormItem label="提交说明">
          <NInput v-model:value="newVersionForm.note" placeholder="改动了什么" />
        </NFormItem>
        <NFormItem label="设为 active">
          <NSwitch v-model:value="newVersionForm.set_active" />
        </NFormItem>
      </NForm>
      <template #action>
        <NSpace justify="end">
          <NButton @click="showAddVersion = false">取消</NButton>
          <NButton type="primary" @click="submitNewVersion">上传</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>
