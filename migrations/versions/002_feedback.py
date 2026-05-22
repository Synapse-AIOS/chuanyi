"""feedback + insights_cache

Revision ID: 002
Revises: 001
Create Date: 2026-05-03

Sprint 5.1.A：用户反馈表 + Insights 缓存表。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision: str = "002"
down_revision: str | None = "001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _jsonb():
    """跨 PG/SQLite 的 JSON 类型选择。"""
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import JSONB

        return JSONB
    return sa.JSON


def upgrade() -> None:
    json_type = _jsonb()

    op.create_table(
        "feedback",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=True),
        sa.Column("app_name", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(128), nullable=True),
        sa.Column(
            "tool_call_id",
            sa.Integer(),
            sa.ForeignKey("tool_calls.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("thumb", sa.String(8), nullable=True),
        sa.Column("rating", sa.Integer(), nullable=True),
        sa.Column("comment", sa.Text(), nullable=True),
        sa.Column("judge_score", sa.Float(), nullable=True),
        sa.Column("judge_meta", json_type, nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("kind IN ('thumb','rating','comment','judge')", name="kind"),
    )
    op.create_index("ix_feedback_trace_id", "feedback", ["trace_id"])
    op.create_index("ix_feedback_session_id", "feedback", ["session_id"])
    op.create_index("ix_feedback_app_name", "feedback", ["app_name"])
    op.create_index("ix_feedback_tool_call_id", "feedback", ["tool_call_id"])
    op.create_index("ix_feedback_created_at", "feedback", ["created_at"])

    op.create_table(
        "insights_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("app_name", sa.String(64), nullable=False),
        sa.Column("metric_key", sa.String(64), nullable=False),
        sa.Column("period", sa.String(16), nullable=False),
        sa.Column("period_key", sa.String(32), nullable=False),
        sa.Column("value", json_type, nullable=False, server_default=sa.text("'{}'")),
        sa.Column(
            "computed_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_index("ix_insights_cache_app_name", "insights_cache", ["app_name"])
    op.create_index(
        "ix_insights_cache_lookup",
        "insights_cache",
        ["app_name", "metric_key", "period", "period_key"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_insights_cache_lookup", table_name="insights_cache")
    op.drop_index("ix_insights_cache_app_name", table_name="insights_cache")
    op.drop_table("insights_cache")

    op.drop_index("ix_feedback_created_at", table_name="feedback")
    op.drop_index("ix_feedback_tool_call_id", table_name="feedback")
    op.drop_index("ix_feedback_app_name", table_name="feedback")
    op.drop_index("ix_feedback_session_id", table_name="feedback")
    op.drop_index("ix_feedback_trace_id", table_name="feedback")
    op.drop_table("feedback")
