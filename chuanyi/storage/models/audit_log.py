"""系统审计日志（按 v3/schema.sql §表 8）。

涉及配置变更、登录、工具增删等"非业务"事件。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import INET
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    actor_type: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    """system / admin / api_key / script"""
    actor_id: Mapped[str | None] = mapped_column(String(128), index=True)

    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    """config_reload / app_create / tool_update / login_failed / script_execution / ..."""

    target_type: Mapped[str | None] = mapped_column(String(64))
    """app / toolset / tool / model / config / script"""
    target_id: Mapped[str | None] = mapped_column(String(128))

    payload: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    ip: Mapped[str | None] = mapped_column(
        # PG 用 INET，SQLite 退化到 String
        INET().with_variant(String(45), "sqlite")
    )
    user_agent: Mapped[str | None] = mapped_column(String(256))

    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    error_message: Mapped[str | None] = mapped_column(Text)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<AuditLog {self.event_type} actor={self.actor_type}:{self.actor_id}>"
