"""pending_prompts

Revision ID: 003
Revises: 002
Create Date: 2026-05-04

把 PromptStore 从进程内迁移到 PG，让多实例 / 多 worker 共享 pending 状态。
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: str | None = "002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _jsonb():
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        from sqlalchemy.dialects.postgresql import JSONB
        return JSONB
    return sa.JSON


def upgrade() -> None:
    json_type = _jsonb()
    op.create_table(
        "pending_prompts",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("prompt_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("app_name", sa.String(64), nullable=False),
        sa.Column("tool_name", sa.String(128), nullable=False),
        sa.Column("user_id", sa.String(128), nullable=True),
        sa.Column("args", json_type, nullable=False, server_default=sa.text("'{}'")),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("extra", json_type, nullable=False, server_default=sa.text("'{}'")),
    )
    op.create_index("ix_pending_prompts_prompt_id", "pending_prompts", ["prompt_id"], unique=True)
    op.create_index("ix_pending_prompts_session_id", "pending_prompts", ["session_id"])
    op.create_index("ix_pending_prompts_app_name", "pending_prompts", ["app_name"])
    op.create_index("ix_pending_prompts_expires_at", "pending_prompts", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_pending_prompts_expires_at", table_name="pending_prompts")
    op.drop_index("ix_pending_prompts_app_name", table_name="pending_prompts")
    op.drop_index("ix_pending_prompts_session_id", table_name="pending_prompts")
    op.drop_index("ix_pending_prompts_prompt_id", table_name="pending_prompts")
    op.drop_table("pending_prompts")
