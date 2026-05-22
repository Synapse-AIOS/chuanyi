"""审计日志写入 —— 每次工具调用一行 tool_calls。

按 v3/schema.sql §表 7 + v4 §11.6 实现。

设计要点：
- 不阻塞主链路：写失败时仅记 warning，不让审计错误影响业务
- 在 action_translator 完成后调用（拿到 Action 类型 + duration）
- 脱敏 external_url（去除 token query）
"""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.observability.log_bus import publish_log_event
from chuanyi.observability.pii import redact as redact_text
from chuanyi.observability.pii import redact_dict
from chuanyi.schemas.action import Action
from chuanyi.schemas.tool import ToolMeta
from chuanyi.storage.models import ToolCall

logger = get_logger(__name__)


# 简单 token query 脱敏正则
_TOKEN_QUERY_RE = re.compile(
    r"([?&](?:token|access_token|api_key|apikey|key|secret)=)([^&]+)",
    flags=re.IGNORECASE,
)


def _mask_url(url: str | None) -> str | None:
    if not url:
        return url
    return _TOKEN_QUERY_RE.sub(lambda m: f"{m.group(1)}***", url)


async def write_audit_row(
    *,
    session: AsyncSession,
    tool: ToolMeta,
    args: dict[str, Any],
    action: Action | None,
    status: str,
    duration_ms: int,
    error_code: str | None = None,
    error_message: str | None = None,
    external_url: str | None = None,
    external_status: int | None = None,
    trace_id: str,
    session_id: str,
    user_id: str | None = None,
    model_name: str | None = None,
    # v0.2.2：强化日志（为反向生成 prompts 提供数据）
    user_message: str | None = None,
    assistant_reasoning: str | None = None,
    tool_call_seq: int = 0,
    # v0.4.2：token 计费链路（之前只在 schema 里定义，调用方都没传 → budget 永远不触发）
    tokens_prompt: int | None = None,
    tokens_completion: int | None = None,
    estimated_cost_cny: float | None = None,
) -> None:
    """把一次工具调用记录写入 tool_calls 表。

    永远不抛异常（只记 warning）。
    """
    try:
        action_type = None
        action_payload = None
        if action is not None:
            action_type = f"{action.type}.{action.subtype}"
            try:
                action_payload = action.model_dump(mode="json", exclude_none=True)
            except Exception:  # noqa: BLE001
                action_payload = None

        # PII 脱敏（按 moderate 模式：保留可读性）
        redacted_args = redact_dict(args, mode="moderate")
        redacted_payload = (
            redact_dict(action_payload, mode="moderate") if action_payload else None
        )

        # user_message 也走 PII 脱敏（保留语义但去除敏感信息）
        # 比如把"我手机 13888888888"改成"我手机 [PHONE]"，
        # 既能给反向生成 LLM 看，又不会泄露用户真实数据。
        redacted_user_message = (
            redact_text(user_message, mode="moderate")
            if user_message else None
        )
        redacted_reasoning = (
            redact_text(assistant_reasoning, mode="moderate")
            if assistant_reasoning else None
        )

        row = ToolCall(
            trace_id=trace_id,
            session_id=session_id,
            app_name=tool.app_name,
            user_id=user_id,
            tool_name=tool.operation_id,
            semantic_mode=tool.semantic_mode,
            arguments=redacted_args,
            action_type=action_type,
            action_payload=redacted_payload,
            status=status,
            error_code=error_code,
            error_message=error_message,
            duration_ms=duration_ms,
            external_url=_mask_url(external_url),
            external_status=external_status,
            model_name=model_name,
            user_message=redacted_user_message,
            assistant_reasoning=redacted_reasoning,
            tool_call_seq=tool_call_seq,
            tokens_prompt=tokens_prompt,
            tokens_completion=tokens_completion,
            estimated_cost_cny=estimated_cost_cny,
        )
        session.add(row)
        await session.flush()  # 立刻刷一次，发现错误尽早暴露

        # 实时广播给 ws 订阅者（不阻塞主链路；失败静默）
        publish_log_event({
            "id": row.id,
            "trace_id": trace_id,
            "session_id": session_id,
            "app_name": tool.app_name,
            "user_id": user_id,
            "tool_name": tool.operation_id,
            "semantic_mode": tool.semantic_mode,
            "action_type": action_type,
            "status": status,
            "error_code": error_code,
            "duration_ms": duration_ms,
            "external_status": external_status,
            "created_at": row.created_at.isoformat() if row.created_at else None,
        })
    except Exception:  # noqa: BLE001
        logger.exception(
            "audit_write_failed",
            tool=tool.operation_id,
            trace_id=trace_id,
        )


__all__ = ["write_audit_row"]
