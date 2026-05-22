"""自定义 Python 脚本 + 版本管理。

按 docs/v4/05-Python扩展.md §5 实现。

设计：
- scripts 表：一行一个"逻辑脚本"（用 name 唯一）
- script_versions 表：每次上传一个版本（v1, v2, ...）
- scripts.active_version_id 指向当前生效版本
- 切换版本 = 改 active_version_id（无需重传）
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any

from sqlalchemy import (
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
    pass


class Script(Base, TimestampMixin):
    __tablename__ = "scripts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    description: Mapped[str | None] = mapped_column(Text)
    enabled: Mapped[bool] = mapped_column(default=True, nullable=False)

    active_version_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("script_versions.id", ondelete="SET NULL", use_alter=True),
        nullable=True,
    )
    """指向当前生效的 ScriptVersion；切版本只改这个字段。"""

    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    # 关系（versions 反向）
    versions: Mapped[list[ScriptVersion]] = relationship(
        "ScriptVersion",
        back_populates="script",
        cascade="all, delete-orphan",
        foreign_keys="ScriptVersion.script_id",
    )

    def __repr__(self) -> str:
        return f"<Script {self.name} active=v{self.active_version_id}>"


class ScriptVersion(Base):
    __tablename__ = "script_versions"
    __table_args__ = (
        UniqueConstraint("script_id", "version", name="uq_script_version"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    script_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("scripts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    """1, 2, 3, ...（脚本内单调递增）"""

    content: Mapped[str] = mapped_column(Text, nullable=False)
    """完整 Python 源码。"""

    chuanyi_meta: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )
    """脚本里 __chuanyi_*__ 元信息（name/description/title/render 等）。"""

    note: Mapped[str | None] = mapped_column(Text)
    """提交说明（changelog 性质）。"""

    created_by: Mapped[str | None] = mapped_column(String(128))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )

    # 关系
    script: Mapped[Script] = relationship(
        "Script", back_populates="versions", foreign_keys=[script_id]
    )

    def __repr__(self) -> str:
        return f"<ScriptVersion {self.script_id}/v{self.version}>"
