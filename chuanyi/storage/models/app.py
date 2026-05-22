"""应用（App）。

按 v3/schema.sql §表 2 实现。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from chuanyi.storage.models.base import Base, TimestampMixin
from chuanyi.storage.models.model import _jsonb_or_json

if TYPE_CHECKING:
    from chuanyi.storage.models.toolset import Toolset


class App(Base, TimestampMixin):
    __tablename__ = "apps"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)

    model_name: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("models.name", onupdate="CASCADE", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    system_prompt: Mapped[str | None] = mapped_column(Text)

    fallback_chain: Mapped[list[str]] = mapped_column(
        _jsonb_or_json(),
        nullable=False,
        default=list,
    )
    """该 app 的 fallback model 链（覆盖全局默认）。"""

    session_config: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    # v0.3 D2：Token 预算（防失控烧钱）
    # NULL = 无限制；超 100% 拒绝、超 90% 触发 fallback_chain 降级
    daily_token_budget: Mapped[int | None] = mapped_column(Integer)
    """每天 token 上限（prompt+completion 合计）。NULL=不限。"""

    monthly_token_budget: Mapped[int | None] = mapped_column(Integer)
    """每月 token 上限。NULL=不限。"""

    toolsets: Mapped[list[Toolset]] = relationship(
        "Toolset",
        back_populates="app",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return f"<App {self.name} model={self.model_name}>"
