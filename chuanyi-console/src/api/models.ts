/**
 * /admin/models API 包装。
 *
 * 这是模型列表的单一 source of truth：
 *   - 模型管理页（/setup）调 list({status:'all'}) 看全部 + 操作
 *   - Playground / App 创建调 list({status:'active'}) 只看已激活
 *
 * 状态机：
 *   unconfigured  ← 还没测过/测过失败
 *   configured    ← 测试通过但运营还没激活
 *   active        ← is_active=true 且 last_test_status='ok'
 */
import { http } from "./client";

export type ModelStatus = "unconfigured" | "configured" | "active";

export interface ModelEntry {
  name: string;
  provider: string;
  model_id: string;
  base_url: string | null;
  api_key_env: string | null;
  description: string | null;

  // 状态机
  is_active: boolean;
  last_tested_at: string | null;
  last_test_status: "ok" | "failed" | null;
  last_test_error: string | null;

  // 派生
  status_label: ModelStatus;
  used_by_apps: string[];
}

export interface ModelTestResponse {
  ok: boolean;
  duration_ms: number;
  error_code?: string;
  error_message?: string;
}

type ListFilter = "all" | "active" | "configured";

export const ModelsApi = {
  /**
   * 列出模型。所有需要"模型选项"的页面都调这个。
   *   list({ status: 'active' }) → Playground / App 创建下拉
   *   list({ status: 'all' })    → 模型管理面板
   */
  list(opts: { status?: ListFilter } = {}): Promise<ModelEntry[]> {
    const status = opts.status || "all";
    return http
      .get<ModelEntry[]>(`/admin/models/list?status=${status}`)
      .then((r) => r.data);
  },

  // v0.3 删了 getActive：多激活语义下用 list({status:'active'}) 返所有

  /** 重测连接（同步更新 last_test_*）。 */
  test(name: string, timeoutSeconds = 30): Promise<ModelTestResponse> {
    return http
      .post<ModelTestResponse>(
        `/admin/models/${encodeURIComponent(name)}/test`,
        { timeout_seconds: timeoutSeconds },
        { timeout: 240_000 },
      )
      .then((r) => r.data);
  },

  /** 激活模型（必须 last_test_status='ok'）。 */
  activate(name: string): Promise<ModelEntry> {
    return http
      .post<ModelEntry>(`/admin/models/${encodeURIComponent(name)}/activate`)
      .then((r) => r.data);
  },

  /** 停用模型（不删，只是 is_active=false）。 */
  deactivate(name: string): Promise<ModelEntry> {
    return http
      .post<ModelEntry>(
        `/admin/models/${encodeURIComponent(name)}/deactivate`,
      )
      .then((r) => r.data);
  },

  /** 删除模型（有 App 引用会 409）。 */
  delete(name: string): Promise<void> {
    return http
      .delete(`/admin/models/${encodeURIComponent(name)}`)
      .then(() => undefined);
  },

  /** 同步本机 Ollama：返 diff（不写）。 */
  syncOllamaPreview(): Promise<SyncOllamaResponse> {
    return http
      .get<SyncOllamaResponse>("/admin/models/sync-ollama")
      .then((r) => r.data);
  },

  /** 应用同步：批量注册 / 删除。 */
  syncOllamaApply(req: SyncOllamaApplyRequest): Promise<SyncOllamaApplyResponse> {
    return http
      .post<SyncOllamaApplyResponse>("/admin/models/sync-ollama", req)
      .then((r) => r.data);
  },
};

// ─────────── Ollama 同步 ───────────

export type SyncOllamaItemKind = "synced" | "new" | "orphan" | "duplicate";

export interface SyncOllamaItem {
  tag: string | null;
  kind: SyncOllamaItemKind;
  suggested_name: string | null;
  db_rows: ModelEntry[];
}

export interface SyncOllamaResponse {
  ollama_running: boolean;
  ollama_base_url: string;
  items: SyncOllamaItem[];
  summary: { synced: number; new: number; orphan: number; duplicate: number };
}

export interface SyncOllamaApplyRequest {
  register_tags: string[];
  delete_names: string[];
}

export interface SyncOllamaApplyResponse {
  registered: string[];
  deleted: string[];
  skipped: { name: string; reason: string }[];
}
