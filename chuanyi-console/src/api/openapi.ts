/**
 * /admin/openapi API 包装。
 */
import { http } from "./client";

export interface ParseToolEntry {
  operation_id: string;
  method: string;
  path: string;
  summary: string | null;
  description: string | null;
  semantic_mode: string;
  title: string | null;
  render: string | null;
  chart_type: string | null;
  open_in: string | null;
  ignored: boolean;
  parse_warnings: string[];
}

export interface ParseWarning {
  level: string;
  message: string;
  operation_id?: string | null;
  field_path?: string | null;
}

export interface ParseResponse {
  info: Record<string, unknown>;
  servers: string[];
  tools: ParseToolEntry[];
  warnings: ParseWarning[];
  errors: ParseWarning[];
  raw_content_sha256: string;
  raw_content: string;
}

export interface ParseRequest {
  source_type: "openapi_url" | "openapi_file" | "openapi_inline";
  source_url?: string;
  source_path?: string;
  content?: string;
  timeout_seconds?: number;
}

export interface ImportRequest {
  app_name: string;
  toolset_name: string;
  raw_content: string;
  source_type: "openapi_url" | "openapi_file" | "openapi_inline";
  source_url?: string;
  source_path?: string;
  base_url: string;
  auth_config?: Record<string, unknown>;
  identity_passthrough?: Record<string, string>;
  timeout_seconds?: number;
  selected_operations?: string[];
  operation_overrides?: Record<string, Record<string, unknown>>;
}

export interface ImportResponse {
  toolset_id: number;
  imported_count: number;
  skipped_count: number;
  errors: string[];
}

export const OpenApiAdminApi = {
  parse: (req: ParseRequest) =>
    http.post<ParseResponse>("/admin/openapi/parse", req).then((r) => r.data),
  import: (req: ImportRequest) =>
    http.post<ImportResponse>("/admin/openapi/import", req).then((r) => r.data),
};
