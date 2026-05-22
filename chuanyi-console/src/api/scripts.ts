import { http } from "./client";

export interface ScriptVersionEntry {
  id: number;
  version: number;
  note: string | null;
  chuanyi_meta: Record<string, string>;
  created_by: string | null;
  created_at: string;
}

export interface ScriptEntry {
  id: number;
  name: string;
  description: string | null;
  enabled: boolean;
  active_version: number | null;
  timeout_seconds: number;
  versions_count: number;
  latest_version: number | null;
  updated_at: string;
}

export interface ScriptDetail extends ScriptEntry {
  versions: ScriptVersionEntry[];
}

export interface VersionContent {
  id: number;
  version: number;
  content: string;
  chuanyi_meta: Record<string, string>;
  note: string | null;
  created_at: string;
}

export const ScriptsApi = {
  list: () => http.get<ScriptEntry[]>("/admin/scripts").then((r) => r.data),
  get: (id: number) => http.get<ScriptDetail>(`/admin/scripts/${id}`).then((r) => r.data),
  getVersion: (id: number, version: number) =>
    http.get<VersionContent>(`/admin/scripts/${id}/versions/${version}`).then((r) => r.data),
  create: (payload: { name: string; description?: string; timeout_seconds?: number; content: string; note?: string }) =>
    http.post<ScriptDetail>("/admin/scripts", payload).then((r) => r.data),
  addVersion: (id: number, payload: { content: string; note?: string; set_active?: boolean }) =>
    http.post<ScriptDetail>(`/admin/scripts/${id}/versions`, payload).then((r) => r.data),
  activate: (id: number, version: number) =>
    http.patch<ScriptDetail>(`/admin/scripts/${id}/active`, { version }).then((r) => r.data),
  test: (id: number, payload: { args?: Record<string, unknown>; user_context?: Record<string, unknown> }) =>
    http.post<{ ok: boolean; version: number; action?: unknown; error_code?: string; error_message?: string }>(
      `/admin/scripts/${id}/test`, payload,
    ).then((r) => r.data),
  remove: (id: number) => http.delete(`/admin/scripts/${id}`),
};
