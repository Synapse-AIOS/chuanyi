"""Interactive Action 生成器（Sprint 4.1.A）。

按 docs/v4/02-Action协议.md §5 + §06 实现。

Phase 4.1 三类：Confirm / Choice / Input
Phase 4.2 再加：Form / FileUpload

设计要点：
- prompt_id 由生成器生成（uuid），用作前端响应时的唯一标识
- body / confirm_template 支持 {{var}} 简单插值（参数已知）
- 生成时只生成 Action（不调外部 API）—— 由 ReAct loop 决定何时把响应回喂给 LLM
"""

from __future__ import annotations

import re
import uuid
from typing import Any

from chuanyi.observability import get_logger
from chuanyi.schemas.action import (
    ChoiceAction,
    ChoiceOption,
    ConfirmAction,
    FileUploadAction,
    FormAction,
    FormField,
    FormFieldOption,
    InputAction,
)
from chuanyi.schemas.tool import ToolMeta

logger = get_logger(__name__)


_INTERP_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}")


def _interp(template: str, scope: dict[str, Any]) -> str:
    """简单 {{var}} 插值。支持 dot.path（一层）。"""

    def _sub(match: re.Match[str]) -> str:
        path = match.group(1)
        if "." in path:
            head, tail = path.split(".", 1)
            obj = scope.get(head)
            if isinstance(obj, dict):
                return str(obj.get(tail, "") if obj.get(tail) is not None else "")
            return ""
        v = scope.get(path)
        return str(v) if v is not None else ""

    return _INTERP_RE.sub(_sub, template)


def _gen_prompt_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _gen_action_id() -> str:
    return f"act_{uuid.uuid4().hex[:12]}"


# ============================================================================
# Confirm
# ============================================================================


def generate_confirm(
    tool: ToolMeta,
    args: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> ConfirmAction:
    """从 tool.x-chuanyi-confirm 配置生成 ConfirmAction。

    confirm_required=True 才走这条路径；body 模板从 tool.executor_config.confirm 取。
    """
    cfg = (tool.executor_config or {}).get("confirm") or {}
    body_tpl = cfg.get("body") or f"确认执行 {tool.title or tool.operation_id}？"
    body = _interp(body_tpl, args)

    return ConfirmAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary,
        prompt_id=_gen_prompt_id("conf"),
        body=body,
        confirm_label=cfg.get("confirm_label", "确认"),
        cancel_label=cfg.get("cancel_label", "取消"),
        variant=cfg.get("variant", "default"),
        timeout_seconds=int(cfg.get("timeout_seconds", 300)),
        trace_id=trace_id,
    )


# ============================================================================
# Choice
# ============================================================================


def generate_choice(
    tool: ToolMeta,
    args: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> ChoiceAction:
    """从 tool.choice_options 生成 ChoiceAction。"""
    opts_def = tool.choice_options or []
    if not opts_def:
        raise ValueError(
            f"tool {tool.operation_id} 缺少 x-chuanyi-choice-options 配置"
        )

    options = [
        ChoiceOption(
            value=str(o.get("value")),
            label=str(o.get("label", o.get("value"))),
            description=o.get("description"),
            icon=o.get("icon"),
        )
        for o in opts_def
        if "value" in o
    ]

    cfg = (tool.executor_config or {}).get("choice") or {}
    body = _interp(cfg.get("body") or "请选择：", args)

    return ChoiceAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary,
        prompt_id=_gen_prompt_id("choice"),
        body=body,
        options=options,
        multi_select=bool(cfg.get("multi_select", False)),
        variant=cfg.get("variant", "buttons"),
        trace_id=trace_id,
    )


# ============================================================================
# Input
# ============================================================================


def generate_input(
    tool: ToolMeta,
    args: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> InputAction:
    """从 tool.executor_config.input 生成 InputAction。"""
    cfg = (tool.executor_config or {}).get("input") or {}
    body = _interp(cfg.get("body") or f"请输入 {tool.title or tool.operation_id}：", args)

    validation = None
    val_cfg = cfg.get("validation")
    if val_cfg:
        from chuanyi.schemas.action import InputValidation

        validation = InputValidation(**val_cfg)

    return InputAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary,
        prompt_id=_gen_prompt_id("input"),
        body=body,
        input_type=cfg.get("input_type", "text"),
        placeholder=cfg.get("placeholder"),
        default_value=cfg.get("default_value"),
        required=bool(cfg.get("required", False)),
        validation=validation,
        trace_id=trace_id,
    )


# ============================================================================
# Form
# ============================================================================


# v0.4.3：OpenAPI Pydantic 类型 → FormField 类型映射
_OPENAPI_TO_FORM_TYPE = {
    "string": "text",
    "integer": "number",
    "number": "number",
    "boolean": "checkbox",
}


def _derive_form_fields_from_request_body(tool: ToolMeta) -> list[dict[str, Any]] | None:
    """从 OpenAPI request_body schema 派生 form_fields。

    支持典型的 application/json + $ref 到 Pydantic 模型 → properties 转 form fields。
    用法：业务方 OpenAPI 端点声明 `x-cy-form-required: true` 但不写 `x-cy-form-fields` 时，
    ChuanYi 自动从 Pydantic 模型字段派生表单（避免业务方手写两遍）。
    """
    rb = tool.request_body or {}
    content = rb.get("content", {})
    schema = content.get("application/json", {}).get("schema", {})
    # schema 可能直接含 properties，也可能 $ref / allOf —— openapi_parser 已经 inline 了 $ref，
    # 但保险起见这里只处理已 inline 的对象。
    props: dict[str, Any] = schema.get("properties") or {}
    required_set = set(schema.get("required") or [])
    if not props:
        return None
    fields: list[dict[str, Any]] = []
    for name, prop in props.items():
        if not isinstance(prop, dict):
            continue
        oa_type = prop.get("type", "string")
        form_type = _OPENAPI_TO_FORM_TYPE.get(oa_type, "text")
        # enum 转 select
        if prop.get("enum"):
            form_type = "select"
        # 长 text（maxLength > 200 或字段名含 description / remark / note）转 textarea
        if oa_type == "string":
            ml = prop.get("maxLength", 0)
            long_name = any(k in name.lower() for k in ("desc", "remark", "note", "content"))
            if ml > 200 or (ml > 100 and long_name):
                form_type = "textarea"

        field: dict[str, Any] = {
            "name": name,
            "label": prop.get("title") or name,
            "type": form_type,
            "required": name in required_set,
        }
        if prop.get("description"):
            field["description"] = prop["description"]
        if prop.get("default") is not None:
            field["default_value"] = prop["default"]
        if prop.get("enum"):
            field["options"] = [{"value": str(v), "label": str(v)} for v in prop["enum"]]
        # validation
        validation: dict[str, Any] = {}
        if prop.get("minLength") is not None:
            validation["min"] = prop["minLength"]
        if prop.get("maxLength") is not None:
            validation["max_length"] = prop["maxLength"]
        if prop.get("minimum") is not None:
            validation["min"] = prop["minimum"]
        if prop.get("maximum") is not None:
            validation["max"] = prop["maximum"]
        if prop.get("pattern"):
            validation["pattern"] = prop["pattern"]
        if validation:
            field["validation"] = validation
        fields.append(field)
    return fields if fields else None


def generate_form(
    tool: ToolMeta,
    args: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> FormAction:
    """从 tool.form_fields 生成 FormAction。

    form_fields[].options 转成 FormFieldOption；validation 透传。

    v0.4.3：当 form_fields 缺失但 form_required=True 时，自动从 OpenAPI request_body
    schema 派生 fields，避免业务方手写两遍字段。
    """
    fields_def = tool.form_fields
    if not fields_def:
        fields_def = _derive_form_fields_from_request_body(tool)
        if not fields_def:
            raise ValueError(
                f"tool {tool.operation_id} 缺少 form_fields 配置且无法从 request_body 派生"
            )

    fields: list[FormField] = []
    for f in fields_def:
        opts = None
        if f.get("options"):
            opts = [
                FormFieldOption(
                    value=str(o.get("value")),
                    label=str(o.get("label", o.get("value"))),
                )
                for o in f["options"]
                if "value" in o
            ]

        validation = None
        if f.get("validation"):
            from chuanyi.schemas.action import InputValidation

            validation = InputValidation(**f["validation"])

        fields.append(
            FormField(
                name=str(f["name"]),
                label=str(f.get("label") or f["name"]),
                type=f.get("type", "text"),
                required=bool(f.get("required", False)),
                default_value=f.get("default_value"),
                placeholder=f.get("placeholder"),
                description=f.get("description"),
                options=opts,
                validation=validation,
            )
        )

    cfg = (tool.executor_config or {}).get("form") or {}
    description = _interp(cfg.get("description") or tool.description or "", args)

    return FormAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary,
        prompt_id=_gen_prompt_id("form"),
        description=description or None,
        fields=fields,
        submit_label=cfg.get("submit_label", "提交"),
        cancel_label=cfg.get("cancel_label", "取消"),
        layout=cfg.get("layout", "vertical"),
        trace_id=trace_id,
    )


# ============================================================================
# File Upload
# ============================================================================


def generate_file_upload(
    tool: ToolMeta,
    args: dict[str, Any],
    *,
    trace_id: str | None = None,
) -> FileUploadAction:
    """从 tool.upload_config 生成 FileUploadAction。

    关键：upload_url 直接给前端，前端把文件 PUT/POST 到业务系统（不走 ChuanYi 中转）。
    """
    cfg = tool.upload_config or {}
    upload_url = cfg.get("upload_url") or cfg.get("url")
    if not upload_url:
        # 兜底：用 base_url + path
        upload_url = f"{tool.base_url.rstrip('/')}{tool.path}"

    return FileUploadAction(
        id=_gen_action_id(),
        title=tool.title or tool.summary,
        prompt_id=_gen_prompt_id("upload"),
        description=cfg.get("description") or tool.description,
        accept=cfg.get("accept"),
        multiple=bool(cfg.get("multiple", False)),
        max_size_bytes=cfg.get("max_size_bytes"),
        max_files=cfg.get("max_files"),
        upload_url=_interp(str(upload_url), args),
        upload_method=cfg.get("upload_method", "POST"),
        upload_headers=cfg.get("upload_headers"),
        trace_id=trace_id,
    )


__all__ = [
    "generate_choice",
    "generate_confirm",
    "generate_file_upload",
    "generate_form",
    "generate_input",
]
