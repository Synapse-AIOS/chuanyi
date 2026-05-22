<script setup lang="ts">
import { onMounted, ref } from "vue";
import { RouterLink, useRouter } from "vue-router";
import {
  NAlert,
  NButton,
  NCard,
  NDataTable,
  NEmpty,
  NForm,
  NFormItem,
  NInput,
  NModal,
  NSelect,
  NSpace,
  NTag,
  useMessage,
  type DataTableColumns,
} from "naive-ui";
import { AppsApi, type AppDetail, type AppCreatePayload } from "@/api/apps";
import { ModelsApi, type ModelEntry } from "@/api/models";
import OpenApiImportWizard from "@/components/OpenApiImportWizard.vue";

const router = useRouter();
const message = useMessage();

const loading = ref(false);
const apps = ref<AppDetail[]>([]);
// v0.3 多激活：每个 App 自由选 model（从已激活的列表里挑）
const activeModels = ref<ModelEntry[]>([]);
const showCreate = ref(false);
const form = ref<AppCreatePayload>({
  name: "",
  description: "",
  model_name: "",
  system_prompt: "",
  fallback_chain: [],
  session_config: {},
});

// 行内导入 OpenAPI
const showWizard = ref(false);
const wizardAppName = ref("");

// 行内编辑
const showEdit = ref(false);
const editTarget = ref<AppDetail | null>(null);
const editForm = ref<{ description: string; model_name: string; system_prompt: string }>({
  description: "",
  model_name: "",
  system_prompt: "",
});

function openImportFor(appName: string) {
  wizardAppName.value = appName;
  showWizard.value = true;
}

async function openEditFor(app: AppDetail) {
  await loadActiveModels();
  editTarget.value = app;
  editForm.value = {
    description: app.description || "",
    model_name: app.model_name,
    system_prompt: app.system_prompt || "",
  };
  showEdit.value = true;
}

async function submitEdit() {
  if (!editTarget.value) return;
  if (!editForm.value.model_name) {
    message.warning("model 不能为空");
    return;
  }
  try {
    await AppsApi.update(editTarget.value.name, {
      description: editForm.value.description,
      model_name: editForm.value.model_name,
      system_prompt: editForm.value.system_prompt,
    });
    message.success("保存成功");
    showEdit.value = false;
    await load();
  } catch (err: any) {
    message.error(err.uiMessage || "保存失败");
  }
}

async function loadActiveModels() {
  try {
    activeModels.value = await ModelsApi.list({ status: "active" });
  } catch (err: any) {
    console.warn("ModelsApi.list 失败", err);
    activeModels.value = [];
  }
}

async function openCreateDialog() {
  await loadActiveModels();
  // 默认选第一个已激活模型
  if (!form.value.model_name && activeModels.value.length > 0) {
    form.value.model_name = activeModels.value[0].name;
  }
  showCreate.value = true;
}

const columns: DataTableColumns<AppDetail> = [
  { title: "App", key: "name", render: (row) => row.name },
  { title: "模型", key: "model_name" },
  {
    title: "工具集",
    key: "toolsets_count",
    render: (row) => `${row.toolsets.length} 个`,
  },
  {
    title: "工具数",
    key: "tools_count",
    render: (row) =>
      row.toolsets.reduce((sum, ts) => sum + ts.tools_count, 0),
  },
  {
    title: "状态",
    key: "status",
    render: (row) => {
      const ok = row.toolsets.every((ts) => ts.refresh_status === "success");
      return h(NTag, { type: ok ? "success" : "warning", size: "small" }, () =>
        ok ? "正常" : "需关注",
      );
    },
  },
  {
    title: "操作",
    key: "actions",
    width: 280,
    render: (row) => {
      return h(NSpace, { size: "small" }, () => [
        h(
          NButton,
          {
            size: "small",
            type: "primary",
            ghost: true,
            onClick: () => openImportFor(row.name),
            title: "导入或刷新该 App 的 OpenAPI",
          },
          () => "导入 OpenAPI",
        ),
        h(
          NButton,
          {
            size: "small",
            onClick: () => openEditFor(row),
          },
          () => "编辑",
        ),
        h(
          NButton,
          {
            size: "small",
            onClick: () => router.push(`/apps/${row.name}`),
          },
          () => "详情",
        ),
        h(
          NButton,
          {
            size: "small",
            type: "error",
            ghost: true,
            onClick: () => removeApp(row.name),
          },
          () => "删除",
        ),
      ]);
    },
  },
];

import { h } from "vue";

async function load() {
  loading.value = true;
  try {
    apps.value = await AppsApi.list();
  } catch (err: any) {
    message.error(err.uiMessage || "加载失败");
  } finally {
    loading.value = false;
  }
}

async function submitCreate() {
  if (!form.value.name) {
    message.warning("name 必填");
    return;
  }
  if (!form.value.model_name) {
    message.warning("请选一个 model（先去【模型配置】激活至少一个）");
    return;
  }
  try {
    await AppsApi.create({
      ...form.value,
      fallback_chain: form.value.fallback_chain || [],
      session_config: form.value.session_config || {},
    });
    showCreate.value = false;
    form.value = {
      name: "",
      description: "",
      model_name: "",
      system_prompt: "",
      fallback_chain: [],
      session_config: {},
    };
    message.success("创建成功");
    load();
  } catch (err: any) {
    message.error(err.uiMessage || "创建失败");
  }
}

async function removeApp(name: string) {
  if (!confirm(`确认删除 app "${name}"？这会级联删除其下所有 toolset 与 tools。`)) {
    return;
  }
  try {
    await AppsApi.remove(name);
    message.success("已删除");
    load();
  } catch (err: any) {
    message.error(err.uiMessage || "删除失败");
  }
}

onMounted(load);
</script>

<template>
  <div>
    <NSpace justify="space-between" align="center" style="margin-bottom: 16px;">
      <h2 style="margin: 0; font-size: 20px;">App 管理</h2>
      <NButton type="primary" @click="openCreateDialog">新建 App</NButton>
    </NSpace>

    <NCard :bordered="false">
      <NEmpty v-if="!loading && !apps.length" description="还没有 App" />
      <NDataTable
        v-else
        :columns="columns"
        :data="apps"
        :loading="loading"
        :row-key="(row: AppDetail) => row.name"
        size="small"
      />
    </NCard>

    <NModal v-model:show="showCreate" preset="card" title="新建 App" style="width: 600px;">
      <NForm label-placement="left" label-width="120">
        <NFormItem label="名称" required>
          <NInput v-model:value="form.name" placeholder="例如 demo-app" />
        </NFormItem>
        <NFormItem label="描述">
          <NInput v-model:value="form.description" type="textarea" :rows="2" />
        </NFormItem>
        <NFormItem label="使用模型" required>
          <NSelect
            v-if="activeModels.length > 0"
            v-model:value="form.model_name"
            :options="activeModels.map(m => ({
              label: `${m.name}  (${m.provider} / ${m.model_id})`,
              value: m.name,
            }))"
            placeholder="选一个已激活的模型"
            filterable
          />
          <NAlert v-else type="error" :show-icon="false">
            <strong>还没有已激活的模型。</strong>
            请先去 <RouterLink to="/setup">🧙 模型配置</RouterLink>
            激活至少一个模型。
          </NAlert>
        </NFormItem>
        <NFormItem label="System Prompt">
          <NInput v-model:value="form.system_prompt" type="textarea" :rows="4" />
        </NFormItem>
      </NForm>
      <template #action>
        <NSpace justify="end">
          <NButton @click="showCreate = false">取消</NButton>
          <NButton type="primary" @click="submitCreate">创建</NButton>
        </NSpace>
      </template>
    </NModal>

    <!-- 行内导入 OpenAPI 向导 -->
    <OpenApiImportWizard
      v-if="showWizard"
      :app-name="wizardAppName"
      @close="showWizard = false"
      @done="() => { showWizard = false; load(); }"
    />

    <!-- 行内编辑 App -->
    <NModal
      v-model:show="showEdit"
      preset="card"
      :title="`编辑 ${editTarget?.name || ''}`"
      style="width: 600px;"
    >
      <NForm v-if="editTarget" label-placement="left" label-width="100">
        <NFormItem label="名称">
          <NInput :value="editTarget.name" disabled />
          <span style="font-size: 11.5px; color: #888; margin-left: 8px;">
            （不可改；要换名先删再建）
          </span>
        </NFormItem>
        <NFormItem label="描述">
          <NInput v-model:value="editForm.description" type="textarea" :rows="2" />
        </NFormItem>
        <NFormItem label="使用模型" required>
          <NSelect
            v-model:value="editForm.model_name"
            :options="activeModels.map(m => ({
              label: `${m.name}  (${m.provider} / ${m.model_id})`,
              value: m.name,
            }))"
            placeholder="选一个已激活的模型"
            filterable
          />
        </NFormItem>
        <NFormItem label="System Prompt">
          <NInput
            v-model:value="editForm.system_prompt"
            type="textarea"
            :rows="4"
            placeholder="留空走默认；定制业务话术写这里"
          />
        </NFormItem>
      </NForm>
      <template #action>
        <NSpace justify="end">
          <NButton @click="showEdit = false">取消</NButton>
          <NButton type="primary" @click="submitEdit">保存</NButton>
        </NSpace>
      </template>
    </NModal>
  </div>
</template>
