"""Pydantic schema 一站式 export。

按 docs/v4/02-Action协议.md + 03-Tool协议.md 定义。
全部 schema 与前端 SDK chuanyi-chat-ui/packages/core/src/types/ 保持一致。
"""

from chuanyi.schemas.action import (
    Action,
    ActionCategory,
    BaseAction,
    CardAction,
    ChartAction,
    ChartType,
    ChoiceAction,
    CodeAction,
    ConfirmAction,
    EmbedAction,
    FileUploadAction,
    FormAction,
    InputAction,
    JsonAction,
    LinkAction,
    PlanAction,
    ProgressAction,
    ReceiptAction,
    TableAction,
    TextAction,
)
from chuanyi.schemas.chat import (
    ChatChunk,
    ChatRequest,
    ChatResumeRequest,
    SseEventName,
    UserContext,
)
from chuanyi.schemas.common import HealthResponse
from chuanyi.schemas.tool import (
    Parameter,
    SemanticMode,
    ToolCall,
    ToolCallDelta,
    ToolMeta,
    ToolPublic,
)

__all__ = [
    # Action
    "Action",
    "ActionCategory",
    "BaseAction",
    "CardAction",
    "ChartAction",
    "ChartType",
    "ChoiceAction",
    "CodeAction",
    "ConfirmAction",
    "EmbedAction",
    "FileUploadAction",
    "FormAction",
    "InputAction",
    "JsonAction",
    "LinkAction",
    "PlanAction",
    "ProgressAction",
    "ReceiptAction",
    "TableAction",
    "TextAction",
    # Chat
    "ChatChunk",
    "ChatRequest",
    "ChatResumeRequest",
    "SseEventName",
    "UserContext",
    # Common
    "HealthResponse",
    # Tool
    "Parameter",
    "SemanticMode",
    "ToolCall",
    "ToolCallDelta",
    "ToolMeta",
    "ToolPublic",
]
