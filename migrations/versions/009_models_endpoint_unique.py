"""models 表加 (provider, base_url, model_id) 唯一约束。

防止同一个 endpoint 上的同一个 model_id 被注册成多个 name —— 这是
v0.3 用户反馈的"两条 qwen3:8b"重复入口的根因。

Revision ID: 009
Revises: 008
Create Date: 2026-05-05
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "009"
down_revision: str | None = "008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """先去重已有数据，再加唯一索引。

    去重策略（同 endpoint+model_id 有多行时保留哪一行）：
      1. 优先保留 is_active=true 的
      2. 其次保留 last_test_status='ok' 的
      3. 最后保留 created_at 最早的
    其它行全部删除（要先把 apps.model_name 引用迁到保留的那行）。
    """
    conn = op.get_bind()

    # 1) 找出所有重复组（按 provider + base_url + model_id 分组，count > 1）
    dup_rows = conn.execute(
        sa.text(
            """
            SELECT provider, base_url, model_id,
                   array_agg(name ORDER BY
                       is_active DESC,
                       (last_test_status = 'ok') DESC,
                       created_at ASC,
                       id ASC
                   ) AS names_sorted
            FROM models
            GROUP BY provider, base_url, model_id
            HAVING COUNT(*) > 1
            """
        )
    ).fetchall()

    for row in dup_rows:
        keep_name = row.names_sorted[0]
        delete_names = row.names_sorted[1:]
        if not delete_names:
            continue

        # 把 apps.model_name 引用迁过去
        conn.execute(
            sa.text(
                """
                UPDATE apps SET model_name = :keep
                WHERE model_name = ANY(:dups)
                """
            ),
            {"keep": keep_name, "dups": list(delete_names)},
        )

        # 删除多余行
        conn.execute(
            sa.text("DELETE FROM models WHERE name = ANY(:dups)"),
            {"dups": list(delete_names)},
        )

    # 2) 加唯一索引（CONCURRENTLY 不行，alembic txn 内不让；普通索引够用）
    op.create_index(
        "uq_models_endpoint",
        "models",
        ["provider", "base_url", "model_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_models_endpoint", table_name="models")
