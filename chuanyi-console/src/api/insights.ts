/**
 * /admin/insights API 包装。
 */
import { http } from "./client";

export type Period = "24h" | "7d" | "30d";

export interface SummaryResponse {
  period: string;
  total_calls: number;
  error_calls: number;
  error_rate: number;
  avg_duration_ms: number;
  total_feedback: number;
  avg_rating: number | null;
  thumbs_up_rate: number | null;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  estimated_cost_cny: number;
}

export interface ToolStat {
  tool_name: string;
  semantic_mode: string;
  calls: number;
  errors: number;
  error_rate: number;
  avg_duration_ms: number;
}

export interface StatusStat {
  error_code: string;
  count: number;
}

export interface TimePoint {
  ts: string;
  calls: number;
  errors: number;
}

export const InsightsApi = {
  summary: (params: { app?: string; period?: Period } = {}) =>
    http.get<SummaryResponse>("/admin/insights/summary", { params }).then((r) => r.data),
  byTool: (params: { app?: string; period?: Period; limit?: number } = {}) =>
    http.get<ToolStat[]>("/admin/insights/by-tool", { params }).then((r) => r.data),
  byStatus: (params: { app?: string; period?: Period } = {}) =>
    http.get<StatusStat[]>("/admin/insights/by-status", { params }).then((r) => r.data),
  timeseries: (params: { app?: string; period?: Period; bucket?: "hour" | "day" } = {}) =>
    http.get<TimePoint[]>("/admin/insights/timeseries", { params }).then((r) => r.data),
};
