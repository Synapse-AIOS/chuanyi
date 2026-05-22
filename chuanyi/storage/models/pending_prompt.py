"""Pending prompt（Resume 续跑用）的持久化版本。

替代 chuanyi/orchestration/prompt_store.py 的进程内字典，让多 worker / 多实例
共享 pending 状态。

按 v4 §4.1 设计：
- 用户响应（confirm / choice / input / form / upload）后，调 /v1/chat/resume 拿出
- TTL 到期前由 retention 任务清理
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class PendingPromptRow(Base):
    __tablename__ = "pending_prompts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    prompt_id: Mapped[str] = mapped_column(
        String(64), unique=True, nullable=False, index=True
    )
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    app_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    tool_name: Mapped[str] = mapped_column(String(128), nullable=False)
    user_id: Mapped[str | None] = mapped_column(String(128))

    args: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False
    )

    extra: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    def __repr__(self) -> str:
        return f"<PendingPrompt {self.prompt_id} session={self.session_id}>"
