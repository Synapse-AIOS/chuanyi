"""Action Translator —— 把 LLM 输出的 ToolCall 翻译成 Action。

按 docs/v4/02-Action协议.md §1.2 + v3 主蓝图 §7.2 实现。

核心流程：
1. 在 Tool Registry 查 ToolCall.name 对应的 ToolMeta
2. 校验 ToolCall.arguments 符合 ToolMeta 的 parameters schema
3. 调 mode_dispatcher.dispatch → 拿 Action
4. 写审计日志（tool_calls 表）
5. 返回 Action

错误处理：
- Tool 不存在（LLM 幻觉）→ 不抛错，返回 ToolCallError 让 LLM 自纠（最多 3 次）
- 参数校验失败 → 同上
- mode_dispatch 抛错 → 转为 ToolCallError
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any

from chuanyi.modes.inline.querier import InlineFetchError
from chuanyi.modes.tool.base import ToolExecutionError
from chuanyi.observability import get_logger
from chuanyi.orchestration.audit import write_audit_row
from chuanyi.orchestration.mode_dispatcher import (
    ModeNotImplementedError,
    UnknownModeError,
    dispatch,
)
from chuanyi.registry.tool_store import ToolRegistry
from chuanyi.schemas.action import Action
from chuanyi.schemas.tool import ToolCall

logger = get_logger(__name__)


@dataclass
class TranslationResult:
    """Action Translator 的输出。"""

    success: bool
    action: Action | None = None
    error_code: str | None = None
    error_message: str | None = None
    duration_ms: int = 0


@dataclass
class TranslationContext:
    """Action Translator 的输入上下文。"""

    app_name: str
    session_id: str
    trace_id: str
    user_context: dict[str, Any]
    registry: ToolRegistry
    db_session: Any | None = None
    """可选 DB session：传入则每次 translate 写一行 tool_calls（审计）。"""
    model_name: str | None = None

    # v0.2.2：用于反向生成 test_prompts 的关键日志数据
    user_message: str | None = None
    """触发本轮 ReAct 的用户原始消息（chat 入口处传入）。"""

    assistant_reasoning: str | None = None
    """LLM 决策时的 thought / 推理文本（可选，从 LLM stream 提取）。"""

    tool_call_seq: int = 0
    """同一 trace 内的工具调用序号（chain 多步 / re-call 时递增）。"""

    # v0.4.2：token 计费链路（之前漏传 → budget 不触发）
    tokens_prompt: int | None = None
    tokens_completion: int | None = None
    estimated_cost_cny: float | None = None


async def translate(
    tool_call: ToolCall,
    ctx: TranslationContext,
) -> TranslationResult:
    """把 ToolCall 翻译成 Action。

    永远不抛异常（只在 result.success=False 时返回错误信息）。
    上层（ReAct 循环）会决定是否让 LLM 重试。
    """
    start = time.perf_counter()

    # 1. 查 Tool 元数据
    tool = ctx.registry.get(ctx.app_name, tool_call.name)
    if tool is None:
        logger.warning(
            "tool_not_found",
            app=ctx.app_name,
            tool=tool_call.name,
            trace_id=ctx.trace_id,
        )
        return TranslationResult(
            success=False,
            error_code="tool_not_found",
            error_message=(
                f"工具 '{tool_call.name}' 不存在。"
                f"请从工具列表中选择有效的工具。"
            ),
            duration_ms=int((time.perf_counter() - start) * 1000),
        )

    # 2. 参数校验（基础版：检查 required 字段）
    missing = []
    for param in tool.parameters:
        if param.required and param.name not in tool_call.arguments:
            missing.append(param.name)
    if missing:
        return TranslationResult(
            success=False,
            error_code="missing_required_args",
            error_message=f"缺少必填参数: {', '.join(missing)}",
            duration_ms=int((time.perf_counter() - start) * 1000),
        )

    async def _audit_failure(error_code: str, error_message: str, dur_ms: int) -> None:
        if ctx.db_session is None:
            return
        await write_audit_row(
            session=ctx.db_session,
            tool=tool,
            args=tool_call.arguments,
            action=None,
            status="error",
            duration_ms=dur_ms,
            error_code=error_code,
            error_message=error_message,
            trace_id=ctx.trace_id,
            session_id=ctx.session_id,
            user_id=ctx.user_context.get("user_id"),
            model_name=ctx.model_name,
            user_message=ctx.user_message,
            assistant_reasoning=ctx.assistant_reasoning,
            tool_call_seq=ctx.tool_call_seq,
        )

    # 3. 分发到 mode dispatcher
    try:
        action = await dispatch(
            tool=tool,
            args=tool_call.arguments,
            user_context=ctx.user_context,
            trace_id=ctx.trace_id,
        )
    except ModeNotImplementedError as exc:
        logger.warning(
            "mode_not_implemented",
            tool=tool_call.name,
            mode=tool.semantic_mode,
            trace_id=ctx.trace_id,
        )
        dur = int((time.perf_counter() - start) * 1000)
        await _audit_failure("mode_not_implemented", str(exc), dur)
        return TranslationResult(
            success=False,
            error_code="mode_not_implemented",
            error_message=str(exc),
            duration_ms=dur,
        )
    except UnknownModeError as exc:
        logger.error(
            "unknown_mode",
            tool=tool_call.name,
            mode=tool.semantic_mode,
            trace_id=ctx.trace_id,
        )
        dur = int((time.perf_counter() - start) * 1000)
        await _audit_failure("unknown_mode", str(exc), dur)
        return TranslationResult(
            success=False,
            error_code="unknown_mode",
            error_message=str(exc),
            duration_ms=dur,
        )
    except InlineFetchError as exc:
        logger.warning(
            "inline_fetch_error",
            tool=tool_call.name,
            trace_id=ctx.trace_id,
        )
        dur = int((time.perf_counter() - start) * 1000)
        msg = f"调用外部 API 失败：{exc}。请检查参数是否正确，或稍后重试。"
        await _audit_failure("inline_fetch_error", msg, dur)
        return TranslationResult(
            success=False,
            error_code="inline_fetch_error",
            error_message=msg,
            duration_ms=dur,
        )
    except ToolExecutionError as exc:
        logger.warning(
            "tool_execution_error",
            tool=tool_call.name,
            error_code=exc.code,
            trace_id=ctx.trace_id,
        )
        dur = int((time.perf_counter() - start) * 1000)
        await _audit_failure(exc.code, str(exc), dur)
        return TranslationResult(
            success=False,
            error_code=exc.code,
            error_message=str(exc),
            duration_ms=dur,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception(
            "action_translator_unexpected_error",
            tool=tool_call.name,
            trace_id=ctx.trace_id,
        )
        dur = int((time.perf_counter() - start) * 1000)
        await _audit_failure("internal_error", str(exc), dur)
        return TranslationResult(
            success=False,
            error_code="internal_error",
            error_message=f"内部错误: {exc}",
            duration_ms=dur,
        )

    duration_ms = int((time.perf_counter() - start) * 1000)
    logger.info(
        "action_translated",
        tool=tool_call.name,
        action_type=f"{action.type}.{action.subtype}",
        duration_ms=duration_ms,
        trace_id=ctx.trace_id,
    )

    # 审计日志（成功路径）
    if ctx.db_session is not None:
        await write_audit_row(
            session=ctx.db_session,
            tool=tool,
            args=tool_call.arguments,
            action=action,
            status="ok",
            duration_ms=duration_ms,
            trace_id=ctx.trace_id,
            session_id=ctx.session_id,
            user_id=ctx.user_context.get("user_id"),
            model_name=ctx.model_name,
            user_message=ctx.user_message,
            assistant_reasoning=ctx.assistant_reasoning,
            tool_call_seq=ctx.tool_call_seq,
            # v0.4.2：把 token 用量传下去，让 budget 能 SUM 出真实消耗
            tokens_prompt=ctx.tokens_prompt,
            tokens_completion=ctx.tokens_completion,
            estimated_cost_cny=ctx.estimated_cost_cny,
            # v0.4.2：external_url 从 action 上挂的属性取（inline querier 会塞）
            external_url=getattr(action, "_external_url", None) if action else None,
            external_status=getattr(action, "_external_status", None) if action else None,
        )

    return TranslationResult(
        success=True,
        action=action,
        duration_ms=duration_ms,
    )
