"""Action 协议（Pydantic）。

按 docs/v4/02-Action协议.md 完整实现 4 大类 16 小类。
与前端 chuanyi-chat-ui/packages/core/src/types/action.ts 严格对齐。

Phase 1.2: Navigation（Link / Embed）首发实现
Phase 2: Render（Chart / Table / Card / Text / Code / Json）
Phase 4: Interactive（5 种）+ Workflow（3 种）
"""

from __future__ import annotations

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field

# ============================================================================
# 基类
# ============================================================================

ActionCategory = Literal["navigation", "render", "interactive", "workflow"]


class BaseAction(BaseModel):
    """所有 Action 的共同字段。"""

    model_config = ConfigDict(populate_by_name=True)

    type: ActionCategory
    subtype: str
    id: str
    title: str | None = None
    trace_id: str | None = None


# ============================================================================
# Navigation（导航类）
# ============================================================================


class LinkAction(BaseAction):
    """Link：跳转到外部页面。"""

    type: Literal["navigation"] = "navigation"
    subtype: Literal["link"] = "link"
    url: str
    method: Literal["GET", "POST"] | None = "GET"
    description: str | None = None
    open_in: Literal["new_tab", "same_tab", "iframe_main"] | None = "new_tab"
    external: bool = False


class EmbedAction(BaseAction):
    """Embed：把外部页面嵌入主区域 iframe。"""

    type: Literal["navigation"] = "navigation"
    subtype: Literal["embed"] = "embed"
    url: str
    height: str | None = "100%"
    sandbox: list[str] | None = None
    fallback_link: LinkAction | None = None


# ============================================================================
# Render（渲染类）
# ============================================================================

ChartType = Literal["pie", "bar", "line", "area", "scatter", "donut", "heatmap"]


class ViewMoreLink(BaseModel):
    """v0.4：列表/图表数据被 LIMIT 截断时，给一个跳业务页查看完整结果的链接。

    设计要点（避免 chat 里塞千万数据）：
    - chat 里只显示前 N 条预览
    - 业务页用现成的分页/排序/导出
    - 链接回填的是查询条件，不是结果数据（数据始终最新）
    """

    label: str
    url: str
    target: Literal["_blank", "_self"] = "_blank"


class ChartAction(BaseAction):
    type: Literal["render"] = "render"
    subtype: Literal["chart"] = "chart"
    chart_type: ChartType
    config: dict[str, Any]
    summary: str | None = None
    data_source: dict[str, Any] | None = None
    view_more: ViewMoreLink | None = None


class TableColumn(BaseModel):
    key: str
    label: str
    width: int | str | None = None
    align: Literal["left", "center", "right"] | None = None
    type: str | None = None
    sortable: bool | None = None


class TablePagination(BaseModel):
    page: int = 1
    page_size: int = 20
    total: int = 0


class TableConfig(BaseModel):
    columns: list[TableColumn]
    rows: list[dict[str, Any]]
    pagination: TablePagination | None = None
    sortable: bool | None = None
    filterable: bool | None = None


class TableAction(BaseAction):
    type: Literal["render"] = "render"
    subtype: Literal["table"] = "table"
    config: TableConfig
    summary: str | None = None
    data_source: dict[str, Any] | None = None
    view_more: ViewMoreLink | None = None


class CardAction(BaseAction):
    type: Literal["render"] = "render"
    subtype: Literal["card"] = "card"
    variant: Literal["metric", "kv", "gauge"] = "metric"
    config: dict[str, Any]


class TextAction(BaseAction):
    type: Literal["render"] = "render"
    subtype: Literal["text"] = "text"
    format: Literal["plain", "markdown"] = "markdown"
    content: str
    variant: Literal["default", "info", "warning", "success", "error"] | None = "default"


class CodeAction(BaseAction):
    type: Literal["render"] = "render"
    subtype: Literal["code"] = "code"
    language: str
    content: str
    filename: str | None = None
    copyable: bool = True


class JsonAction(BaseAction):
    type: Literal["render"] = "render"
    subtype: Literal["json"] = "json"
    content: Any
    collapsible: bool = True


# ============================================================================
# Interactive（交互类）
# ============================================================================


class DetailRow(BaseModel):
    key: str
    value: Any


class ConfirmAction(BaseAction):
    type: Literal["interactive"] = "interactive"
    subtype: Literal["confirm"] = "confirm"
    prompt_id: str
    body: str
    confirm_label: str | None = "确认"
    cancel_label: str | None = "取消"
    variant: Literal["default", "warning", "danger"] | None = "default"
    details: list[DetailRow] | None = None
    timeout_seconds: int = 300


class ChoiceOption(BaseModel):
    value: str
    label: str
    description: str | None = None
    icon: str | None = None


class ChoiceAction(BaseAction):
    type: Literal["interactive"] = "interactive"
    subtype: Literal["choice"] = "choice"
    prompt_id: str
    body: str | None = None
    multi_select: bool = False
    options: list[ChoiceOption]
    variant: Literal["buttons", "radio", "checkbox", "select"] = "buttons"


class InputValidation(BaseModel):
    pattern: str | None = None
    min: int | float | None = None
    max: int | float | None = None
    max_length: int | None = None


class InputAction(BaseAction):
    type: Literal["interactive"] = "interactive"
    subtype: Literal["input"] = "input"
    prompt_id: str
    body: str | None = None
    input_type: Literal[
        "text", "textarea", "number", "email", "tel", "date", "datetime"
    ] = "text"
    placeholder: str | None = None
    default_value: str | int | float | None = None
    required: bool = False
    validation: InputValidation | None = None


class FormFieldOption(BaseModel):
    value: str
    label: str


class FormField(BaseModel):
    name: str
    label: str
    type: Literal[
        "text", "textarea", "number", "select", "multiselect", "date", "checkbox", "radio"
    ]
    required: bool = False
    default_value: Any | None = None
    placeholder: str | None = None
    description: str | None = None
    options: list[FormFieldOption] | None = None
    validation: InputValidation | None = None


class FormAction(BaseAction):
    type: Literal["interactive"] = "interactive"
    subtype: Literal["form"] = "form"
    prompt_id: str
    description: str | None = None
    fields: list[FormField]
    submit_label: str | None = "提交"
    cancel_label: str | None = "取消"
    layout: Literal["vertical", "horizontal", "grid"] = "vertical"


class FileUploadAction(BaseAction):
    type: Literal["interactive"] = "interactive"
    subtype: Literal["file_upload"] = "file_upload"
    prompt_id: str
    description: str | None = None
    accept: str | None = None
    multiple: bool = False
    max_size_bytes: int | None = None
    max_files: int | None = None
    upload_url: str
    upload_method: Literal["POST", "PUT"] = "POST"
    upload_headers: dict[str, str] | None = None


# ============================================================================
# Workflow（工作流类）
# ============================================================================


class PlanStep(BaseModel):
    index: int
    title: str
    description: str | None = None
    status: Literal["pending", "running", "completed", "failed", "skipped"] = "pending"
    tool_name: str | None = None
    details: dict[str, Any] | None = None


class PlanAction(BaseAction):
    type: Literal["workflow"] = "workflow"
    subtype: Literal["plan"] = "plan"
    steps: list[PlanStep]
    current_step: int | None = None
    status: Literal["draft", "running", "completed", "failed"] = "draft"
    needs_confirmation: bool = False


class ProgressData(BaseModel):
    current: int
    total: int
    label: str | None = None


class ProgressAction(BaseAction):
    type: Literal["workflow"] = "workflow"
    subtype: Literal["progress"] = "progress"
    status: Literal["running", "completed", "failed"]
    progress: ProgressData
    message: str | None = None
    eta_seconds: int | None = None


class ReceiptDetail(BaseModel):
    step: str | None = None
    status: Literal["ok", "error"]
    message: str


class ReceiptArtifact(BaseModel):
    type: Literal["download", "link", "preview"]
    title: str
    url: str
    size_bytes: int | None = None
    expires_at: str | None = None


class ReceiptAction(BaseAction):
    type: Literal["workflow"] = "workflow"
    subtype: Literal["receipt"] = "receipt"
    status: Literal["success", "partial_success", "failed"]
    summary: str
    details: list[ReceiptDetail] | None = None
    artifacts: list[ReceiptArtifact] | None = None
    duration_ms: int | None = None


# ============================================================================
# 联合类型
# ============================================================================

Action = Annotated[
    LinkAction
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
    | ReceiptAction,
    Field(discriminator=None),  # Pydantic 会按 type+subtype 自动匹配
]
