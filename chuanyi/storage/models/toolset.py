"""工具集（Toolset）。

按 v3/schema.sql §表 3 实现。
一个 app 可有多个 toolset，每个 toolset 对应一份 OpenAPI 文档。
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from chuanyi.storage.models.base import Base, TimestampMixin
from chuanyi.storage.models.model import _jsonb_or_json

if TYPE_CHECKING:
    from chuanyi.storage.models.app import App
    from chuanyi.storage.models.tool import Tool


class Toolset(Base, TimestampMixin):
    __tablename__ = "toolsets"
    __table_args__ = (UniqueConstraint("app_name", "name", name="uq_toolset_app_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    app_name: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("apps.name", onupdate="CASCADE", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)

    # OpenAPI 来源
    source_type: Mapped[str] = mapped_column(String(32), nullable=False)
    """openapi_url / openapi_file / openapi_inline"""
    source_url: Mapped[str | None] = mapped_column(String(512))
    source_path: Mapped[str | None] = mapped_column(String(512))
    source_content_sha256: Mapped[str | None] = mapped_column(String(64))

    base_url: Mapped[str] = mapped_column(String(512), nullable=False)

    # 认证（{type, token_env, ...}）
    auth_config: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    # user_context 字段名 → HTTP Header 名
    identity_passthrough: Mapped[dict[str, str]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    refresh_interval_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=60)

    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    refresh_status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")
    """pending / success / error"""
    refresh_error: Mapped[str | None] = mapped_column(Text)

    defaults: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )
    """全局工具默认配置（如 inline_fallback、CRE 字段名）。"""

    # 运营时开关：停用整个 toolset，下面所有 tools 都对 LLM 不可见。导入时默认激活。
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # 关系
    app: Mapped[App] = relationship("App", back_populates="toolsets")
    tools: Mapped[list[Tool]] = relationship(
        "Tool",
        back_populates="toolset",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<Toolset {self.app_name}/{self.name}>"
