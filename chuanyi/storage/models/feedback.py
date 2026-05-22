"""用户反馈记录（Sprint 5.1.A）。

按 docs/v4/04-反馈闭环.md §3.1 实现。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (
        CheckConstraint(
            "kind IN ('thumb','rating','comment','judge')",
            name="kind",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), index=True)
    app_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(128))

    tool_call_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("tool_calls.id", ondelete="SET NULL"),
        index=True,
    )

    kind: Mapped[str] = mapped_column(String(16), nullable=False)
    """thumb / rating / comment / judge（LLM-as-Judge）"""

    thumb: Mapped[str | None] = mapped_column(String(8))
    """up / down"""
    rating: Mapped[int | None] = mapped_column(Integer)
    """1..5"""
    comment: Mapped[str | None] = mapped_column(Text)

    judge_score: Mapped[float | None] = mapped_column(Float)
    """LLM-as-Judge 0..1"""
    judge_meta: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<Feedback {self.kind} trace={self.trace_id[:12]}>"


class InsightsCache(Base):
    """Insights 计算结果缓存（Sprint 5.2 用，先建表）。"""

    __tablename__ = "insights_cache"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    app_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    metric_key: Mapped[str] = mapped_column(String(64), nullable=False)
    period: Mapped[str] = mapped_column(String(16), nullable=False)
    """day / week / month"""
    period_key: Mapped[str] = mapped_column(String(32), nullable=False)
    """如 2026-05-02 / 2026-W18"""

    value: Mapped[dict[str, Any]] = mapped_column(_jsonb_or_json(), nullable=False, default=dict)

    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )

    def __repr__(self) -> str:
        return f"<InsightsCache {self.app_name}/{self.metric_key}@{self.period_key}>"
