"""apps 表加 daily_token_budget / monthly_token_budget 字段。

Revision ID: 008
Revises: 007
Create Date: 2026-05-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "008"
down_revision: str | None = "007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("apps", sa.Column("daily_token_budget", sa.Integer(), nullable=True))
    op.add_column("apps", sa.Column("monthly_token_budget", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("apps", "monthly_token_budget")
    op.drop_column("apps", "daily_token_budget")
