"""toolsets 和 tools 加 is_active 字段（运营时手动停用）。

与 tools.ignored 区分：
  - ignored: 开发者在 OpenAPI 里 x-cy-ignored=true，永久忽略，导入时即决定
  - is_active: 运营在 Console 上手动停用，可随时恢复，可附 inactive_reason

加载时过滤：toolset.is_active=true AND tool.is_active=true AND tool.ignored=false

Revision ID: 010
Revises: 009
Create Date: 2026-05-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "010"
down_revision: str | None = "009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # toolsets.is_active：默认 true，存量数据全部激活
    op.add_column(
        "toolsets",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )

    # tools.is_active + inactive_reason
    op.add_column(
        "tools",
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=sa.true(),
        ),
    )
    op.add_column(
        "tools",
        sa.Column("inactive_reason", sa.Text(), nullable=True),
    )

    # 索引：取激活工具是热路径（registry 加载、chat 时）
    op.create_index(
        "idx_tools_active",
        "tools",
        ["is_active"],
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    op.drop_index("idx_tools_active", table_name="tools")
    op.drop_column("tools", "inactive_reason")
    op.drop_column("tools", "is_active")
    op.drop_column("toolsets", "is_active")
