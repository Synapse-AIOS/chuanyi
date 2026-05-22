<script setup lang="ts">
import { computed, ref } from "vue";
import type { FileUploadAction } from "@chuanyi/chat-ui-core";

const props = defineProps<{ action: FileUploadAction; disabled?: boolean }>();
const emit = defineEmits<{
  (
    e: "respond",
    payload: { promptId: string; uploaded: Array<{ name: string; size: number; url?: string }> },
  ): void;
}>();

const dragOver = ref(false);
const files = ref<File[]>([]);
const uploads = ref<Record<string, { progress: number; error?: string; url?: string }>>({});
const submitting = ref(false);
const submitted = ref(false);

const maxSizeMB = computed(() =>
  props.action.max_size_bytes ? Math.round(props.action.max_size_bytes / 1024 / 1024) : null,
);

function pickFiles(e: Event) {
  const input = e.target as HTMLInputElement;
  if (!input.files) return;
  addFiles(Array.from(input.files));
  input.value = "";
}

function onDrop(e: DragEvent) {
  e.preventDefault();
  dragOver.value = false;
  if (!e.dataTransfer?.files) return;
  addFiles(Array.from(e.dataTransfer.files));
}

function addFiles(list: File[]) {
  if (submitted.value || props.disabled) return;
  for (const f of list) {
    if (props.action.max_size_bytes && f.size > props.action.max_size_bytes) {
      alert(`文件 ${f.name} 超过限制 ${maxSizeMB.value}MB`);
      continue;
    }
    if (!props.action.multiple && files.value.length >= 1) {
      files.value = [];
    }
    if (props.action.max_files && files.value.length >= props.action.max_files) {
      alert(`最多 ${props.action.max_files} 个文件`);
      break;
    }
    files.value.push(f);
  }
}

function remove(idx: number) {
  files.value.splice(idx, 1);
}

async function uploadOne(f: File): Promise<{ url?: string; error?: string }> {
  const url = props.action.upload_url;
  const method = props.action.upload_method || "POST";
  const headers = props.action.upload_headers || {};

  // 用原生 XHR 拿 progress
  return new Promise((resolve) => {
    const xhr = new XMLHttpRequest();
    xhr.open(method, url);
    for (const [k, v] of Object.entries(headers)) {
      xhr.setRequestHeader(k, v);
    }
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) {
        uploads.value[f.name] = {
          ...(uploads.value[f.name] || { progress: 0 }),
          progress: Math.round((e.loaded / e.total) * 100),
        };
      }
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        // 业务方可能返回 JSON 含 url
        try {
          const body = JSON.parse(xhr.responseText);
          resolve({ url: body?.url || body?.location });
        } catch {
          resolve({ url: xhr.getResponseHeader("Location") || undefined });
        }
      } else {
        resolve({ error: `上传失败：${xhr.status}` });
      }
    };
    xhr.onerror = () => resolve({ error: "网络错误" });

    if (method === "PUT") {
      xhr.send(f);
    } else {
      const fd = new FormData();
      fd.append("file", f);
      xhr.send(fd);
    }
  });
}

async function submit() {
  if (submitting.value || submitted.value || !files.value.length) return;
  submitting.value = true;

  const results: Array<{ name: string; size: number; url?: string }> = [];
  for (const f of files.value) {
    uploads.value[f.name] = { progress: 0 };
    const res = await uploadOne(f);
    if (res.error) {
      uploads.value[f.name] = { progress: 100, error: res.error };
    } else {
      uploads.value[f.name] = { progress: 100, url: res.url };
    }
    results.push({ name: f.name, size: f.size, url: res.url });
  }

  submitting.value = false;
  submitted.value = true;
  emit("respond", { promptId: props.action.prompt_id, uploaded: results });
}
</script>

<template>
  <div class="cy-upload-card">
    <div v-if="action.title" class="cy-upload-title">{{ action.title }}</div>
    <div v-if="action.description" class="cy-upload-desc">{{ action.description }}</div>

    <label
      :class="['cy-upload-zone', { 'cy-drag-over': dragOver }]"
      @dragover.prevent="dragOver = true"
      @dragleave.prevent="dragOver = false"
      @drop="onDrop"
    >
      <input
        type="file"
        :accept="action.accept || ''"
        :multiple="action.multiple"
        hidden
        :disabled="submitted || disabled"
        @change="pickFiles"
      />
      <div class="cy-upload-icon">↑</div>
      <div class="cy-upload-cta">点击或拖拽文件到此处</div>
      <div class="cy-upload-hint">
        <span v-if="action.accept">类型：{{ action.accept }}</span>
        <span v-if="maxSizeMB"> · 单个 ≤ {{ maxSizeMB }}MB</span>
        <span v-if="action.multiple && action.max_files"> · 最多 {{ action.max_files }} 个</span>
      </div>
    </label>

    <ul v-if="files.length" class="cy-upload-list">
      <li v-for="(f, i) in files" :key="f.name + i" class="cy-upload-item">
        <span class="cy-upload-name">{{ f.name }}</span>
        <span class="cy-upload-size">{{ Math.round(f.size / 1024) }}KB</span>
        <span v-if="uploads[f.name]" class="cy-upload-progress">
          <span
            class="cy-upload-bar"
            :style="{ width: uploads[f.name].progress + '%' }"
          ></span>
        </span>
        <span v-if="uploads[f.name]?.error" class="cy-upload-error">
          {{ uploads[f.name].error }}
        </span>
        <button
          v-if="!submitted"
          type="button"
          class="cy-upload-remove"
          @click="remove(i)"
        >
          ✕
        </button>
      </li>
    </ul>

    <div class="cy-upload-actions">
      <button
        type="button"
        class="cy-btn cy-btn-confirm"
        :disabled="!files.length || submitting || submitted || disabled"
        @click="submit"
      >
        {{ submitted ? "已上传" : submitting ? "上传中…" : `上传 (${files.length})` }}
      </button>
    </div>
  </div>
</template>

<style>
.cy-upload-card {
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  background: var(--cy-bg, #ffffff);
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.cy-upload-title {
  font-weight: 600;
  font-size: 14px;
}
.cy-upload-desc {
  font-size: 12.5px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-upload-zone {
  border: 2px dashed var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-md, 8px);
  padding: 20px 16px;
  text-align: center;
  cursor: pointer;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 4px;
  transition: all 0.15s ease;
}
.cy-upload-zone:hover,
.cy-drag-over {
  border-color: var(--cy-primary, #2563eb);
  background: var(--cy-bg-secondary, #f9fafb);
}
.cy-upload-icon {
  font-size: 24px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-upload-cta {
  font-size: 13px;
  font-weight: 500;
  color: var(--cy-text, #1f2937);
}
.cy-upload-hint {
  font-size: 11.5px;
  color: var(--cy-text-muted, #6b7280);
}
.cy-upload-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.cy-upload-item {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 6px 8px;
  border: 1px solid var(--cy-border, #e5e7eb);
  border-radius: var(--cy-radius-sm, 4px);
  font-size: 12.5px;
}
.cy-upload-name {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.cy-upload-size {
  color: var(--cy-text-muted, #6b7280);
}
.cy-upload-progress {
  width: 80px;
  height: 4px;
  background: var(--cy-bg-secondary, #f3f4f6);
  border-radius: 2px;
  overflow: hidden;
}
.cy-upload-bar {
  display: block;
  height: 100%;
  background: var(--cy-primary, #2563eb);
  transition: width 0.2s ease;
}
.cy-upload-error {
  color: var(--cy-color-danger, #ef4444);
}
.cy-upload-remove {
  background: transparent;
  border: none;
  cursor: pointer;
  color: var(--cy-text-muted, #6b7280);
  font-size: 13px;
}
.cy-upload-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
