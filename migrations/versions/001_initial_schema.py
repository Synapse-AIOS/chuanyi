"""initial schema

Revision ID: 001
Revises:
Create Date: 2026-05-02

按 docs/v3/schema.sql + v4/02-04 等设计文档实现初始 schema。

包含 11 张核心表：
- models / apps / toolsets / tools
- sessions / messages / tool_calls
- audit_log / api_keys / admin_users / openapi_snapshots
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers
revision: str = "001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """创建初始 schema。

    用 SQLAlchemy 的 type 抽象，自动适配 PostgreSQL / SQLite。
    """
    # 在 PG 上启用 pgcrypto 与 pg_trgm（SQLite 跳过）
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
        op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    json_type = postgresql.JSONB(astext_type=sa.Text()).with_variant(sa.JSON(), "sqlite")
    array_type = postgresql.ARRAY(sa.String()).with_variant(sa.JSON(), "sqlite")
    inet_type = postgresql.INET().with_variant(sa.String(45), "sqlite")

    # PG 原生 ARRAY 的空数组字面量是 '{}'，不是 JSON 风格的 '[]'。
    # SQLite 走 JSON variant，'[]' 才合法。
    array_empty_default = "{}" if bind.dialect.name == "postgresql" else "[]"

    # ========================================================================
    # models
    # ========================================================================
    op.create_table(
        "models",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("provider", sa.String(32), nullable=False),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("model_id", sa.String(128), nullable=False),
        sa.Column("api_key_env", sa.String(64), nullable=True),
        sa.Column("temperature", sa.Float(), nullable=False, server_default="0.1"),
        sa.Column("max_tokens", sa.Integer(), nullable=False, server_default="4096"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("extra", json_type, nullable=False, server_default="{}"),
        sa.Column("capabilities", json_type, nullable=False, server_default="{}"),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", name="uq_models_name"),
    )
    op.create_index("idx_models_name", "models", ["name"], unique=False)

    # ========================================================================
    # apps
    # ========================================================================
    op.create_table(
        "apps",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("model_name", sa.String(64), nullable=False),
        sa.Column("system_prompt", sa.Text(), nullable=True),
        sa.Column("fallback_chain", json_type, nullable=False, server_default="[]"),
        sa.Column("session_config", json_type, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("name", name="uq_apps_name"),
        sa.ForeignKeyConstraint(
            ["model_name"], ["models.name"],
            onupdate="CASCADE", ondelete="RESTRICT",
            name="fk_apps_model_name",
        ),
    )
    op.create_index("idx_apps_model", "apps", ["model_name"], unique=False)

    # ========================================================================
    # toolsets
    # ========================================================================
    op.create_table(
        "toolsets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("app_name", sa.String(64), nullable=False),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("source_type", sa.String(32), nullable=False),
        sa.Column("source_url", sa.String(512), nullable=True),
        sa.Column("source_path", sa.String(512), nullable=True),
        sa.Column("source_content_sha256", sa.String(64), nullable=True),
        sa.Column("base_url", sa.String(512), nullable=False),
        sa.Column("auth_config", json_type, nullable=False, server_default="{}"),
        sa.Column("identity_passthrough", json_type, nullable=False, server_default="{}"),
        sa.Column("timeout_seconds", sa.Integer(), nullable=False, server_default="10"),
        sa.Column("refresh_interval_minutes", sa.Integer(), nullable=False, server_default="60"),
        sa.Column("last_refreshed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("refresh_status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("refresh_error", sa.Text(), nullable=True),
        sa.Column("defaults", json_type, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("app_name", "name", name="uq_toolset_app_name"),
        sa.ForeignKeyConstraint(
            ["app_name"], ["apps.name"],
            onupdate="CASCADE", ondelete="CASCADE",
            name="fk_toolsets_app_name",
        ),
    )
    op.create_index("idx_toolsets_app", "toolsets", ["app_name"], unique=False)
    op.create_index("idx_toolsets_refresh", "toolsets", ["refresh_status", "last_refreshed_at"])

    # ========================================================================
    # tools
    # ========================================================================
    op.create_table(
        "tools",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("toolset_id", sa.Integer(), nullable=False),
        sa.Column("operation_id", sa.String(128), nullable=False),
        sa.Column("method", sa.String(10), nullable=False),
        sa.Column("path", sa.String(512), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("parameters", json_type, nullable=False, server_default="[]"),
        sa.Column("request_body", json_type, nullable=True),
        sa.Column("responses", json_type, nullable=True),
        # x-chuanyi-* 字段
        sa.Column("semantic_mode", sa.String(16), nullable=False, server_default="link"),
        sa.Column("link_template", sa.String(1024), nullable=True),
        sa.Column("title", sa.String(256), nullable=True),
        sa.Column("render", sa.String(16), nullable=True),
        sa.Column("chart_type", sa.String(16), nullable=True),
        sa.Column("chart_mapping", json_type, nullable=True),
        sa.Column("summary_path", sa.String(256), nullable=True),
        sa.Column("executor", sa.String(64), nullable=True),
        sa.Column("executor_config", json_type, nullable=True),
        sa.Column("cre_enabled", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("external", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("open_in", sa.String(16), nullable=True),
        sa.Column("ignored", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("allow_delete", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("inline_fallback", sa.String(16), nullable=True),
        # Phase 4 字段
        sa.Column("confirm_required", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("form_fields", json_type, nullable=True),
        sa.Column("choice_options", json_type, nullable=True),
        sa.Column("upload_config", json_type, nullable=True),
        sa.Column("parse_warnings", json_type, nullable=False, server_default="[]"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("toolset_id", "operation_id", name="uq_tool_toolset_op"),
        sa.CheckConstraint("semantic_mode IN ('link','inline','tool')", name="chk_tools_semantic_mode"),
        sa.CheckConstraint(
            "method IN ('GET','POST','PUT','PATCH','DELETE','HEAD','OPTIONS')",
            name="chk_tools_method",
        ),
        sa.ForeignKeyConstraint(
            ["toolset_id"], ["toolsets.id"], ondelete="CASCADE",
            name="fk_tools_toolset_id",
        ),
    )
    op.create_index("idx_tools_toolset", "tools", ["toolset_id"], unique=False)
    op.create_index("idx_tools_operation", "tools", ["operation_id"], unique=False)
    op.create_index("idx_tools_mode", "tools", ["semantic_mode"], unique=False)

    # ========================================================================
    # sessions
    # ========================================================================
    op.create_table(
        "sessions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("app_name", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(128), nullable=True),
        sa.Column("tenant", sa.String(128), nullable=True),
        sa.Column("user_context", json_type, nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("session_id", name="uq_sessions_session_id"),
        sa.ForeignKeyConstraint(
            ["app_name"], ["apps.name"],
            onupdate="CASCADE", ondelete="CASCADE",
            name="fk_sessions_app_name",
        ),
    )
    op.create_index("idx_sessions_app", "sessions", ["app_name"], unique=False)
    op.create_index("idx_sessions_user", "sessions", ["user_id"], unique=False)
    op.create_index("idx_sessions_active", "sessions", ["last_active_at"], unique=False)
    op.create_index("idx_sessions_expires", "sessions", ["expires_at"], unique=False)

    # ========================================================================
    # messages
    # ========================================================================
    op.create_table(
        "messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("trace_id", sa.String(64), nullable=True),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("content", sa.Text(), nullable=True),
        sa.Column("tool_calls", json_type, nullable=True),
        sa.Column("tool_call_id", sa.String(128), nullable=True),
        sa.Column("actions", json_type, nullable=True),
        sa.Column("tokens_prompt", sa.Integer(), nullable=True),
        sa.Column("tokens_completion", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "role IN ('system','user','assistant','tool')",
            name="chk_messages_role",
        ),
        sa.ForeignKeyConstraint(
            ["session_id"], ["sessions.session_id"], ondelete="CASCADE",
            name="fk_messages_session_id",
        ),
    )
    op.create_index("idx_messages_session", "messages", ["session_id", "id"], unique=False)
    op.create_index("idx_messages_trace", "messages", ["trace_id"], unique=False)
    op.create_index("idx_messages_created", "messages", ["created_at"], unique=False)

    # ========================================================================
    # tool_calls
    # ========================================================================
    op.create_table(
        "tool_calls",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("trace_id", sa.String(64), nullable=False),
        sa.Column("session_id", sa.String(64), nullable=False),
        sa.Column("app_name", sa.String(64), nullable=False),
        sa.Column("user_id", sa.String(128), nullable=True),
        sa.Column("tool_name", sa.String(128), nullable=False),
        sa.Column("semantic_mode", sa.String(16), nullable=False),
        sa.Column("arguments", json_type, nullable=False, server_default="{}"),
        sa.Column("action_type", sa.String(16), nullable=True),
        sa.Column("action_payload", json_type, nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("error_code", sa.String(64), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("external_url", sa.String(1024), nullable=True),
        sa.Column("external_status", sa.Integer(), nullable=True),
        # Phase 5 字段
        sa.Column("model_name", sa.String(64), nullable=True),
        sa.Column("tokens_prompt", sa.Integer(), nullable=True),
        sa.Column("tokens_completion", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_cny", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('ok','error')", name="chk_tool_calls_status"),
    )
    op.create_index("idx_tool_calls_trace", "tool_calls", ["trace_id"], unique=False)
    op.create_index("idx_tool_calls_session", "tool_calls", ["session_id", "id"], unique=False)
    op.create_index("idx_tool_calls_app_tool", "tool_calls", ["app_name", "tool_name"])
    op.create_index("idx_tool_calls_status_time", "tool_calls", ["status", "created_at"])
    op.create_index("idx_tool_calls_user", "tool_calls", ["user_id"], unique=False)

    # ========================================================================
    # audit_log
    # ========================================================================
    op.create_table(
        "audit_log",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("actor_type", sa.String(16), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=True),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("target_type", sa.String(64), nullable=True),
        sa.Column("target_id", sa.String(128), nullable=True),
        sa.Column("payload", json_type, nullable=False, server_default="{}"),
        sa.Column("ip", inet_type, nullable=True),
        sa.Column("user_agent", sa.String(256), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("idx_audit_event_time", "audit_log", ["event_type", "created_at"])
    op.create_index("idx_audit_target", "audit_log", ["target_type", "target_id"])
    op.create_index("idx_audit_actor", "audit_log", ["actor_type", "actor_id"])

    # ========================================================================
    # api_keys
    # ========================================================================
    op.create_table(
        "api_keys",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("name", sa.String(64), nullable=False),
        sa.Column("key_hash", sa.String(64), nullable=False),
        sa.Column("apps", array_type, nullable=False, server_default=array_empty_default),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.UniqueConstraint("name", name="uq_api_keys_name"),
        sa.UniqueConstraint("key_hash", name="uq_api_keys_key_hash"),
    )
    op.create_index("idx_api_keys_hash", "api_keys", ["key_hash"], unique=False)

    # ========================================================================
    # admin_users
    # ========================================================================
    op.create_table(
        "admin_users",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("username", sa.String(64), nullable=False),
        sa.Column("password_hash", sa.String(60), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("username", name="uq_admin_users_username"),
    )

    # ========================================================================
    # openapi_snapshots
    # ========================================================================
    op.create_table(
        "openapi_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("toolset_id", sa.Integer(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("parsed_tools_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("parse_warnings", json_type, nullable=False, server_default="[]"),
        sa.Column("fetched_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.ForeignKeyConstraint(
            ["toolset_id"], ["toolsets.id"], ondelete="CASCADE",
            name="fk_openapi_snapshots_toolset_id",
        ),
    )
    op.create_index(
        "idx_openapi_toolset",
        "openapi_snapshots",
        ["toolset_id", "fetched_at"],
        unique=False,
    )


def downgrade() -> None:
    """删除全部表（逆序）。"""
    op.drop_table("openapi_snapshots")
    op.drop_table("admin_users")
    op.drop_table("api_keys")
    op.drop_table("audit_log")
    op.drop_table("tool_calls")
    op.drop_table("messages")
    op.drop_table("sessions")
    op.drop_table("tools")
    op.drop_table("toolsets")
    op.drop_table("apps")
    op.drop_table("models")
