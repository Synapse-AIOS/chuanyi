/**
 * Prompts 管理 API（test_prompts CRUD + AI 辅助 + 从日志归纳）。
 */
import { http } from "./client";

export interface PromptItem {
  text: string;
  source: "human_authored" | "ai_generated" | "ai_generated_then_edited" | "from_logs";
  created_at?: string | null;
  edited_by?: string | null;
}

export interface PromptDraft {
  text: string;
  source: string;
  needs_review: boolean;
}

export interface SuggestResponse {
  tool_id: number;
  operation_id: string;
  drafts: PromptDraft[];
  note: string;
}

export const PromptsApi = {
  /** AI 基于 schema 生成草稿（必须人工审核改过才能保存）。 */
  suggest(toolId: number, n = 10): Promise<SuggestResponse> {
    return http
      .post<SuggestResponse>(
        `/admin/tools/${toolId}/suggest-prompts`,
        { n },
        { timeout: 60_000 },
      )
      .then((r) => r.data);
  },

  /** 从近 N 天 tool_calls.user_message 反向归纳。 */
  fromLogs(toolId: number, days = 30, n = 10): Promise<SuggestResponse> {
    return http
      .post<SuggestResponse>(
        `/admin/tools/${toolId}/from-logs`,
        { days, n },
        { timeout: 90_000 },
      )
      .then((r) => r.data);
  },

  /** 保存编辑后的 prompts。 */
  save(toolId: number, prompts: PromptItem[]): Promise<{ saved_count: number; by_source: Record<string, number> }> {
    return http
      .put(`/admin/tools/${toolId}/test-prompts`, { prompts })
      .then((r) => r.data);
  },
};
