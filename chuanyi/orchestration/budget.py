"""Token 预算 + Fallback 降级（v0.3 D2）。

防止 LLM token 失控烧钱：
- 每个 App 可配 daily_token_budget / monthly_token_budget
- chat 调用前查"该 App 今日/本月已花多少 token"
- 超 90% → 切到 App.fallback_chain 里的下一个模型
- 超 100% → 直接拒绝 chat（HTTP 429）
- 全无预算（NULL）→ 不做检查（默认放行）

落地依赖：tool_calls 已经有 tokens_prompt / tokens_completion 字段（v0.2.B）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.storage.models import App, Model, ToolCall

logger = get_logger(__name__)


BudgetDecision = Literal["ok", "fallback", "reject"]


async def check_budget(
    *,
    session: AsyncSession,
    app: App,
) -> tuple[BudgetDecision, dict]:
    """检查 App 的 token 预算状态。

    Returns:
        (decision, info)
        decision = "ok" / "fallback" / "reject"
        info = {used_today, used_month, daily_limit, monthly_limit, ratio_today, ratio_month}
    """
    daily = app.daily_token_budget
    monthly = app.monthly_token_budget

    if daily is None and monthly is None:
        return "ok", {"reason": "no_budget_configured"}

    now = datetime.now(timezone.utc)
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)

    # 一次查询拿两个时段的总和
    stmt = select(
        func.coalesce(func.sum(ToolCall.tokens_prompt), 0).label("prompt_today"),
        func.coalesce(func.sum(ToolCall.tokens_completion), 0).label("completion_today"),
    ).where(ToolCall.app_name == app.name, ToolCall.created_at >= today_start)
    today_row = (await session.execute(stmt)).one()
    used_today = (today_row.prompt_today or 0) + (today_row.completion_today or 0)

    stmt2 = select(
        func.coalesce(func.sum(ToolCall.tokens_prompt), 0).label("p"),
        func.coalesce(func.sum(ToolCall.tokens_completion), 0).label("c"),
    ).where(ToolCall.app_name == app.name, ToolCall.created_at >= month_start)
    month_row = (await session.execute(stmt2)).one()
    used_month = (month_row.p or 0) + (month_row.c or 0)

    info = {
        "used_today": used_today,
        "used_month": used_month,
        "daily_limit": daily,
        "monthly_limit": monthly,
    }

    # 拒绝（超 100%）
    if daily is not None and used_today >= daily:
        info["reason"] = "daily_exceeded"
        return "reject", info
    if monthly is not None and used_month >= monthly:
        info["reason"] = "monthly_exceeded"
        return "reject", info

    # 触发降级（超 90%）
    if daily is not None and used_today >= daily * 0.9:
        info["reason"] = "daily_near_limit"
        return "fallback", info
    if monthly is not None and used_month >= monthly * 0.9:
        info["reason"] = "monthly_near_limit"
        return "fallback", info

    return "ok", info


async def pick_fallback_model(
    *,
    session: AsyncSession,
    app: App,
    current_model_name: str,
) -> Model | None:
    """按 App.fallback_chain 找下一个可用模型（is_active && tested_ok）。"""
    chain = app.fallback_chain or []
    if not chain:
        return None

    # 找 current 在 chain 里的位置；从下一个开始
    try:
        idx = chain.index(current_model_name)
    except ValueError:
        idx = -1
    candidates = chain[idx + 1:] if idx >= 0 else chain

    for name in candidates:
        m = (
            await session.execute(select(Model).where(Model.name == name))
        ).scalar_one_or_none()
        if m and m.is_active and m.last_test_status == "ok":
            return m

    logger.warning("no_usable_fallback_model", app=app.name, chain=chain)
    return None
