"""Tool 与 ToolCall schema。

按 docs/v4/03-Tool协议.md 实现。

- ToolMeta: ChuanYi 内部完整 Tool 元数据（含 sql_template、auth 等敏感字段）
- ToolPublic: 给 LLM 看的最小子集（仅 name + description + parameters）
- ToolCall: LLM 输出的工具调用
- Parameter: 参数定义
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

# ============================================================================
# 模式
# ============================================================================

SemanticMode = Literal["link", "inline", "tool"]


# ============================================================================
# Parameter（来自 OpenAPI parameters[]）
# ============================================================================


class Parameter(BaseModel):
    """工具参数定义。"""

    name: str
    in_: Literal["query", "path", "header", "cookie", "body"] = Field(
        default="query",
        alias="in",
    )
    required: bool = False
    description: str | None = None
    schema_: dict[str, Any] = Field(default_factory=dict, alias="schema")

    model_config = {"populate_by_name": True}


# ============================================================================
# Tool 元数据
# ============================================================================


class ToolMeta(BaseModel):
    """ChuanYi 内部使用的完整工具元数据。

    永远不暴露给 LLM。
    """

    operation_id: str
    method: str
    path: str
    summary: str | None = None
    description: str | None = None
    parameters: list[Parameter] = Field(default_factory=list)
    request_body: dict[str, Any] | None = None

    # x-chuanyi-* 扩展
    semantic_mode: SemanticMode = "link"
    link_template: str | None = None
    title: str | None = None
    render: str | None = None
    chart_type: str | None = None
    chart_mapping: dict[str, Any] | None = None
    summary_path: str | None = None
    executor: str | None = None
    executor_config: dict[str, Any] | None = None
    cre_enabled: bool = False
    external: bool = False
    open_in: str | None = None
    ignored: bool = False
    allow_delete: bool = False
    inline_fallback: str | None = None

    # Phase 4 字段（Sprint 4.1+ 用）
    confirm_required: bool = False
    form_fields: list[dict[str, Any]] | None = None
    # v0.4.3：业务方在 OpenAPI 声明 `x-cy-form-required: true` 但没显式给 form_fields 时，
    # ChuanYi 会自动从 request_body schema 派生 form_fields（避免 LLM 编造空 body）。
    form_required: bool = False
    choice_options: list[dict[str, Any]] | None = None
    upload_config: dict[str, Any] | None = None

    # 关联到 toolset 的运行时信息
    toolset_name: str
    app_name: str
    base_url: str
    auth_config: dict[str, Any] = Field(default_factory=dict)
    identity_passthrough: dict[str, str] = Field(default_factory=dict)
    timeout_seconds: int = 10

    # 解析时的警告
    parse_warnings: list[str] = Field(default_factory=list)

    # v0.2.1：测试提示语
    # 每条形如 {"text": "...", "source": "human_authored|ai_generated|..."}
    # 兼容旧版 list[str]：tool_store 加载时会转成 dict 形式
    test_prompts: list[dict[str, Any]] = Field(default_factory=list)


# ============================================================================
# Tool Public（朝 LLM 暴露）
# ============================================================================


class ToolPublic(BaseModel):
    """暴露给 LLM 的工具描述。

    严格控制字段：永远不含 sql_template、auth、identity_passthrough 等敏感信息。
    转成 OpenAI Function Calling 格式时只用这三个字段。
    """

    name: str = Field(description="operation_id")
    description: str
    parameters: dict[str, Any] = Field(description="JSON Schema")

    @classmethod
    def from_meta(cls, meta: ToolMeta) -> ToolPublic:
        """从内部 ToolMeta 转成 LLM 可见的 ToolPublic。

        参数 schema 转换成 OpenAI Function Calling 格式（合并所有 parameters
        为一个 object schema）。
        """
        # 把 parameters[] 合并成一个 object schema
        properties: dict[str, Any] = {}
        required: list[str] = []
        for param in meta.parameters:
            properties[param.name] = {
                **(param.schema_ or {}),
                "description": param.description or param.schema_.get("description", ""),
            }
            if param.required:
                required.append(param.name)

        # request_body 也合并进来（POST/PUT/PATCH 时）
        if meta.request_body:
            content = meta.request_body.get("content", {})
            json_schema = content.get("application/json", {}).get("schema", {})
            if isinstance(json_schema, dict) and "properties" in json_schema:
                properties.update(json_schema["properties"])
                required.extend(json_schema.get("required", []))

        # 注入 test_prompts 当 few-shot examples
        # 实测：让 LLM 看到"什么样的话用这个工具"比纯描述提升 +20pp 命中率
        base_desc = meta.description or meta.summary or ""
        if meta.test_prompts:
            # 兼容 list[str] 和 list[dict] 两种格式
            texts = []
            for p in meta.test_prompts[:5]:
                if isinstance(p, str):
                    texts.append(p)
                elif isinstance(p, dict) and p.get("text"):
                    texts.append(p["text"])
            examples = "\n".join(f"  - {t}" for t in texts)
            description = (
                f"{base_desc}\n\n用户提问示例（看到类似话用这个工具）：\n{examples}"
            )
        else:
            description = base_desc

        return cls(
            name=meta.operation_id,
            description=description,
            parameters={
                "type": "object",
                "properties": properties,
                "required": list(set(required)),
            },
        )

    def to_openai_format(self) -> dict[str, Any]:
        """转成 OpenAI Function Calling 请求里的 tools[] 元素。"""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def to_anthropic_format(self) -> dict[str, Any]:
        """转成 Anthropic Messages API 的 tools[] 元素。"""
        return {
            "name": self.name,
            "description": self.description,
            "input_schema": self.parameters,
        }

    def to_gemini_format(self) -> dict[str, Any]:
        """转成 Gemini functionDeclarations 的元素。

        Gemini 不支持 JSON Schema 的 additionalProperties / format 等高级关键词，
        这里仅传递它支持的核心字段。
        """
        params = self.parameters or {"type": "object", "properties": {}}
        gemini_params: dict[str, Any] = {
            "type": params.get("type", "object").upper(),
        }
        if "properties" in params:
            gemini_params["properties"] = {
                k: _gemini_clean(v) for k, v in params["properties"].items()
            }
        if "required" in params and params["required"]:
            gemini_params["required"] = list(params["required"])
        return {
            "name": self.name,
            "description": self.description,
            "parameters": gemini_params,
        }


def _gemini_clean(prop: dict[str, Any]) -> dict[str, Any]:
    """Gemini 仅识别有限的 JSON Schema 子集；剔除不支持字段。"""
    if not isinstance(prop, dict):
        return prop
    keep = {"type", "description", "enum", "items", "properties", "required"}
    out: dict[str, Any] = {}
    for k, v in prop.items():
        if k not in keep:
            continue
        if k == "type" and isinstance(v, str):
            out[k] = v.upper()
        elif k == "items" and isinstance(v, dict):
            out[k] = _gemini_clean(v)
        elif k == "properties" and isinstance(v, dict):
            out[k] = {pk: _gemini_clean(pv) for pk, pv in v.items()}
        else:
            out[k] = v
    return out


# ============================================================================
# Tool Call（LLM 输出）
# ============================================================================


class ToolCall(BaseModel):
    """标准化的工具调用（OpenAI Function Calling 格式）。"""

    id: str
    name: str
    arguments: dict[str, Any]
    """已 JSON.parse 的参数（不是字符串）。"""


class ToolCallDelta(BaseModel):
    """流式工具调用的增量片段。"""

    index: int = 0
    id: str | None = None
    name: str | None = None
    arguments_delta: str | None = None
    """JSON 字符串的增量片段，需要客户端拼接后再 parse。"""
