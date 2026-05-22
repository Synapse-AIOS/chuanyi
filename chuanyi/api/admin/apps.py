"""App 管理 API（Admin Console 后端）。

按 docs/v3/api/admin-api.md §3 实现。

端点：
- GET    /admin/apps          列出所有 app
- GET    /admin/apps/{name}   获取单个 app（含 toolsets）
- POST   /admin/apps          创建 app
- PATCH  /admin/apps/{name}   更新 app
- DELETE /admin/apps/{name}   删除 app（级联删除 toolsets/tools）
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import App, Tool, Toolset

router = APIRouter(prefix="/apps")
logger = get_logger(__name__)


# ============================================================================
# 请求 / 响应模型
# ============================================================================


class AppCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=64)
    description: str | None = None
    model_name: str = Field(..., min_length=1, max_length=64)
    system_prompt: str | None = None
    fallback_chain: list[str] = Field(default_factory=list)
    session_config: dict[str, Any] = Field(default_factory=dict)


class AppUpdate(BaseModel):
    description: str | None = None
    model_name: str | None = None
    system_prompt: str | None = None
    fallback_chain: list[str] | None = None
    session_config: dict[str, Any] | None = None


class ToolsetSummary(BaseModel):
    id: int
    name: str
    source_type: str
    base_url: str
    refresh_status: str
    last_refreshed_at: str | None = None
    tools_count: int = 0
    is_active: bool = True
    """是否激活。停用后下面所有 tools 对 LLM 不可见。"""


class AppResponse(BaseModel):
    name: str
    description: str | None
    model_name: str
    system_prompt: str | None
    fallback_chain: list[str]
    session_config: dict[str, Any]
    toolsets: list[ToolsetSummary] = Field(default_factory=list)


# ============================================================================
# 端点
# ============================================================================


@router.get("", response_model=list[AppResponse])
async def list_apps(session: AsyncSession = Depends(get_session)) -> list[AppResponse]:  # noqa: B008
    """列出所有 app（含简要 toolset 信息）。"""
    stmt = select(App).options(selectinload(App.toolsets).selectinload(Toolset.tools))
    apps = (await session.execute(stmt)).scalars().all()
    return [_app_to_response(app) for app in apps]


@router.get("/{name}", response_model=AppResponse)
async def get_app(
    name: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> AppResponse:
    """获取单个 app。"""
    app = await _load_app(session, name)
    return _app_to_response(app)


@router.post("", response_model=AppResponse, status_code=status.HTTP_201_CREATED)
async def create_app(
    payload: AppCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> AppResponse:
    """创建 app。"""
    # 重名检查
    existing = (
        await session.execute(select(App).where(App.name == payload.name))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "app_exists", "message": f"App '{payload.name}' already exists"},
        )

    app = App(
        name=payload.name,
        description=payload.description,
        model_name=payload.model_name,
        system_prompt=payload.system_prompt,
        fallback_chain=payload.fallback_chain,
        session_config=payload.session_config,
    )
    session.add(app)
    await session.commit()
    await session.refresh(app)
    logger.info("app_created", app_name=app.name)
    return _app_to_response(app, toolsets=[])


@router.patch("/{name}", response_model=AppResponse)
async def update_app(
    name: str,
    payload: AppUpdate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> AppResponse:
    """更新 app。"""
    app = await _load_app(session, name)
    data = payload.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(app, key, value)
    await session.commit()
    await session.refresh(app)
    logger.info("app_updated", app_name=app.name, fields=list(data.keys()))
    return _app_to_response(app)


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_app(
    name: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    """删除 app（级联删除 toolsets/tools）。"""
    app = await _load_app(session, name)
    await session.delete(app)
    await session.commit()
    logger.info("app_deleted", app_name=name)


# ============================================================================
# 辅助
# ============================================================================


async def _load_app(session: AsyncSession, name: str) -> App:
    stmt = (
        select(App)
        .where(App.name == name)
        .options(selectinload(App.toolsets).selectinload(Toolset.tools))
    )
    app = (await session.execute(stmt)).scalar_one_or_none()
    if app is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "app_not_found", "message": f"App '{name}' not found"},
        )
    return app


def _app_to_response(app: App, toolsets: list[ToolsetSummary] | None = None) -> AppResponse:
    if toolsets is None:
        toolsets = [
            ToolsetSummary(
                id=ts.id,
                name=ts.name,
                source_type=ts.source_type,
                base_url=ts.base_url,
                refresh_status=ts.refresh_status,
                last_refreshed_at=(
                    ts.last_refreshed_at.isoformat() if ts.last_refreshed_at else None
                ),
                tools_count=len(ts.tools) if ts.tools is not None else 0,
                is_active=ts.is_active,
            )
            for ts in (app.toolsets or [])
        ]
    return AppResponse(
        name=app.name,
        description=app.description,
        model_name=app.model_name,
        system_prompt=app.system_prompt,
        fallback_chain=list(app.fallback_chain or []),
        session_config=dict(app.session_config or {}),
        toolsets=toolsets,
    )


# ============================================================================
# Toolset / Tool 激活停用开关（v0.3）
# ============================================================================
# 跟"删除"区分：停用是临时关闭，可随时恢复，记录依然存在；删除是永久销毁。
# 跟 tools.ignored 区分：ignored 是开发者在 OpenAPI x-cy-ignored=true 永久忽略，
# is_active 是运营在 Console 上手动停用，可随时恢复，可附原因。
# 加载 LLM tools 时三道过滤：toolset.is_active=true AND tool.is_active=true AND tool.ignored=false


class ToolsetActivePatch(BaseModel):
    is_active: bool


class ToolListItem(BaseModel):
    id: int
    operation_id: str
    method: str
    path: str
    summary: str | None = None
    semantic_mode: str
    ignored: bool
    is_active: bool
    inactive_reason: str | None = None


@router.get("/{app_name}/toolsets/{toolset_id}/tools", response_model=list[ToolListItem])
async def list_toolset_tools(
    app_name: str,
    toolset_id: int,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[ToolListItem]:
    """列该 toolset 下所有 tools，含 active/inactive 状态。"""
    stmt = (
        select(Tool)
        .join(Toolset, Tool.toolset_id == Toolset.id)
        .where(Toolset.app_name == app_name, Toolset.id == toolset_id)
        .order_by(Tool.is_active.desc(), Tool.method.asc(), Tool.path.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    return [
        ToolListItem(
            id=t.id,
            operation_id=t.operation_id,
            method=t.method,
            path=t.path,
            summary=t.summary,
            semantic_mode=t.semantic_mode,
            ignored=t.ignored,
            is_active=t.is_active,
            inactive_reason=t.inactive_reason,
        )
        for t in rows
    ]


@router.patch("/{app_name}/toolsets/{toolset_id}/active", response_model=dict[str, Any])
async def set_toolset_active(
    app_name: str,
    toolset_id: int,
    payload: ToolsetActivePatch,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict[str, Any]:
    """停用/激活整个 toolset。停用后下面所有 tools 对 LLM 不可见。"""
    ts = (
        await session.execute(
            select(Toolset).where(Toolset.app_name == app_name, Toolset.id == toolset_id)
        )
    ).scalar_one_or_none()
    if ts is None:
        raise HTTPException(status_code=404, detail={"code": "toolset_not_found"})

    ts.is_active = payload.is_active
    await session.commit()
    logger.info(
        "toolset_active_changed",
        app=app_name,
        toolset=ts.name,
        is_active=payload.is_active,
    )

    # 立即 reload registry，否则 chat 还会看到旧状态
    try:
        from chuanyi.registry.tool_store import get_registry
        await get_registry().reload(session)
    except Exception:  # noqa: BLE001
        logger.exception("registry_reload_after_toolset_active_failed")

    return {"toolset_id": ts.id, "is_active": ts.is_active}


class ToolActivePatch(BaseModel):
    is_active: bool
    inactive_reason: str | None = None
    """停用时选填，便于团队协作；激活时这个字段被清空。"""


@router.patch(
    "/{app_name}/toolsets/{toolset_id}/tools/{tool_id}/active",
    response_model=dict[str, Any],
)
async def set_tool_active(
    app_name: str,
    toolset_id: int,
    tool_id: int,
    payload: ToolActivePatch,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict[str, Any]:
    """停用/激活单个 tool。停用时可附原因。"""
    stmt = (
        select(Tool)
        .join(Toolset, Tool.toolset_id == Toolset.id)
        .where(
            Toolset.app_name == app_name,
            Toolset.id == toolset_id,
            Tool.id == tool_id,
        )
    )
    tool = (await session.execute(stmt)).scalar_one_or_none()
    if tool is None:
        raise HTTPException(status_code=404, detail={"code": "tool_not_found"})

    tool.is_active = payload.is_active
    # 激活时清空原因；停用时若给了原因就写上
    if payload.is_active:
        tool.inactive_reason = None
    elif payload.inactive_reason is not None:
        tool.inactive_reason = payload.inactive_reason.strip()[:500] or None

    await session.commit()
    logger.info(
        "tool_active_changed",
        app=app_name,
        operation_id=tool.operation_id,
        is_active=payload.is_active,
        reason=tool.inactive_reason,
    )

    # 立即 reload registry
    try:
        from chuanyi.registry.tool_store import get_registry
        await get_registry().reload(session)
    except Exception:  # noqa: BLE001
        logger.exception("registry_reload_after_tool_active_failed")

    return {
        "tool_id": tool.id,
        "operation_id": tool.operation_id,
        "is_active": tool.is_active,
        "inactive_reason": tool.inactive_reason,
    }
