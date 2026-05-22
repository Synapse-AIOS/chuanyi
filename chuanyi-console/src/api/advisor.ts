import { http } from "./client";

export interface Suggestion {
  kind: string;
  severity: "info" | "warning" | "critical";
  target: string;
  title: string;
  rationale: string;
  suggested_action: string;
  metrics: Record<string, string | number>;
}

export interface AdvisorResponse {
  period: string;
  generated_at: string;
  suggestions: Suggestion[];
  summary: { critical: number; warning: number; info: number; total: number };
}

export const AdvisorApi = {
  suggestions: (params: { app?: string; period?: "7d" | "30d" } = {}) =>
    http
      .get<AdvisorResponse>("/admin/advisor/suggestions", { params })
      .then((r) => r.data),
};
