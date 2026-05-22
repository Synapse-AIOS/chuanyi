"""Chat API 请求 / 响应 / SSE 事件 schema。

按 docs/v3/api/chat-api.md + v4/02-Action协议.md §7 定义。
与前端 chuanyi-chat-ui/packages/core/src/types/chat.ts 严格对齐。
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from chuanyi.schemas.tool import ToolCallDelta

SseEventName = Literal[
    "text",
    "action",
    "action_update",
    "interrupt",
    "trace",
    "error",
    "done",
]


# ============================================================================
# 用户上下文
# ============================================================================


class UserContext(BaseModel):
    """用户身份上下文。

    扩展字段任意，但 user_id 必填。
    按 toolset.identity_passthrough 配置注入到外部 API 的 HTTP Header。
    """

    model_config = ConfigDict(extra="allow")

    user_id: str
    tenant: str | None = None
    roles: list[str] | None = None


# ============================================================================
# Chat 请求
# ============================================================================


class ChatOptions(BaseModel):
    stream: bool = True
    trace: bool = False
    max_tool_iterations: int = Field(default=5, ge=1, le=10)


class ChatRequest(BaseModel):
    app: str = Field(min_length=1, max_length=64)
    session_id: str = Field(min_length=1, max_length=64)
    message: str = Field(min_length=1, max_length=8000)
    user_context: UserContext
    options: ChatOptions = Field(default_factory=ChatOptions)
    # v0.4.3：Playground / 调试场景临时切 model 用，不修改 App 配置
    model_override: str | None = Field(
        default=None,
        max_length=64,
        description="可选；指定要用的 model 名，覆盖 App.model_name（仅用于 Playground/调试）",
    )


class ChatResumeRequest(BaseModel):
    """续跑被 interrupt 的对话（Phase 4）。"""

    session_id: str = Field(min_length=1, max_length=64)
    prompt_id: str
    response: dict[str, Any] = Field(default_factory=dict)


# ============================================================================
# 内部流式片段（LLM Gateway 输出）
# ============================================================================


class TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    total_tokens: int = 0


class ChatChunk(BaseModel):
    """LLM 适配器输出的标准化流式片段。

    各家适配器（OpenAI / Anthropic / Gemini）都要把响应转成 ChatChunk。
    上层代码只感知这套结构。
    """

    delta_text: str | None = None
    """流式文字片段。"""

    delta_tool_call: ToolCallDelta | None = None
    """流式工具调用片段。"""

    finish_reason: Literal["stop", "tool_calls", "length", "content_filter"] | None = None
    usage: TokenUsage | None = None
    raw_event: dict[str, Any] | None = None
    """原始事件（debug 用，生产可关）。"""


# ============================================================================
# SSE 事件载荷
# ============================================================================


class TextEventData(BaseModel):
    """event: text"""

    content: str


class DoneEventData(BaseModel):
    """event: done"""

    trace_id: str
    duration_ms: int
    tokens: TokenUsage | None = None
    status: Literal["completed", "awaiting_user", "cancelled", "error"] = "completed"


class ErrorEventData(BaseModel):
    """event: error（流内可恢复错误）。"""

    code: str
    message: str
    retryable: bool = False
    tool_name: str | None = None


class InterruptEventData(BaseModel):
    """event: interrupt（Phase 4 双向交互）。"""

    prompt_id: str
    action_id: str
    expires_at: str
