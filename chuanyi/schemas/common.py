"""通用响应 schema。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    dependencies: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    """统一错误响应（按 v3/api/chat-api.md §7.3）。"""

    code: str
    message: str
    details: dict[str, Any] | None = None
    trace_id: str | None = None


class PaginatedResponse(BaseModel):
    """分页响应基类。"""

    items: list[Any]
    next_cursor: str | None = None
    has_more: bool = False
    total: int | None = None
