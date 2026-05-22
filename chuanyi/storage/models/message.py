"""消息历史（按 v3/schema.sql §表 6）。

每条对话消息一行，含 system / user / assistant / tool 四种角色。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        CheckConstraint(
            "role IN ('system','user','assistant','tool')",
            name="role",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trace_id: Mapped[str | None] = mapped_column(String(64), index=True)

    role: Mapped[str] = mapped_column(String(16), nullable=False)
    content: Mapped[str | None] = mapped_column(Text)

    tool_calls: Mapped[list[dict[str, Any]] | None] = mapped_column(_jsonb_or_json())
    """assistant 决定的工具调用（OpenAI Function Calling 格式）"""

    tool_call_id: Mapped[str | None] = mapped_column(String(128))
    """role=tool 时指向某次 tool_call.id"""

    actions: Mapped[list[dict[str, Any]] | None] = mapped_column(_jsonb_or_json())
    """ChuanYi 输出的 Action 列表"""

    tokens_prompt: Mapped[int | None] = mapped_column(Integer)
    tokens_completion: Mapped[int | None] = mapped_column(Integer)
    duration_ms: Mapped[int | None] = mapped_column(Integer)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<Message {self.session_id}#{self.id} role={self.role}>"
