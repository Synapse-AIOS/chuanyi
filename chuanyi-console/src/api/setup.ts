/**
 * /admin/setup API 包装。
 */
import { http } from "./client";

export interface ModelCatalogEntry {
  name: string;
  provider: string;
  model_id: string;
  base_url: string;
  api_key_env: string;
  description: string;
  cost_hint: string;
  region: "cn" | "global" | "local";
  register_url: string;
  is_local?: boolean;
  size_gb?: number;
  min_ram_gb?: number;
  chinese?: number;
  tool_calls?: boolean;
}

export interface CategoryEntry {
  id: string;
  label: string;
  icon: string;
  description: string;
  models: ModelCatalogEntry[];
}

export interface ProbeResponse {
  os: string;
  arch: string;
  is_apple_silicon: boolean;
  ram_gb: number;
  vram_gb: number;
  gpu_kind: string;
  has_ollama: boolean;
  ollama_models: string[];
  can_reach_cn: boolean;
  can_reach_global: boolean;
  configured_api_keys: string[];
  current_app_model: string | null;
}

export interface TestConnectionRequest {
  provider: string;
  model_id: string;
  base_url?: string;
  api_key?: string;
  timeout_seconds?: number;
}

export interface TestConnectionResponse {
  ok: boolean;
  duration_ms: number;
  sample_reply?: string;
  error_code?: string;
  error_message?: string;
}

export interface ApplyRequest {
  model_name: string;
  provider: string;
  model_id: string;
  base_url?: string;
  api_key_env?: string;
  api_key_value?: string;
  description?: string;
  capabilities?: Record<string, unknown>;
  switch_app?: string;
}

export interface ApplyResponse {
  ok: boolean;
  written_env: boolean;
  model_id_in_db: number | null;
  switched_app: string | null;
}

export const SetupApi = {
  catalog: () =>
    http
      .get<{ categories: CategoryEntry[] }>("/admin/setup/catalog")
      .then((r) => r.data),
  probe: () =>
    http.get<ProbeResponse>("/admin/setup/probe").then((r) => r.data),
  testConnection: (req: TestConnectionRequest) =>
    // 单独长超时：本地模型 cold start + CPU 推理可能极慢
    http
      .post<TestConnectionResponse>("/admin/setup/test-connection", req, {
        timeout: 240_000, // 4 分钟
      })
      .then((r) => r.data),
  apply: (req: ApplyRequest) =>
    http.post<ApplyResponse>("/admin/setup/apply", req).then((r) => r.data),
};
