"""Insights 仪表盘后端 API。

按 docs/v4/04-反馈闭环.md §5 实现：
- GET /admin/insights/summary?app=&period=24h|7d|30d
    返回核心指标卡片：总调用数 / 错误率 / 平均耗时 / 平均反馈分
- GET /admin/insights/by-tool?app=&period=
    按工具维度聚合 [{tool, calls, errors, avg_dur_ms}]
- GET /admin/insights/by-status?app=&period=
    按错误码分布 [{error_code, count}]
- GET /admin/insights/timeseries?app=&period=&bucket=hour
    时序数据 [{ts, calls, errors}]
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
from chuanyi.storage.models import Feedback, ToolCall

router = APIRouter(prefix="/insights")
logger = get_logger(__name__)


Period = Literal["24h", "7d", "30d"]


def _period_to_since(period: str) -> datetime:
    now = datetime.now(timezone.utc)
    if period == "24h":
        return now - timedelta(hours=24)
    if period == "7d":
        return now - timedelta(days=7)
    if period == "30d":
        return now - timedelta(days=30)
    return now - timedelta(hours=24)


# ============================================================================
# Summary（核心指标）
# ============================================================================


class SummaryResponse(BaseModel):
    period: str
    total_calls: int
    error_calls: int
    error_rate: float
    """0.0-1.0"""
    avg_duration_ms: float
    p95_duration_ms: float | None = None

    # 反馈
    total_feedback: int
    avg_rating: float | None = None
    """1-5"""
    thumbs_up_rate: float | None = None
    """0.0-1.0；只统计 thumb 类反馈"""

    # Token 成本（如果 tool_calls 里有记）
    total_prompt_tokens: int = 0
    total_completion_tokens: int = 0
    estimated_cost_cny: float = 0.0


@router.get("/summary", response_model=SummaryResponse)
async def get_summary(
    app: str | None = Query(default=None),
    period: Period = Query(default="24h"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> SummaryResponse:
    since = _period_to_since(period)

    # tool_calls 聚合
    base = select(
        func.count(ToolCall.id).label("total"),
        func.sum(case((ToolCall.status == "error", 1), else_=0)).label("errors"),
        func.avg(ToolCall.duration_ms).label("avg_dur"),
        func.coalesce(func.sum(ToolCall.tokens_prompt), 0).label("p_tokens"),
        func.coalesce(func.sum(ToolCall.tokens_completion), 0).label("c_tokens"),
        func.coalesce(func.sum(ToolCall.estimated_cost_cny), 0.0).label("cost"),
    ).where(ToolCall.created_at >= since)
    if app:
        base = base.where(ToolCall.app_name == app)
    row = (await session.execute(base)).one()

    total = int(row.total or 0)
    errors = int(row.errors or 0)
    avg_dur = float(row.avg_dur or 0.0)

    # feedback 聚合
    fb_q = select(
        func.count(Feedback.id).label("total"),
        func.avg(Feedback.rating).label("avg_rating"),
        func.sum(case((Feedback.thumb == "up", 1), else_=0)).label("ups"),
        func.sum(case((Feedback.thumb == "down", 1), else_=0)).label("downs"),
    ).where(Feedback.created_at >= since)
    if app:
        fb_q = fb_q.where(Feedback.app_name == app)
    fb = (await session.execute(fb_q)).one()

    total_fb = int(fb.total or 0)
    ups = int(fb.ups or 0)
    downs = int(fb.downs or 0)
    thumbs = ups + downs
    thumbs_up_rate = (ups / thumbs) if thumbs else None

    return SummaryResponse(
        period=period,
        total_calls=total,
        error_calls=errors,
        error_rate=(errors / total) if total else 0.0,
        avg_duration_ms=avg_dur,
        total_feedback=total_fb,
        avg_rating=float(fb.avg_rating) if fb.avg_rating is not None else None,
        thumbs_up_rate=thumbs_up_rate,
        total_prompt_tokens=int(row.p_tokens or 0),
        total_completion_tokens=int(row.c_tokens or 0),
        estimated_cost_cny=float(row.cost or 0.0),
    )


# ============================================================================
# By-tool（按工具聚合）
# ============================================================================


class ToolStat(BaseModel):
    tool_name: str
    semantic_mode: str
    calls: int
    errors: int
    error_rate: float
    avg_duration_ms: float


@router.get("/by-tool", response_model=list[ToolStat])
async def get_by_tool(
    app: str | None = Query(default=None),
    period: Period = Query(default="24h"),
    limit: int = Query(default=20, ge=1, le=100),
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[ToolStat]:
    since = _period_to_since(period)
    stmt = (
        select(
            ToolCall.tool_name,
            func.max(ToolCall.semantic_mode).label("mode"),
            func.count(ToolCall.id).label("calls"),
            func.sum(case((ToolCall.status == "error", 1), else_=0)).label("errors"),
            func.avg(ToolCall.duration_ms).label("avg_dur"),
        )
        .where(ToolCall.created_at >= since)
        .group_by(ToolCall.tool_name)
        .order_by(desc("calls"))
        .limit(limit)
    )
    if app:
        stmt = stmt.where(ToolCall.app_name == app)
    rows = (await session.execute(stmt)).all()
    out = []
    for r in rows:
        c = int(r.calls or 0)
        e = int(r.errors or 0)
        out.append(ToolStat(
            tool_name=r.tool_name,
            semantic_mode=r.mode or "?",
            calls=c,
            errors=e,
            error_rate=(e / c) if c else 0.0,
            avg_duration_ms=float(r.avg_dur or 0.0),
        ))
    return out


# ============================================================================
# By-status（错误码分布）
# ============================================================================


class StatusStat(BaseModel):
    error_code: str
    count: int


@router.get("/by-status", response_model=list[StatusStat])
async def get_by_status(
    app: str | None = Query(default=None),
    period: Period = Query(default="24h"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[StatusStat]:
    since = _period_to_since(period)
    stmt = (
        select(
            ToolCall.error_code,
            func.count(ToolCall.id).label("cnt"),
        )
        .where(ToolCall.created_at >= since, ToolCall.status == "error")
        .group_by(ToolCall.error_code)
        .order_by(desc("cnt"))
    )
    if app:
        stmt = stmt.where(ToolCall.app_name == app)
    rows = (await session.execute(stmt)).all()
    return [StatusStat(error_code=r.error_code or "(unknown)", count=int(r.cnt or 0)) for r in rows]


# ============================================================================
# Timeseries（时序）
# ============================================================================


class TimePoint(BaseModel):
    ts: str
    """ISO8601 bucket 起始时间。"""
    calls: int
    errors: int


@router.get("/timeseries", response_model=list[TimePoint])
async def get_timeseries(
    app: str | None = Query(default=None),
    period: Period = Query(default="24h"),
    bucket: Literal["hour", "day"] = Query(default="hour"),
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[TimePoint]:
    since = _period_to_since(period)
    # SQLAlchemy + PG 的 date_trunc
    bind = session.bind  # 可能为 None；用 dialect-agnostic 方案
    bucket_expr = func.date_trunc(bucket, ToolCall.created_at)
    stmt = (
        select(
            bucket_expr.label("bucket"),
            func.count(ToolCall.id).label("calls"),
            func.sum(case((ToolCall.status == "error", 1), else_=0)).label("errors"),
        )
        .where(ToolCall.created_at >= since)
        .group_by("bucket")
        .order_by("bucket")
    )
    if app:
        stmt = stmt.where(ToolCall.app_name == app)
    try:
        rows = (await session.execute(stmt)).all()
    except Exception:  # noqa: BLE001
        # SQLite / 其它方言不支持 date_trunc 时降级：返回空序列
        return []
    return [
        TimePoint(
            ts=r.bucket.isoformat() if r.bucket else "",
            calls=int(r.calls or 0),
            errors=int(r.errors or 0),
        )
        for r in rows
    ]
