<script setup lang="ts">
/**
 * v0.3 简化版：3 步 wizard → 1 个表单页 + 自动推断 + 高级选项可折叠
 *
 * 默认行为：
 *   - URL 拉取（最常见）
 *   - Toolset 名自动从 URL 推断（如 http://x:9100/openapi.json → "x"）
 *   - Base URL 解析后自动取 OpenAPI 的 servers[0]
 *   - 全部 tools 自动选中
 *   - 一键【导入】：内部 parse → import 一次往返完成
 *
 * 高级选项（折叠）：
 *   - 改 toolset 名 / base url / 超时
 *   - 看 warnings + 取消勾选某些 op
 */
import { computed, ref } from "vue";
import {
  NAlert,
  NButton,
  NCheckbox,
  NDataTable,
  NForm,
  NFormItem,
  NInput,
  NInputNumber,
  NModal,
  NRadioButton,
  NRadioGroup,
  NSpace,
  NTag,
  useMessage,
  type DataTableColumns,
} from "naive-ui";
import { h } from "vue";
import {
  OpenApiAdminApi,
  type ImportRequest,
  type ParseRequest,
  type ParseResponse,
  type ParseToolEntry,
} from "@/api/openapi";

const props = defineProps<{ appName: string }>();
const emit = defineEmits<{ (e: "close"): void; (e: "done"): void }>();

const message = useMessage();

// 来源
const sourceType = ref<"openapi_url" | "openapi_inline">("openapi_url");
const sourceUrl = ref("");
const sourceContent = ref("");

// 推断 / 用户可改
const toolsetName = ref("");
const baseUrl = ref("");
const timeoutSeconds = ref(10);

// 内部状态
const parseResult = ref<ParseResponse | null>(null);
const selectedOps = ref<Set<string>>(new Set());
const showAdvanced = ref(false);
const submitting = ref(false);

// 自动推断 toolset_name（从 URL 拿 host 第一段）
function inferToolsetName(url: string): string {
  try {
    const u = new URL(url);
    // localhost:9100 → "littlemart"（看 path）；api.example.com → "example"
    const path = u.pathname.replace("/openapi.json", "").replace("/openapi.yaml", "").replace(/^\/+/, "");
    if (path) return path.split("/")[0];
    const host = u.hostname;
    if (host === "localhost" || host.startsWith("127.")) {
      return "service-" + u.port;  // 用端口区分多个本地服务
    }
    return host.split(".")[0];
  } catch {
    return "default";
  }
}

// URL 改了 → 自动推断 toolset 名
function onUrlChange(v: string) {
  sourceUrl.value = v;
  if (!toolsetName.value || toolsetName.value.startsWith("service-") || toolsetName.value === "default") {
    toolsetName.value = inferToolsetName(v);
  }
}

const canImport = computed(() => {
  if (sourceType.value === "openapi_url") return !!sourceUrl.value.trim();
  return !!sourceContent.value.trim();
});

// 一键导入：parse + import 一次完成
async function doImport() {
  if (!canImport.value) {
    message.warning("先填 OpenAPI 来源");
    return;
  }

  submitting.value = true;
  try {
    // 1. parse
    const parsePayload: ParseRequest = {
      source_type: sourceType.value,
      timeout_seconds: timeoutSeconds.value,
    };
    if (sourceType.value === "openapi_url") parsePayload.source_url = sourceUrl.value.trim();
    if (sourceType.value === "openapi_inline") parsePayload.content = sourceContent.value;

    parseResult.value = await OpenApiAdminApi.parse(parsePayload);

    if (parseResult.value.errors.length > 0) {
      message.error(`解析错误：${parseResult.value.errors[0].message}`);
      submitting.value = false;
      return;
    }

    // 2. 自动填 base_url（如未指定）
    if (!baseUrl.value && parseResult.value.servers.length) {
      baseUrl.value = parseResult.value.servers[0];
    }
    if (!baseUrl.value && sourceType.value === "openapi_url") {
      // 从 URL 推：去掉 /openapi.json 部分
      try {
        const u = new URL(sourceUrl.value);
        baseUrl.value = `${u.protocol}//${u.host}`;
      } catch { /* */ }
    }

    if (!baseUrl.value) {
      message.error("无法推断 Base URL，请在【高级选项】手填");
      submitting.value = false;
      return;
    }

    // 3. 全选（除非用户在高级选项里改了）
    if (selectedOps.value.size === 0) {
      selectedOps.value = new Set(
        parseResult.value.tools.filter((t) => !t.ignored).map((t) => t.operation_id),
      );
    }

    if (!toolsetName.value) {
      toolsetName.value = "default";
    }

    // 4. import
    const req: ImportRequest = {
      app_name: props.appName,
      toolset_name: toolsetName.value,
      raw_content: parseResult.value.raw_content,
      source_type: sourceType.value,
      source_url: sourceType.value === "openapi_url" ? sourceUrl.value : "",
      source_path: "",
      base_url: baseUrl.value,
      timeout_seconds: timeoutSeconds.value,
      selected_operations: Array.from(selectedOps.value),
      operation_overrides: {},
    };
    const res = await OpenApiAdminApi.import(req);

    const warningTip = parseResult.value.warnings.length
      ? `（${parseResult.value.warnings.length} 条 warning，去工具集详情看）`
      : "";
    message.success(`已导入 ${res.imported_count} 个工具${warningTip}`);
    emit("done");
  } catch (err: any) {
    message.error(err.uiMessage || err.message || "导入失败");
  } finally {
    submitting.value = false;
  }
}

// 高级选项打开后：先 parse 一次让用户能看到 tools 列表勾选
async function loadParsePreview() {
  if (parseResult.value || !canImport.value) return;
  try {
    const parsePayload: ParseRequest = {
      source_type: sourceType.value,
      timeout_seconds: timeoutSeconds.value,
    };
    if (sourceType.value === "openapi_url") parsePayload.source_url = sourceUrl.value.trim();
    if (sourceType.value === "openapi_inline") parsePayload.content = sourceContent.value;
    parseResult.value = await OpenApiAdminApi.parse(parsePayload);
    selectedOps.value = new Set(
      parseResult.value.tools.filter((t) => !t.ignored).map((t) => t.operation_id),
    );
    if (!baseUrl.value && parseResult.value.servers.length) {
      baseUrl.value = parseResult.value.servers[0];
    }
  } catch (err: any) {
    message.warning("预览失败：" + (err.uiMessage || err.message));
  }
}

function onToggleAdvanced(v: boolean) {
  showAdvanced.value = v;
  if (v) loadParsePreview();
}

const toolColumns: DataTableColumns<ParseToolEntry> = [
  { type: "selection", fixed: "left" },
  { title: "Method", key: "method", width: 80,
    render: (row) => h(NTag, { size: "small" }, () => row.method) },
  { title: "Path", key: "path", width: 200 },
  { title: "Summary", key: "summary" },
  { title: "Mode", key: "semantic_mode", width: 80,
    render: (row) => h(NTag, { type: "info", size: "small" }, () => row.semantic_mode) },
];
</script>

<template>
  <NModal
    :show="true"
    preset="card"
    title="导入 OpenAPI"
    style="width: 720px;"
    :closable="!submitting"
    @close="emit('close')"
  >
    <NSpace vertical :size="14">
      <NAlert type="info" :show-icon="false" style="font-size: 12.5px;">
        💡 大部分情况只需填一个 <strong>OpenAPI URL</strong>，其它字段（Toolset 名 / Base URL）自动推断。
        <br />常见来源：<code>http://localhost:9100/openapi.json</code> （LittleMart Demo）
      </NAlert>

      <!-- 来源 -->
      <NForm label-placement="left" label-width="100" :show-feedback="false">
        <NFormItem label="App">
          <NTag type="success" :bordered="false">{{ appName }}</NTag>
        </NFormItem>

        <NFormItem label="来源">
          <NRadioGroup v-model:value="sourceType" size="small">
            <NRadioButton value="openapi_url">URL（推荐）</NRadioButton>
            <NRadioButton value="openapi_inline">直接粘贴</NRadioButton>
          </NRadioGroup>
        </NFormItem>

        <NFormItem v-if="sourceType === 'openapi_url'" label="URL" required>
          <NInput
            :value="sourceUrl"
            placeholder="http://localhost:9100/openapi.json"
            @update:value="onUrlChange"
          />
        </NFormItem>
        <NFormItem v-if="sourceType === 'openapi_inline'" label="内容" required>
          <NInput
            v-model:value="sourceContent"
            type="textarea"
            :rows="8"
            placeholder="粘贴 OpenAPI 3.x JSON 或 YAML 全文"
          />
        </NFormItem>
      </NForm>

      <!-- 高级选项 -->
      <div>
        <NCheckbox :checked="showAdvanced" @update:checked="onToggleAdvanced">
          高级选项
          <span style="color:#888; font-size: 11.5px; margin-left: 6px;">
            （改 Toolset 名、Base URL、按 op 取消选）
          </span>
        </NCheckbox>
      </div>

      <div v-if="showAdvanced" style="background: #fafbfc; padding: 12px 16px; border-radius: 6px;">
        <NForm label-placement="left" label-width="120" :show-feedback="false">
          <NFormItem label="Toolset 名">
            <NInput
              v-model:value="toolsetName"
              :placeholder="`自动推断（如 ${inferToolsetName(sourceUrl) || 'default'}）`"
            />
          </NFormItem>
          <NFormItem label="Base URL">
            <NInput
              v-model:value="baseUrl"
              placeholder="解析后自动取 OpenAPI servers[0]"
            />
          </NFormItem>
          <NFormItem label="超时(秒)">
            <NInputNumber v-model:value="timeoutSeconds" :min="1" :max="120" size="small" />
          </NFormItem>
        </NForm>

        <div v-if="parseResult" style="margin-top: 14px;">
          <NSpace align="center" style="margin-bottom: 8px;">
            <span style="font-size: 13px;">
              工具列表（已选 {{ selectedOps.size }} / {{ parseResult.tools.length }}）
            </span>
            <NTag v-if="parseResult.warnings.length" type="warning" size="small">
              {{ parseResult.warnings.length }} 条 warning
            </NTag>
          </NSpace>
          <NDataTable
            :columns="toolColumns"
            :data="parseResult.tools"
            :row-key="(row: ParseToolEntry) => row.operation_id"
            :checked-row-keys="Array.from(selectedOps)"
            @update:checked-row-keys="(keys) => (selectedOps = new Set(keys.map((k) => String(k))))"
            size="small"
            max-height="280"
          />
        </div>
        <div v-else-if="canImport" style="font-size: 12px; color:#888;">
          先点【导入】再次会显示工具列表，或先点这里
          <NButton size="tiny" @click="loadParsePreview">预览工具</NButton>
        </div>
      </div>
    </NSpace>

    <template #action>
      <NSpace justify="end">
        <NButton @click="emit('close')" :disabled="submitting">取消</NButton>
        <NButton
          type="primary"
          :loading="submitting"
          :disabled="!canImport"
          @click="doImport"
        >
          一键导入
        </NButton>
      </NSpace>
    </template>
  </NModal>
</template>
