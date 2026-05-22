/**
 * Action 类型定义（与后端 chuanyi/schemas/action.py 对齐）
 *
 * 详见 docs/v4/02-Action协议.md
 *
 * Phase 1.2：Navigation（Link / Embed）
 * Phase 2：Render（Chart / Table / Card / Text / Code / Json）
 * Phase 4：Interactive + Workflow
 */

export type ActionCategory = "navigation" | "render" | "interactive" | "workflow";

export interface BaseAction {
  type: ActionCategory;
  subtype: string;
  id: string;
  title?: string;
  trace_id?: string;
}

// ======================== Navigation ========================
export interface LinkAction extends BaseAction {
  type: "navigation";
  subtype: "link";
  url: string;
  method?: "GET" | "POST";
  description?: string;
  open_in?: "new_tab" | "same_tab" | "iframe_main";
}

export interface EmbedAction extends BaseAction {
  type: "navigation";
  subtype: "embed";
  url: string;
  height?: string;
  sandbox?: string[];
  fallback_link?: LinkAction;
}

// ======================== Render（Phase 2） ========================
export type ChartType = "pie" | "bar" | "line" | "area" | "scatter" | "donut" | "heatmap";

export interface ChartAction extends BaseAction {
  type: "render";
  subtype: "chart";
  chart_type: ChartType;
  config: Record<string, unknown>;
  summary?: string;
  data_source?: { api: string; params: Record<string, unknown>; timestamp: string };
}

export interface TableAction extends BaseAction {
  type: "render";
  subtype: "table";
  config: {
    columns: Array<{ key: string; label: string; width?: number | string; align?: string; type?: string }>;
    rows: Record<string, unknown>[];
    pagination?: { page: number; page_size: number; total: number };
  };
  summary?: string;
}

export interface CardAction extends BaseAction {
  type: "render";
  subtype: "card";
  variant: "metric" | "kv" | "gauge";
  config: Record<string, unknown>;
}

export interface TextAction extends BaseAction {
  type: "render";
  subtype: "text";
  format: "plain" | "markdown";
  content: string;
  variant?: "default" | "info" | "warning" | "success" | "error";
}

export interface CodeAction extends BaseAction {
  type: "render";
  subtype: "code";
  language: string;
  content: string;
  filename?: string;
  copyable?: boolean;
}

export interface JsonAction extends BaseAction {
  type: "render";
  subtype: "json";
  content: unknown;
  collapsible?: boolean;
}

// ======================== Interactive（Phase 4） ========================
export interface ConfirmAction extends BaseAction {
  type: "interactive";
  subtype: "confirm";
  prompt_id: string;
  body: string;
  confirm_label?: string;
  cancel_label?: string;
  variant?: "default" | "warning" | "danger";
  details?: Array<{ key: string; value: unknown }>;
  timeout_seconds?: number;
}

export interface ChoiceAction extends BaseAction {
  type: "interactive";
  subtype: "choice";
  prompt_id: string;
  body?: string;
  multi_select?: boolean;
  options: Array<{ value: string; label: string; description?: string; icon?: string }>;
  variant?: "buttons" | "radio" | "checkbox" | "select";
}

export interface InputAction extends BaseAction {
  type: "interactive";
  subtype: "input";
  prompt_id: string;
  body?: string;
  input_type: "text" | "textarea" | "number" | "email" | "tel" | "date" | "datetime";
  placeholder?: string;
  default_value?: string | number;
  required?: boolean;
}

export interface FormAction extends BaseAction {
  type: "interactive";
  subtype: "form";
  prompt_id: string;
  description?: string;
  fields: Array<{
    name: string;
    label: string;
    type: string;
    required?: boolean;
    options?: Array<{ value: string; label: string }>;
  }>;
  submit_label?: string;
  layout?: "vertical" | "horizontal" | "grid";
}

export interface FileUploadAction extends BaseAction {
  type: "interactive";
  subtype: "file_upload";
  prompt_id: string;
  description?: string;
  accept?: string;
  multiple?: boolean;
  max_size_bytes?: number;
  upload_url: string;
  upload_method?: "POST" | "PUT";
  upload_headers?: Record<string, string>;
}

// ======================== Workflow（Phase 4） ========================
export interface PlanAction extends BaseAction {
  type: "workflow";
  subtype: "plan";
  steps: Array<{
    index: number;
    title: string;
    description?: string;
    status: "pending" | "running" | "completed" | "failed" | "skipped";
    tool_name?: string;
  }>;
  current_step?: number;
  status: "draft" | "running" | "completed" | "failed";
  needs_confirmation?: boolean;
}

export interface ProgressAction extends BaseAction {
  type: "workflow";
  subtype: "progress";
  status: "running" | "completed" | "failed";
  progress: { current: number; total: number; label?: string };
  message?: string;
  eta_seconds?: number;
}

export interface ReceiptAction extends BaseAction {
  type: "workflow";
  subtype: "receipt";
  status: "success" | "partial_success" | "failed";
  summary: string;
  details?: Array<{ step?: string; status: "ok" | "error"; message: string }>;
  artifacts?: Array<{
    type: "download" | "link" | "preview";
    title: string;
    url: string;
    size_bytes?: number;
    expires_at?: string;
  }>;
  duration_ms?: number;
}

// ======================== 联合类型 ========================
export type Action =
  | LinkAction
  | EmbedAction
  | ChartAction
  | TableAction
  | CardAction
  | TextAction
  | CodeAction
  | JsonAction
  | ConfirmAction
  | ChoiceAction
  | InputAction
  | FormAction
  | FileUploadAction
  | PlanAction
  | ProgressAction
  | ReceiptAction;
