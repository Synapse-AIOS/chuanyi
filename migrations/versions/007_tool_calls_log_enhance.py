"""tool_calls 强化日志：加 user_message / assistant_reasoning / tool_call_seq

为后期"从日志反向生成 test_prompts"提供数据基础。

Revision ID: 007
Revises: 006
Create Date: 2026-05-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "007"
down_revision: str | None = "006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tool_calls",
        sa.Column("user_message", sa.Text(), nullable=True),
    )
    op.add_column(
        "tool_calls",
        sa.Column("assistant_reasoning", sa.Text(), nullable=True),
    )
    op.add_column(
        "tool_calls",
        sa.Column(
            "tool_call_seq",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )

    # 复合索引：扫"某 app 的某 tool 近 N 天的 user_message"是反向生成的热路径
    op.create_index(
        "idx_tool_calls_app_tool_created",
        "tool_calls",
        ["app_name", "tool_name", "created_at"],
    )

    # user_message 的 partial 索引（只索引非空），减少存储且加速 reverse mining
    # SQLite 不支持 partial index 的某些条件语法，包了 try/except 兼容
    try:
        op.create_index(
            "idx_tool_calls_user_msg_nonnull",
            "tool_calls",
            ["user_message"],
            postgresql_where=sa.text("user_message IS NOT NULL"),
        )
    except Exception:  # noqa: BLE001
        pass


def downgrade() -> None:
    try:
        op.drop_index("idx_tool_calls_user_msg_nonnull", table_name="tool_calls")
    except Exception:  # noqa: BLE001
        pass
    op.drop_index("idx_tool_calls_app_tool_created", table_name="tool_calls")
    op.drop_column("tool_calls", "tool_call_seq")
    op.drop_column("tool_calls", "assistant_reasoning")
    op.drop_column("tool_calls", "user_message")
