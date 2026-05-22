/**
 * /admin/apps API 包装。
 */
import { http } from "./client";

export interface ToolsetSummary {
  id: number;
  name: string;
  source_type: string;
  base_url: string;
  refresh_status: string;
  last_refreshed_at: string | null;
  tools_count: number;
  is_active: boolean;
}

export interface ToolListItem {
  id: number;
  operation_id: string;
  method: string;
  path: string;
  summary: string | null;
  semantic_mode: string;
  ignored: boolean;
  is_active: boolean;
  inactive_reason: string | null;
}

export interface AppDetail {
  name: string;
  description: string | null;
  model_name: string;
  system_prompt: string | null;
  fallback_chain: string[];
  session_config: Record<string, unknown>;
  toolsets: ToolsetSummary[];
}

export interface AppCreatePayload {
  name: string;
  description?: string;
  model_name: string;
  system_prompt?: string;
  fallback_chain?: string[];
  session_config?: Record<string, unknown>;
}

export const AppsApi = {
  list: () => http.get<AppDetail[]>("/admin/apps").then((r) => r.data),
  get: (name: string) => http.get<AppDetail>(`/admin/apps/${name}`).then((r) => r.data),
  create: (payload: AppCreatePayload) =>
    http.post<AppDetail>("/admin/apps", payload).then((r) => r.data),
  update: (name: string, payload: Partial<AppCreatePayload>) =>
    http.patch<AppDetail>(`/admin/apps/${name}`, payload).then((r) => r.data),
  remove: (name: string) => http.delete(`/admin/apps/${name}`),

  // 工具集 / 工具粒度的激活停用开关（v0.3）
  listToolsetTools: (appName: string, toolsetId: number) =>
    http
      .get<ToolListItem[]>(`/admin/apps/${appName}/toolsets/${toolsetId}/tools`)
      .then((r) => r.data),

  setToolsetActive: (appName: string, toolsetId: number, isActive: boolean) =>
    http
      .patch<{ toolset_id: number; is_active: boolean }>(
        `/admin/apps/${appName}/toolsets/${toolsetId}/active`,
        { is_active: isActive },
      )
      .then((r) => r.data),

  setToolActive: (
    appName: string,
    toolsetId: number,
    toolId: number,
    isActive: boolean,
    reason?: string,
  ) =>
    http
      .patch<{
        tool_id: number;
        operation_id: string;
        is_active: boolean;
        inactive_reason: string | null;
      }>(
        `/admin/apps/${appName}/toolsets/${toolsetId}/tools/${toolId}/active`,
        { is_active: isActive, inactive_reason: reason ?? null },
      )
      .then((r) => r.data),
};
