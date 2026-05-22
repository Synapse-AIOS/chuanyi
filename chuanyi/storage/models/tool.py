"""工具（Tool）。

按 v3/schema.sql §表 4 + v4/03-Tool协议.md §2 实现。
每个 OpenAPI operation = 一行。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

import sqlalchemy as sa
from sqlalchemy import (
    Boolean,
    CheckConstraint,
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
    from chuanyi.storage.models.toolset import Toolset


class Tool(Base, TimestampMixin):
    __tablename__ = "tools"
    __table_args__ = (
        UniqueConstraint("toolset_id", "operation_id", name="uq_tool_toolset_op"),
        CheckConstraint(
            "semantic_mode IN ('link','inline','tool')",
            name="semantic_mode",
        ),
        CheckConstraint(
            "method IN ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS')",
            name="method",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    toolset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("toolsets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # OpenAPI 标准字段
    operation_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(512), nullable=False)
    summary: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)

    parameters: Mapped[list[dict[str, Any]]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=list
    )
    request_body: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())
    responses: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())

    # x-chuanyi-* 扩展字段
    semantic_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default="link", index=True
    )
    """link / inline / tool"""

    link_template: Mapped[str | None] = mapped_column(String(1024))
    title: Mapped[str | None] = mapped_column(String(256))

    render: Mapped[str | None] = mapped_column(String(16))
    """chart / table / card / text / code / json"""
    chart_type: Mapped[str | None] = mapped_column(String(16))

    chart_mapping: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())
    summary_path: Mapped[str | None] = mapped_column(String(256))

    executor: Mapped[str | None] = mapped_column(String(64))
    """http_proxy / chain / custom_python"""
    executor_config: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())

    cre_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    """是否走 CRE 响应信封路径（v4 新增）。"""

    external: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    open_in: Mapped[str | None] = mapped_column(String(16))
    """new_tab / same_tab / iframe_main"""

    ignored: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    """开发者在 OpenAPI 里 x-cy-ignored=true，永久忽略，导入时即决定。"""

    # 运营时开关：跟 ignored 区分 —— is_active 是运营在 Console 上的临时停用，可随时恢复。
    # 加载时过滤：toolset.is_active=true AND tool.is_active=true AND tool.ignored=false
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    inactive_reason: Mapped[str | None] = mapped_column(Text)
    """停用原因（运营选填，便于团队协作时知道为什么停的）。"""

    allow_delete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    inline_fallback: Mapped[str | None] = mapped_column(String(16))
    """inline 失败降级：none / link"""

    # Phase 4 字段（先定义占位，Sprint 4.1 启用）
    confirm_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    form_fields: Mapped[list[dict[str, Any]] | None] = mapped_column(_jsonb_or_json())
    # v0.4.3：x-cy-form-required；server_default=false 让旧表无需 migration
    form_required: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=sa.false(),
    )
    choice_options: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())
    upload_config: Mapped[dict[str, Any] | None] = mapped_column(_jsonb_or_json())

    # 解析时的警告（给开发者排查用）
    parse_warnings: Mapped[list[str]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=list
    )

    # ────────── 测试提示语（v0.2.1 新增）──────────
    # 来自 OpenAPI 的 x-cy-test-prompts: ["...", "..."]。
    # 双价值：
    #   1. Playground 按 App 分组展示，开发者点一下塞输入框，加速回归
    #   2. ReAct Agent 把它注入 LLM tool description 当 few-shot examples，
    #      显著提升 LLM 选工具的准确率（实测 +20pp）
    test_prompts: Mapped[list[str]] = mapped_column(
        _jsonb_or_json(), nullable=False, default=list
    )

    toolset: Mapped[Toolset] = relationship("Toolset", back_populates="tools")

    def __repr__(self) -> str:
        return f"<Tool {self.operation_id} {self.method} {self.path}>"
