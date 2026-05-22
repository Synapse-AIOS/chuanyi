"""工具调用记录（按 v3/schema.sql §表 7）。

每次 mode_dispatcher 走一遍 = 一行。审计与 Insights 主力。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base
from chuanyi.storage.models.model import _jsonb_or_json


class ToolCall(Base):
    __tablename__ = "tool_calls"
    __table_args__ = (
        CheckConstraint("status IN ('ok','error')", name="status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    trace_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    session_id: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    app_name: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    user_id: Mapped[str | None] = mapped_column(String(128), index=True)

    tool_name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    semantic_mode: Mapped[str] = mapped_column(String(16), nullable=False)
    arguments: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )

    action_type: Mapped[str | None] = mapped_column(String(16))
    action_payload: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())

    status: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    error_code: Mapped[str | None] = mapped_column(String(64))
    error_message: Mapped[str | None] = mapped_column(Text)

    duration_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    external_url: Mapped[str | None] = mapped_column(String(1024))
    """实际调用的外部 URL（脱敏 token 后）"""
    external_status: Mapped[int | None] = mapped_column(Integer)

    # ────────── v0.2.2：强化日志（为反向生成 test_prompts 服务）──────────
    # 这是"反向生成 prompts"的核心数据：用户当时说了什么 → LLM 选了哪个工具
    # 后期可以扫某 tool 近 30 天的 tool_calls.user_message → LLM 总结成 5-10 条 prompts
    # 这是 ChuanYi 独有的护城河（第三方系统没这个数据）
    user_message: Mapped[str | None] = mapped_column(Text, index=True)
    """触发该工具调用的用户原始消息（reverse-prompt-mining 关键字段）。"""

    assistant_reasoning: Mapped[str | None] = mapped_column(Text)
    """LLM 决策时的 thought / reasoning（CoT 推理过程）。
    取自 ReAct 循环里 LLM 的 'thought' 段，便于事后看"为什么选这个工具"。"""

    tool_call_seq: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    """同一 trace 内的调用序号（0 = 首次直调，1+ = chain 中第 N 步或 tool re-call）。"""

    # Phase 5 增加
    model_name: Mapped[str | None] = mapped_column(String(64))
    tokens_prompt: Mapped[int | None] = mapped_column(Integer)
    tokens_completion: Mapped[int | None] = mapped_column(Integer)
    estimated_cost_cny: Mapped[float | None] = mapped_column()

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default="now()", nullable=False, index=True
    )

    def __repr__(self) -> str:
        return f"<ToolCall {self.tool_name} status={self.status} {self.duration_ms}ms>"
