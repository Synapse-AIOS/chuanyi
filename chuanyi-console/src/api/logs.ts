/**
 * /admin/logs API 包装。
 */
import { http } from "./client";

export interface LogEntry {
  id: number;
  trace_id: string;
  session_id: string;
  app_name: string;
  user_id: string | null;
  tool_name: string;
  semantic_mode: string;
  action_type: string | null;
  status: string;
  error_code: string | null;
  duration_ms: number;
  external_status: number | null;
  created_at: string;
}

export interface LogDetail extends LogEntry {
  arguments: Record<string, unknown>;
  action_payload: Record<string, unknown> | null;
  error_message: string | null;
  external_url: string | null;
  model_name: string | null;
  // v0.2.2 强化日志（trace 详情用）
  user_message?: string | null;
  assistant_reasoning?: string | null;
  tool_call_seq?: number;
}

export interface LogsQuery {
  app?: string;
  status?: "ok" | "error";
  tool?: string;
  user_id?: string;
  since?: string;
  until?: string;
  limit?: number;
  offset?: number;
}

export const LogsApi = {
  list: (q: LogsQuery = {}) =>
    http.get<LogEntry[]>("/admin/logs", { params: q }).then((r) => r.data),
  get: (id: number) => http.get<LogDetail>(`/admin/logs/${id}`).then((r) => r.data),
  byTrace: (traceId: string) =>
    http.get<LogDetail[]>(`/admin/logs/trace/${traceId}`).then((r) => r.data),
};
