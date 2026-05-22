"""models 表加状态机字段：is_active / last_tested_at / last_test_status / last_test_error

Revision ID: 005
Revises: 004
Create Date: 2026-05-04
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "005"
down_revision: str | None = "004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """加状态字段。

    迁移策略：现有数据全部默认 is_active=true（不破坏已有部署），
    last_test_status 留空 NULL（表示"未测试"，运营可重新测一次）。
    """
    op.add_column(
        "models",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),  # 已存在记录默认激活，避免 demo-app 找不到 model
        ),
    )
    op.add_column(
        "models",
        sa.Column("last_tested_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "models",
        sa.Column("last_test_status", sa.String(16), nullable=True),
    )
    op.add_column(
        "models",
        sa.Column("last_test_error", sa.Text(), nullable=True),
    )
    # 加索引：is_active=true 的查询是热路径
    op.create_index(
        "idx_models_active",
        "models",
        ["is_active"],
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("idx_models_active", table_name="models")
    op.drop_column("models", "last_test_error")
    op.drop_column("models", "last_test_status")
    op.drop_column("models", "last_tested_at")
    op.drop_column("models", "is_active")
