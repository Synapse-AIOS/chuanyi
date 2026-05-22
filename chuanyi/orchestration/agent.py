"""LangGraph ReAct Agent（Sprint 1.2 最小实现）。

按 docs/v4/00-架构总览.md Layer 4 + 03 Tool协议设计。

Sprint 1.2 实现：
- 简化版 ReAct 循环（不用 LangGraph 状态机的复杂能力，只用 chat completion + tool call）
- 支持 link/embed Action
- 支持 trace 收集

后续 Sprint 升级：
- Sprint 2.x: 引入 LangGraph 正式状态机
- Sprint 4.1: LangGraph interrupt + checkpoint（双向交互）

为什么 Sprint 1.2 不直接用 LangGraph：
- LangGraph 的复杂特性（checkpoint、interrupt）在 Phase 4+ 才用
- Sprint 1.2 阶段直接的 chat completion + tool call 循环更简单、bug 更少
- 上层接口（chat_stream）保持稳定，后续切到 LangGraph 不影响调用方
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from typing import Any

from chuanyi.llm.gateway import LLMGateway
from chuanyi.observability import get_logger
from chuanyi.orchestration.action_translator import (
    TranslationContext,
    translate,
)
from chuanyi.registry.tool_store import ToolRegistry
from chuanyi.schemas.action import Action
from chuanyi.schemas.chat import (
    ChatChunk,
    DoneEventData,
    ErrorEventData,
    TextEventData,
    TokenUsage,
    UserContext,
)
from chuanyi.schemas.tool import ToolCall, ToolPublic

logger = get_logger(__name__)


# ============================================================================
# v0.4.3：Action → LLM 摘要
# ============================================================================


def _summarize_action_for_llm(action: Any) -> dict[str, Any]:
    """把 action 抽成给 LLM 看的简短摘要，让它有数据可总结。

    设计原则：
      - 只塞"用一句话总结时需要的关键字段"，不塞 rows 详情（已经在 action 卡片里给用户看了）
      - 数字字段一定塞（total / value / count）—— 防止 LLM 编"2 位"这种胡话
      - 字符串字段塞 title + summary（如果有）—— 给 LLM 上下文
    """
    out: dict[str, Any] = {
        "status": "ok",
        "action_type": f"{action.type}.{action.subtype}",
    }
    if getattr(action, "title", None):
        out["title"] = action.title
    if getattr(action, "summary", None):
        out["summary"] = action.summary

    sub = action.subtype
    cfg = getattr(action, "config", None) or {}

    if sub == "table" and cfg:
        rows = cfg.get("rows") if isinstance(cfg, dict) else getattr(cfg, "rows", None)
        pag = cfg.get("pagination") if isinstance(cfg, dict) else getattr(cfg, "pagination", None)
        if rows is not None:
            out["rows_shown"] = len(rows)
        if pag is not None:
            total = pag.get("total") if isinstance(pag, dict) else getattr(pag, "total", None)
            if total is not None:
                out["total"] = total
        # 给 LLM 一个总结提示，避免它瞎编
        if "total" in out:
            out["llm_hint"] = f"工具已展示给用户一个共 {out['total']} 条的表格（chat 里预览前 {out.get('rows_shown', '?')} 条），你只需 1-2 句简短总结，必须用真实数字 {out['total']}。"

    elif sub == "card":
        # config 可能是 dict（card metric: value/unit/trend/subtitle，或 kv: items[]）
        if isinstance(cfg, dict):
            for k in ("value", "unit", "subtitle", "trend"):
                if k in cfg:
                    out[k] = cfg[k]
            # v0.4.4：kv 变体把 items 也给 LLM，否则 LLM 没数据可总结 → 编造姓名/会员等级
            items = cfg.get("items")
            if isinstance(items, list) and items:
                out["items"] = [
                    {"label": it.get("label") or it.get("key"), "value": it.get("value")}
                    for it in items
                    if isinstance(it, dict)
                ][:20]
        out["llm_hint"] = (
            "卡片已展示给用户。1-2 句简短总结即可，**必须用 value / items 里的真实值，禁止编造姓名、等级、数字**。"
        )

    elif sub == "chart":
        ct = getattr(action, "chart_type", None)
        if ct:
            out["chart_type"] = ct
        # v0.4.4 关键修复：之前只给 chart_type + 提示，不给真实数据 → LLM 必然瞎编占比。
        # 把数据精炼后塞给 LLM，让它描述真实值。
        if isinstance(cfg, dict):
            series = cfg.get("series") or []
            data_summary: list[dict] = []
            for s in series[:3]:  # 至多 3 个 series
                if isinstance(s, dict):
                    points = s.get("data") or []
                    if points and isinstance(points[0], dict) and "name" in points[0]:
                        # pie / bar 形式：{name, value}
                        total = sum(
                            (p.get("value") or 0)
                            for p in points
                            if isinstance(p, dict) and isinstance(p.get("value"), (int, float))
                        )
                        data_summary.append({
                            "type": s.get("type"),
                            "total": total,
                            "points": [
                                {
                                    "name": p.get("name"),
                                    "value": p.get("value"),
                                    "pct": round((p.get("value") or 0) * 100 / total, 1) if total else None,
                                }
                                for p in points
                                if isinstance(p, dict)
                            ][:20],
                        })
                    else:
                        # line / 数字数组
                        nums = [p for p in points if isinstance(p, (int, float))][:20]
                        data_summary.append({"type": s.get("type"), "values": nums})
            if data_summary:
                out["data"] = data_summary
        out["llm_hint"] = (
            "图表已展示给用户。1-2 句描述图表的真实趋势/分布，"
            "**必须用 data.points 里的真实 value / pct，禁止编造百分比**。"
        )

    elif sub in ("confirm", "receipt"):
        body = getattr(action, "body", None) or getattr(action, "summary", None)
        if body:
            out["body"] = body
        out["llm_hint"] = "已展示确认/回执给用户，不要重复内容。"

    elif sub == "link":
        if getattr(action, "url", None):
            out["url"] = action.url
        out["llm_hint"] = "已给用户一个链接，1 句话说明这是去哪即可。"

    return out


# ============================================================================
# 流式事件
# ============================================================================


@dataclass
class StreamEvent:
    """ReAct Agent 输出的流式事件。

    上层 Chat API 把它转成 SSE event。
    """

    event: str  # text / action / error / done / trace
    data: Any  # 对应的载荷


# ============================================================================
# Agent 入参
# ============================================================================


@dataclass
class AgentRequest:
    app_name: str
    session_id: str
    message: str
    user_context: UserContext
    tools: list[ToolPublic]
    model_name: str
    system_prompt: str | None = None
    max_iterations: int = 5
    trace_enabled: bool = False
    history: list[dict[str, Any]] = field(default_factory=list)
    db_session: Any | None = None
    """可选：传给 TranslationContext，让 action_translator 写审计日志。"""
    fallback_chain: list[str] = field(default_factory=list)
    """主模型失败时按序尝试的备用模型列表（来自 App.fallback_chain）。"""


# ============================================================================
# Agent
# ============================================================================


class ReActAgent:
    """简化版 ReAct 循环。

    - LLM 决定要么直接回复文字，要么调工具
    - 调工具后把结果（这里只有 link 模式，所以 Action）回喂给 LLM
    - 循环直到 LLM 输出 stop 或达到 max_iterations
    """

    def __init__(self, gateway: LLMGateway, registry: ToolRegistry) -> None:
        self.gateway = gateway
        self.registry = registry

    async def run(self, request: AgentRequest) -> AsyncIterator[StreamEvent]:
        """流式运行 ReAct 循环。"""
        trace_id = f"trace_{uuid.uuid4().hex[:16]}"
        start_time = time.perf_counter()
        total_usage = TokenUsage()

        # 构造 messages
        messages: list[dict[str, Any]] = []
        if request.system_prompt:
            messages.append({"role": "system", "content": request.system_prompt})
        messages.extend(request.history)
        messages.append({"role": "user", "content": request.message})

        ctx = TranslationContext(
            app_name=request.app_name,
            session_id=request.session_id,
            trace_id=trace_id,
            user_context=request.user_context.model_dump(),
            registry=self.registry,
            db_session=request.db_session,
            model_name=request.model_name,
            # v0.2.2：把用户原始消息注入 ctx，让 audit 落库到 tool_calls.user_message
            # 这是后期"从日志反向生成 test_prompts"的核心数据
            user_message=request.message,
        )

        for iteration in range(request.max_iterations):
            logger.debug(
                "react_iteration",
                iteration=iteration,
                trace_id=trace_id,
            )

            if request.trace_enabled:
                yield StreamEvent(
                    event="trace",
                    data={
                        "step": iteration + 1,
                        "kind": "llm_call",
                        "status": "started",
                        "trace_id": trace_id,
                    },
                )

            # 调 LLM（含 fallback 链）
            try:
                stream = await self.gateway.chat_completion(
                    model=request.model_name,
                    messages=messages,
                    tools=request.tools,
                    stream=True,
                    fallback_chain=request.fallback_chain or None,
                )
            except Exception as exc:  # noqa: BLE001
                logger.exception("llm_call_failed", trace_id=trace_id)
                yield StreamEvent(
                    event="error",
                    data=ErrorEventData(
                        code="llm_unavailable",
                        message=f"LLM 调用失败: {exc}",
                        retryable=False,
                    ).model_dump(),
                )
                yield StreamEvent(
                    event="done",
                    data=DoneEventData(
                        trace_id=trace_id,
                        duration_ms=int((time.perf_counter() - start_time) * 1000),
                        tokens=total_usage,
                        status="error",
                    ).model_dump(),
                )
                return

            # 流式收集 LLM 输出
            assistant_content = ""
            tool_calls_buffer: dict[int, dict[str, Any]] = {}
            finish_reason: str | None = None

            async for chunk in stream:
                # 文字片段：直接转发
                if chunk.delta_text:
                    assistant_content += chunk.delta_text
                    yield StreamEvent(
                        event="text",
                        data=TextEventData(content=chunk.delta_text).model_dump(),
                    )

                # 工具调用片段：累积到 buffer
                if chunk.delta_tool_call:
                    idx = chunk.delta_tool_call.index
                    if idx not in tool_calls_buffer:
                        tool_calls_buffer[idx] = {
                            "id": chunk.delta_tool_call.id or f"call_{uuid.uuid4().hex[:8]}",
                            "name": chunk.delta_tool_call.name or "",
                            "arguments_str": "",
                        }
                    tcb = tool_calls_buffer[idx]
                    if chunk.delta_tool_call.id:
                        tcb["id"] = chunk.delta_tool_call.id
                    if chunk.delta_tool_call.name:
                        tcb["name"] = chunk.delta_tool_call.name
                    if chunk.delta_tool_call.arguments_delta:
                        tcb["arguments_str"] += chunk.delta_tool_call.arguments_delta

                # token 使用
                if chunk.usage:
                    total_usage.prompt_tokens += chunk.usage.prompt_tokens
                    total_usage.completion_tokens += chunk.usage.completion_tokens
                    total_usage.total_tokens += chunk.usage.total_tokens

                if chunk.finish_reason:
                    finish_reason = chunk.finish_reason

            # 把 assistant 消息加到上下文
            assistant_msg: dict[str, Any] = {
                "role": "assistant",
                "content": assistant_content or None,
            }
            if tool_calls_buffer:
                assistant_msg["tool_calls"] = [
                    {
                        "id": tc["id"],
                        "type": "function",
                        "function": {
                            "name": tc["name"],
                            "arguments": tc["arguments_str"],
                        },
                    }
                    for tc in tool_calls_buffer.values()
                ]
            messages.append(assistant_msg)

            # 没有工具调用 → 这一轮结束
            if not tool_calls_buffer:
                logger.debug(
                    "react_finished_no_tool_call",
                    iteration=iteration,
                    finish_reason=finish_reason,
                    trace_id=trace_id,
                )
                break

            # 处理每个工具调用
            tool_results: list[dict[str, Any]] = []
            for tcb in tool_calls_buffer.values():
                # 解析 arguments
                try:
                    args = json.loads(tcb["arguments_str"]) if tcb["arguments_str"] else {}
                except json.JSONDecodeError:
                    args = {}
                    logger.warning(
                        "tool_call_args_invalid_json",
                        tool=tcb["name"],
                        raw=tcb["arguments_str"],
                        trace_id=trace_id,
                    )

                tool_call = ToolCall(id=tcb["id"], name=tcb["name"], arguments=args)

                if request.trace_enabled:
                    yield StreamEvent(
                        event="trace",
                        data={
                            "step": iteration + 1,
                            "kind": "tool_call",
                            "status": "started",
                            "details": {
                                "tool_name": tool_call.name,
                                "arguments": tool_call.arguments,
                            },
                        },
                    )

                # v0.2.2：每次 translate 前推进 tool_call_seq
                ctx.tool_call_seq += 1
                # LLM 的 thought / 当前 assistant 累积文本注入做 reasoning（截断 1000 字以防过长）
                if assistant_content:
                    ctx.assistant_reasoning = assistant_content[:1000]
                result = await translate(tool_call, ctx)

                if result.success and result.action:
                    yield StreamEvent(
                        event="action",
                        data=result.action.model_dump(exclude_none=True),
                    )
                    # v0.4.3：把 action 的关键摘要（total/rows/value）回喂给 LLM
                    # 老版本只塞 status+action_type，LLM 看不到真实数据被迫"盲编"，
                    # 经常说错总数（如 action total=19 但 LLM 文字写"2 位"）。
                    # 现在给它真实摘要，让总结回复有根据。
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps(
                            _summarize_action_for_llm(result.action),
                            ensure_ascii=False,
                        ),
                    })
                else:
                    yield StreamEvent(
                        event="error",
                        data=ErrorEventData(
                            code=result.error_code or "tool_call_failed",
                            message=result.error_message or "Unknown error",
                            retryable=True,
                            tool_name=tool_call.name,
                        ).model_dump(),
                    )
                    # 把错误作为 tool_result 回喂，让 LLM 自纠
                    tool_results.append({
                        "role": "tool",
                        "tool_call_id": tool_call.id,
                        "content": json.dumps({
                            "status": "error",
                            "error_code": result.error_code,
                            "error_message": result.error_message,
                        }, ensure_ascii=False),
                    })

            messages.extend(tool_results)
            # 继续下一轮 LLM 调用（让 LLM 看到 tool_result 后决定要不要继续）

        else:
            # 走完 max_iterations 还没结束
            yield StreamEvent(
                event="error",
                data=ErrorEventData(
                    code="max_iterations_reached",
                    message=f"达到最大循环次数 {request.max_iterations}",
                    retryable=False,
                ).model_dump(),
            )

        # 收尾
        yield StreamEvent(
            event="done",
            data=DoneEventData(
                trace_id=trace_id,
                duration_ms=int((time.perf_counter() - start_time) * 1000),
                tokens=total_usage,
                status="completed",
            ).model_dump(),
        )
