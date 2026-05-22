"""OpenAPI 文档快照（按 v3/schema.sql §表 11）。

保留每次 OpenAPI 拉取的原始内容，便于回溯"昨天工具突然消失"等场景。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class OpenApiSnapshot(Base):
    __tablename__ = "openapi_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    toolset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("toolsets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    """原始 YAML / JSON 文本"""

    parsed_tools_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    parse_warnings: Mapped[list[dict[str, Any]]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=list
    )

    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<OpenApiSnapshot toolset={self.toolset_id} sha256={self.sha256[:8]}>"
