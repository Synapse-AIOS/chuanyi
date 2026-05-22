"""模型配置（与 chuanyi.yaml models 段或运行时配置同步）。

按 v3/schema.sql §表 1 实现。
"""

from __future__ import annotations

from typing import Any

from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from chuanyi.storage.models.base import Base, TimestampMixin


def _jsonb_or_json() -> Any:
    """SQLAlchemy 在 PG 用 JSONB，在 SQLite 退化到 JSON。"""
    return JSONB().with_variant(JSON(), "sqlite")


class Model(Base, TimestampMixin):
    """LLM 模型配置。

    与 docs/v4/09-模型网关与多模型支持.md §6 配置示例对应。
    """

    __tablename__ = "models"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    """逻辑名（如 'qwen3-8b-local'），apps 引用时用这个。"""

    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    """openai_compat / anthropic / gemini / ollama / vllm 等。"""

    base_url: Mapped[str] = mapped_column(String(512), nullable=False)
    model_id: Mapped[str] = mapped_column(String(128), nullable=False)
    """厂商侧的模型 ID（如 'qwen3:8b'、'gpt-4o'、'claude-sonnet-4-6'）。"""

    api_key_env: Mapped[str | None] = mapped_column(String(64))
    """环境变量名（不存明文 key）。"""

    temperature: Mapped[float] = mapped_column(Float, nullable=False, default=0.1)
    max_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=4096)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=60)

    extra: Mapped[dict[str, Any]] = mapped_column(_jsonb_or_json(), nullable=False, default=dict)
    """provider 特殊配置（如 vLLM 的 tool_call_parser、火山的 endpoint_id）。"""

    capabilities: Mapped[dict[str, Any]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=dict
    )
    """{function_calling, streaming, json_mode, vision, max_context}"""

    description: Mapped[str | None] = mapped_column(Text)

    # ────────────── 状态机（v0.2.1 引入）──────────────
    # 模型生命周期：
    #   未配置（unconfigured）：last_test_status IS NULL —— 还没测过 / 测过但失败
    #   已配置（configured）：last_test_status = 'ok' AND is_active = false
    #   已激活（active）：is_active = true AND last_test_status = 'ok'
    # Playground / App 创建等"功能区"只显示已激活的模型。
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    """运营手动激活后才会出现在功能区下拉里。"""

    last_tested_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    """最近一次连接测试时间。"""

    last_test_status: Mapped[str | None] = mapped_column(String(16))
    """ok / failed / null（从未测过）。"""

    last_test_error: Mapped[str | None] = mapped_column(Text)
    """失败时的错误简述，UI 用来排查。"""

    def __repr__(self) -> str:
        return f"<Model {self.name} provider={self.provider} active={self.is_active}>"
