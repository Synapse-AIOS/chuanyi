"""OpenAPI 导入向导 API。

按 docs/v3/api/admin-api.md §5 实现。

3 步导入向导：
1. POST /admin/openapi/parse   解析 OpenAPI（不入库），返回工具列表 + warnings 让前端选/编辑
2. POST /admin/openapi/import  把选中的工具写入 DB（覆盖式）
3. GET  /admin/openapi/snapshots/{toolset_id}  查看历史快照
"""

from __future__ import annotations

from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.registry.openapi_importer import import_openapi
from chuanyi.registry.openapi_parser import (
    fetch_openapi,
    parse_openapi,
)
from chuanyi.registry.tool_store import get_registry
from chuanyi.storage.db import get_session
from chuanyi.storage.models import OpenApiSnapshot

router = APIRouter(prefix="/openapi")
logger = get_logger(__name__)


# ============================================================================
# 请求 / 响应模型
# ============================================================================


def _strip_url(v: str | None) -> str | None:
    """兜底去掉 URL 前后空白（修用户粘贴时带空格的坑，导致 fetch 404）。"""
    if v is None:
        return None
    return v.strip() or None


class ParseRequest(BaseModel):
    source_type: Literal["openapi_url", "openapi_file", "openapi_inline"]
    source_url: str | None = None
    source_path: str | None = None
    content: str | None = None
    timeout_seconds: int = Field(default=10, ge=1, le=120)

    _strip_source_url = field_validator("source_url")(_strip_url)
    _strip_source_path = field_validator("source_path")(_strip_url)


class ParseToolEntry(BaseModel):
    operation_id: str
    method: str
    path: str
    summary: str | None
    description: str | None
    semantic_mode: str
    title: str | None
    render: str | None
    chart_type: str | None
    open_in: str | None
    ignored: bool
    parse_warnings: list[str] = Field(default_factory=list)


class ParseWarningEntry(BaseModel):
    level: str
    message: str
    operation_id: str | None = None
    field_path: str | None = None


class ParseResponse(BaseModel):
    info: dict[str, Any]
    servers: list[str]
    tools: list[ParseToolEntry]
    warnings: list[ParseWarningEntry]
    errors: list[ParseWarningEntry]
    raw_content_sha256: str
    raw_content: str
    """前端拿这个原始文本在「导入」一步回传，避免重新拉取造成漂移。"""


class ImportRequest(BaseModel):
    app_name: str = Field(..., min_length=1, max_length=64)
    toolset_name: str = Field(..., min_length=1, max_length=64)
    raw_content: str
    source_type: Literal["openapi_url", "openapi_file", "openapi_inline"]
    source_url: str | None = None
    source_path: str | None = None
    base_url: str = Field(..., min_length=1)
    auth_config: dict[str, Any] | None = None
    identity_passthrough: dict[str, str] | None = None
    timeout_seconds: int = Field(default=10, ge=1, le=120)
    selected_operations: list[str] | None = None
    operation_overrides: dict[str, dict[str, Any]] | None = None

    _strip_source_url = field_validator("source_url")(_strip_url)
    _strip_source_path = field_validator("source_path")(_strip_url)

    @field_validator("base_url")
    @classmethod
    def _strip_base_url(cls, v: str) -> str:
        return v.strip()


class ImportResponse(BaseModel):
    toolset_id: int
    imported_count: int
    skipped_count: int
    errors: list[str]


class SnapshotResponse(BaseModel):
    id: int
    toolset_id: int
    sha256: str
    parsed_tools_count: int
    created_at: str
    parse_warnings: list[dict[str, Any]]


# ============================================================================
# 端点
# ============================================================================


@router.post("/parse", response_model=ParseResponse)
async def parse_openapi_endpoint(payload: ParseRequest) -> ParseResponse:
    """解析 OpenAPI（不入库）。"""
    try:
        raw_content = await fetch_openapi(
            source_type=payload.source_type,
            source_url=payload.source_url,
            source_path=payload.source_path,
            content=payload.content,
            timeout=payload.timeout_seconds,
        )
    except Exception as exc:  # noqa: BLE001
        logger.warning("openapi_fetch_failed", source=payload.source_type, error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "openapi_fetch_failed",
                "message": f"获取 OpenAPI 文档失败：{exc}",
            },
        ) from exc

    # parse 阶段还不知道 toolset/app/base_url，传占位值；
    # 真正写入 DB 在 /import 端点重新解析时按用户填的值赋值。
    try:
        result = parse_openapi(
            raw_content,
            toolset_name="__preview__",
            app_name="__preview__",
            base_url="",
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("openapi_parse_failed", source=payload.source_type)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "openapi_parse_failed",
                "message": f"OpenAPI 解析失败：{exc}",
                "next_step": "确认是合法的 OpenAPI 3.x；ChuanYi 不支持 Swagger 2.0。",
            },
        ) from exc

    import hashlib

    sha256 = hashlib.sha256(raw_content.encode("utf-8")).hexdigest()

    return ParseResponse(
        info=result.info,
        servers=result.servers,
        tools=[
            ParseToolEntry(
                operation_id=t.operation_id,
                method=t.method,
                path=t.path,
                summary=t.summary,
                description=t.description,
                semantic_mode=t.semantic_mode,
                title=t.title,
                render=t.render,
                chart_type=t.chart_type,
                open_in=t.open_in,
                ignored=t.ignored,
                parse_warnings=list(t.parse_warnings or []),
            )
            for t in result.tools
        ],
        warnings=[
            ParseWarningEntry(
                level=w.level,
                message=w.message,
                operation_id=w.operation_id,
                field_path=w.field_path,
            )
            for w in result.warnings
        ],
        errors=[
            ParseWarningEntry(
                level=e.level,
                message=e.message,
                operation_id=e.operation_id,
                field_path=e.field_path,
            )
            for e in result.errors
        ],
        raw_content_sha256=sha256,
        raw_content=raw_content,
    )


@router.post("/import", response_model=ImportResponse)
async def import_openapi_endpoint(
    payload: ImportRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ImportResponse:
    """导入 OpenAPI 到 DB。"""
    # 重新解析（防止前端篡改）
    parse_result = parse_openapi(
        payload.raw_content,
        toolset_name=payload.toolset_name,
        app_name=payload.app_name,
        base_url=payload.base_url,
        auth_config=payload.auth_config,
        identity_passthrough=payload.identity_passthrough,
        timeout_seconds=payload.timeout_seconds,
    )

    if parse_result.has_errors() and not parse_result.tools:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "openapi_parse_failed",
                "message": "OpenAPI 解析失败",
                "errors": [e.message for e in parse_result.errors],
            },
        )

    selected = (
        set(payload.selected_operations)
        if payload.selected_operations is not None
        else None
    )

    try:
        summary = await import_openapi(
            session=session,
            app_name=payload.app_name,
            toolset_name=payload.toolset_name,
            raw_content=payload.raw_content,
            parse_result=parse_result,
            source_type=payload.source_type,
            source_url=payload.source_url,
            source_path=payload.source_path,
            base_url=payload.base_url,
            auth_config=payload.auth_config,
            identity_passthrough=payload.identity_passthrough,
            timeout_seconds=payload.timeout_seconds,
            selected_operations=selected,
            operation_overrides=payload.operation_overrides,
        )
    except Exception as exc:  # noqa: BLE001
        await session.rollback()
        logger.exception(
            "openapi_import_failed",
            app=payload.app_name,
            toolset=payload.toolset_name,
        )
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "openapi_import_failed",
                "message": f"导入失败：{exc}",
            },
        ) from exc

    # Sprint 2.4.A：导入后立刻 reload Tool Registry，让新工具立刻可用
    try:
        await get_registry().reload(session)
    except Exception:  # noqa: BLE001
        logger.exception("registry_reload_after_import_failed")

    return ImportResponse(**summary.to_dict())


@router.get("/snapshots/{toolset_id}", response_model=list[SnapshotResponse])
async def list_snapshots(
    toolset_id: int,
    limit: int = 20,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[SnapshotResponse]:
    """列出某 toolset 的历史快照（按时间倒序）。"""
    stmt = (
        select(OpenApiSnapshot)
        .where(OpenApiSnapshot.toolset_id == toolset_id)
        .order_by(desc(OpenApiSnapshot.id))
        .limit(limit)
    )
    snapshots = (await session.execute(stmt)).scalars().all()
    return [
        SnapshotResponse(
            id=s.id,
            toolset_id=s.toolset_id,
            sha256=s.sha256,
            parsed_tools_count=s.parsed_tools_count or 0,
            created_at=s.created_at.isoformat() if s.created_at else "",
            parse_warnings=list(s.parse_warnings or []),
        )
        for s in snapshots
    ]
