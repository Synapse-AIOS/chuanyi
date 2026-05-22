"""对话会话（按 v3/schema.sql §表 5）。

主要存 PostgreSQL 用于审计与历史；运行时会话快照走 Redis。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    """客户端传入的 session_id（路由用）"""

    app_name: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("apps.name", onupdate="CASCADE", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    user_id: Mapped[str | None] = mapped_column(String(128), index=True)
    tenant: Mapped[str | None] = mapped_column(String(128))
    user_context: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )
    last_active_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    def __repr__(self) -> str:
        return f"<Session {self.session_id} app={self.app_name}>"
