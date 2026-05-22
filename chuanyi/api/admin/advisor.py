"""Advisor API —— 自动建议改进点。

按 docs/v4/04-反馈闭环.md §7 实现：

分析 tool_calls + feedback 数据，输出"改进建议"清单：
- 错误率 > 20% 的工具
- 平均耗时 > p95 阈值的工具（慢工具）
- 反馈打分 < 3 的工具
- 长时间未被调用的工具（可清理）
- 频繁失败的特定 error_code

每条建议带 rationale + suggested_action。

不调 LLM —— 用规则跑得快、可解释。Phase 7 可加 LLM 增强。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import case, desc, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import Feedback, Tool, ToolCall, Toolset

router = APIRouter(prefix="/advisor")
logger = get_logger(__name__)


SuggestionSeverity = Literal["info", "warning", "critical"]
SuggestionKind = Literal[
    "high_error_rate",
    "slow_tool",
    "low_rating",
    "unused_tool",
    "frequent_error_code",
    "missing_description",
]


class Suggestion(BaseModel):
    kind: SuggestionKind
    severity: SuggestionSeverity
    target: str
    """如 tool_name 或 error_code。"""

    title: str
    rationale: str
    """为什么给这个建议（带数据）。"""

    suggested_action: str
    """开发者下一步该做什么。"""

    metrics: dict[str, float | int | str] = {}


class AdvisorResponse(BaseModel):
    period: str
    generated_at: str
    suggestions: list[Suggestion]
    summary: dict[str, int]


@router.get("/suggestions", response_model=AdvisorResponse)
async def get_suggestions(
    app: str | None = Query(default=None),
    period: Literal["7d", "30d"] = Query(default="7d"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> AdvisorResponse:
    days = 7 if period == "7d" else 30
    since = datetime.now(timezone.utc) - timedelta(days=days)

    suggestions: list[Suggestion] = []

    # ── 1. 高错误率工具（错误率 > 20% 且至少 5 次调用）──
    err_q = (
        select(
            ToolCall.tool_name,
            func.count(ToolCall.id).label("calls"),
            func.sum(case((ToolCall.status == "error", 1), else_=0)).label("errors"),
        )
        .where(ToolCall.created_at >= since)
        .group_by(ToolCall.tool_name)
        .having(func.count(ToolCall.id) >= 5)
    )
    if app:
        err_q = err_q.where(ToolCall.app_name == app)
    for r in (await session.execute(err_q)).all():
        c = int(r.calls or 0)
        e = int(r.errors or 0)
        rate = e / c if c else 0
        if rate > 0.2:
            suggestions.append(Suggestion(
                kind="high_error_rate",
                severity="critical" if rate > 0.5 else "warning",
                target=r.tool_name,
                title=f"工具 [{r.tool_name}] 错误率 {rate * 100:.1f}%",
                rationale=f"近 {days} 天调用 {c} 次，失败 {e} 次。错误率高于 20% 阈值。",
                suggested_action=(
                    "1) 看『调用日志』定位错误码；"
                    "2) 检查 base_url 是否可达；"
                    "3) 检查 OpenAPI 参数定义是否准确；"
                    "4) 看 LLM 传的参数是否合理（system_prompt 描述要清楚）。"
                ),
                metrics={"calls": c, "errors": e, "error_rate": round(rate, 3)},
            ))

    # ── 2. 慢工具（平均耗时 > 5 秒）──
    slow_q = (
        select(
            ToolCall.tool_name,
            func.count(ToolCall.id).label("calls"),
            func.avg(ToolCall.duration_ms).label("avg_dur"),
        )
        .where(ToolCall.created_at >= since)
        .group_by(ToolCall.tool_name)
        .having(func.count(ToolCall.id) >= 3)
        .having(func.avg(ToolCall.duration_ms) > 5000)
    )
    if app:
        slow_q = slow_q.where(ToolCall.app_name == app)
    for r in (await session.execute(slow_q)).all():
        avg_ms = float(r.avg_dur or 0)
        suggestions.append(Suggestion(
            kind="slow_tool",
            severity="warning" if avg_ms < 15000 else "critical",
            target=r.tool_name,
            title=f"工具 [{r.tool_name}] 平均 {avg_ms / 1000:.1f}s",
            rationale=f"近 {days} 天 {r.calls} 次调用，平均耗时 {avg_ms / 1000:.1f}s 高于 5 秒阈值。",
            suggested_action=(
                "1) 看 base_url 后端是否真慢（curl 直接打）；"
                "2) inline 模式可考虑加 cache；"
                "3) chain 多步可并行的拆并行；"
                "4) 加 timeout_seconds 限制最大时长。"
            ),
            metrics={"calls": int(r.calls or 0), "avg_duration_ms": round(avg_ms, 0)},
        ))

    # ── 3. 低评分工具（用户 rating 平均 < 3）──
    rating_q = (
        select(
            ToolCall.tool_name,
            func.count(Feedback.id).label("fb_count"),
            func.avg(Feedback.rating).label("avg_rating"),
        )
        .join(Feedback, Feedback.tool_call_id == ToolCall.id)
        .where(Feedback.created_at >= since, Feedback.rating.is_not(None))
        .group_by(ToolCall.tool_name)
        .having(func.count(Feedback.id) >= 3)
        .having(func.avg(Feedback.rating) < 3)
    )
    if app:
        rating_q = rating_q.where(ToolCall.app_name == app)
    for r in (await session.execute(rating_q)).all():
        avg = float(r.avg_rating or 0)
        suggestions.append(Suggestion(
            kind="low_rating",
            severity="warning",
            target=r.tool_name,
            title=f"工具 [{r.tool_name}] 用户评分 {avg:.2f}/5",
            rationale=f"收到 {r.fb_count} 条评分，均分 {avg:.2f} 低于 3。",
            suggested_action=(
                "1) 看用户评论（feedback.comment）找具体问题；"
                "2) 重做工具的 chart_mapping / CRE，让结果更易读；"
                "3) 优化 system_prompt 引导 LLM 更精准调用。"
            ),
            metrics={"feedback_count": int(r.fb_count or 0), "avg_rating": round(avg, 2)},
        ))

    # ── 4. 频繁错误码（同一 code 出现 ≥ 10 次）──
    code_q = (
        select(
            ToolCall.error_code,
            func.count(ToolCall.id).label("cnt"),
        )
        .where(
            ToolCall.created_at >= since,
            ToolCall.status == "error",
            ToolCall.error_code.is_not(None),
        )
        .group_by(ToolCall.error_code)
        .having(func.count(ToolCall.id) >= 10)
        .order_by(desc("cnt"))
    )
    if app:
        code_q = code_q.where(ToolCall.app_name == app)
    for r in (await session.execute(code_q)).all():
        from chuanyi.errors import get as get_error

        err = get_error(r.error_code)
        suggestions.append(Suggestion(
            kind="frequent_error_code",
            severity="warning" if r.cnt < 50 else "critical",
            target=r.error_code,
            title=f"错误码 [{r.error_code}] 出现 {r.cnt} 次",
            rationale=f"近 {days} 天该错误码累计 {r.cnt} 次。{err.message}",
            suggested_action=err.next_step,
            metrics={"count": int(r.cnt or 0)},
        ))

    # ── 5. 长时间未调用工具（已注册但 30+ 天 0 调用）──
    if period == "30d":
        all_tools_q = select(Tool.operation_id, Toolset.app_name).join(
            Toolset, Toolset.id == Tool.toolset_id
        )
        if app:
            all_tools_q = all_tools_q.where(Toolset.app_name == app)
        tools = (await session.execute(all_tools_q)).all()
        called_tools_q = (
            select(ToolCall.tool_name)
            .where(ToolCall.created_at >= since)
            .distinct()
        )
        if app:
            called_tools_q = called_tools_q.where(ToolCall.app_name == app)
        called = {r[0] for r in (await session.execute(called_tools_q)).all()}
        for op_id, app_name in tools:
            if op_id not in called:
                suggestions.append(Suggestion(
                    kind="unused_tool",
                    severity="info",
                    target=op_id,
                    title=f"工具 [{op_id}] 30 天 0 调用",
                    rationale=f"app={app_name}，最近 30 天 LLM 从未选用此工具。",
                    suggested_action=(
                        "可能 LLM 没意识到它的用途。建议："
                        "1) 完善 OpenAPI summary / description；"
                        "2) 或在 system_prompt 显式提及；"
                        "3) 或确认是否还需要（不需要可 ignored=true）。"
                    ),
                    metrics={"days_idle": 30},
                ))

    # 排序：critical → warning → info
    sev_order = {"critical": 0, "warning": 1, "info": 2}
    suggestions.sort(key=lambda s: sev_order.get(s.severity, 3))

    summary = {
        "critical": sum(1 for s in suggestions if s.severity == "critical"),
        "warning": sum(1 for s in suggestions if s.severity == "warning"),
        "info": sum(1 for s in suggestions if s.severity == "info"),
        "total": len(suggestions),
    }

    return AdvisorResponse(
        period=period,
        generated_at=datetime.now(timezone.utc).isoformat(),
        suggestions=suggestions,
        summary=summary,
    )
