"""tools.form_required —— x-cy-form-required 持久化（v0.4.3）。

业务方在 OpenAPI 端点上写 `x-cy-form-required: true` 时，ChuanYi 不让 LLM
直接调外部 API，而是先弹一个 form 让用户填字段，避免 LLM 编空 body 触发 422。

Revision ID: 011
Revises: 010
Create Date: 2026-05-12
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "011"
down_revision: str | None = "010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 幂等：v0.4.3 期间有过手动 ALTER 抢跑的场景，所以这里检查再加
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("tools")}
    if "form_required" not in cols:
        op.add_column(
            "tools",
            sa.Column(
                "form_required",
                sa.Boolean(),
                nullable=False,
                server_default=sa.false(),
            ),
        )


def downgrade() -> None:
    bind = op.get_bind()
    insp = sa.inspect(bind)
    cols = {c["name"] for c in insp.get_columns("tools")}
    if "form_required" in cols:
        op.drop_column("tools", "form_required")
