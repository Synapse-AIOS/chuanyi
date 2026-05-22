"""自定义 Python 脚本上传 + 版本管理 API。

按 docs/v4/05-Python扩展.md §5 实现：
- GET    /admin/scripts                列出所有脚本（含版本数 + active 版本号）
- GET    /admin/scripts/{id}           脚本详情（含版本列表）
- GET    /admin/scripts/{id}/versions/{ver}  某个版本的内容
- POST   /admin/scripts                创建（首次上传）—— 返回 script_id + v1
- POST   /admin/scripts/{id}/versions  追加新版本（v2、v3...）+ 自动设为 active
- PATCH  /admin/scripts/{id}/active    切换 active 版本（version 号）
- POST   /admin/scripts/{id}/test      直接调 CustomPythonExecutor 跑一次（不入审计）
- DELETE /admin/scripts/{id}           删除（级联删 versions）
"""

from __future__ import annotations

import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import desc, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import Script, ScriptVersion

router = APIRouter(prefix="/scripts")
logger = get_logger(__name__)


# ============================================================================
# 响应 / 请求模型
# ============================================================================


class ScriptVersionEntry(BaseModel):
    id: int
    version: int
    note: str | None
    chuanyi_meta: dict[str, Any]
    created_by: str | None
    created_at: str


class ScriptEntry(BaseModel):
    id: int
    name: str
    description: str | None
    enabled: bool
    active_version: int | None
    """active 版本号（不是 id）"""
    timeout_seconds: int
    versions_count: int
    latest_version: int | None
    updated_at: str


class ScriptDetail(ScriptEntry):
    versions: list[ScriptVersionEntry]


class ScriptCreate(BaseModel):
    name: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_\-]+$")
    description: str | None = None
    timeout_seconds: int = Field(default=30, ge=1, le=600)
    content: str = Field(min_length=1)
    """v1 的源码。"""
    note: str | None = None


class VersionAdd(BaseModel):
    content: str = Field(min_length=1)
    note: str | None = None
    set_active: bool = True


class ActivateRequest(BaseModel):
    version: int = Field(ge=1)


class ScriptTestRequest(BaseModel):
    args: dict[str, Any] = Field(default_factory=dict)
    user_context: dict[str, Any] = Field(default_factory=dict)


# ============================================================================
# 辅助
# ============================================================================


_META_RE = re.compile(r'^__chuanyi_(\w+)__\s*=\s*([^\n]+)$', re.MULTILINE)


def _parse_chuanyi_meta(content: str) -> dict[str, Any]:
    """提取脚本里 __chuanyi_name__ / __chuanyi_description__ 等 dunder。"""
    out: dict[str, Any] = {}
    for m in _META_RE.finditer(content):
        key, raw = m.group(1), m.group(2).strip()
        # 去掉引号
        if (raw.startswith('"') and raw.endswith('"')) or (raw.startswith("'") and raw.endswith("'")):
            raw = raw[1:-1]
        out[key] = raw
    return out


async def _entry_from_db(s: Script, session: AsyncSession) -> ScriptEntry:
    versions = (
        await session.execute(
            select(ScriptVersion)
            .where(ScriptVersion.script_id == s.id)
            .order_by(desc(ScriptVersion.version))
        )
    ).scalars().all()
    active_ver = None
    if s.active_version_id:
        active = next((v for v in versions if v.id == s.active_version_id), None)
        if active:
            active_ver = active.version
    return ScriptEntry(
        id=s.id,
        name=s.name,
        description=s.description,
        enabled=s.enabled,
        active_version=active_ver,
        timeout_seconds=s.timeout_seconds,
        versions_count=len(versions),
        latest_version=versions[0].version if versions else None,
        updated_at=s.updated_at.isoformat() if s.updated_at else "",
    )


# ============================================================================
# 端点
# ============================================================================


@router.get("", response_model=list[ScriptEntry])
async def list_scripts(
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[ScriptEntry]:
    rows = (await session.execute(select(Script).order_by(Script.name))).scalars().all()
    return [await _entry_from_db(s, session) for s in rows]


@router.get("/{script_id}", response_model=ScriptDetail)
async def get_script(
    script_id: int,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ScriptDetail:
    s = (
        await session.execute(
            select(Script)
            .where(Script.id == script_id)
            .options(selectinload(Script.versions))
        )
    ).scalar_one_or_none()
    if s is None:
        raise HTTPException(status_code=404, detail={"code": "script_not_found"})
    base = (await _entry_from_db(s, session)).model_dump()
    return ScriptDetail(
        **base,
        versions=[
            ScriptVersionEntry(
                id=v.id,
                version=v.version,
                note=v.note,
                chuanyi_meta=v.chuanyi_meta or {},
                created_by=v.created_by,
                created_at=v.created_at.isoformat() if v.created_at else "",
            )
            for v in sorted(s.versions, key=lambda x: -x.version)
        ],
    )


@router.get("/{script_id}/versions/{version}")
async def get_version_content(
    script_id: int,
    version: int,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict[str, Any]:
    v = (
        await session.execute(
            select(ScriptVersion).where(
                ScriptVersion.script_id == script_id,
                ScriptVersion.version == version,
            )
        )
    ).scalar_one_or_none()
    if v is None:
        raise HTTPException(status_code=404, detail={"code": "version_not_found"})
    return {
        "id": v.id,
        "version": v.version,
        "content": v.content,
        "chuanyi_meta": v.chuanyi_meta or {},
        "note": v.note,
        "created_at": v.created_at.isoformat() if v.created_at else "",
    }


@router.post("", response_model=ScriptDetail, status_code=status.HTTP_201_CREATED)
async def create_script(
    payload: ScriptCreate,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ScriptDetail:
    # 重名检查
    existing = (
        await session.execute(select(Script).where(Script.name == payload.name))
    ).scalar_one_or_none()
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={"code": "script_exists", "message": f"Script '{payload.name}' 已存在"},
        )

    script = Script(
        name=payload.name,
        description=payload.description,
        enabled=True,
        timeout_seconds=payload.timeout_seconds,
    )
    session.add(script)
    await session.flush()

    v = ScriptVersion(
        script_id=script.id,
        version=1,
        content=payload.content,
        chuanyi_meta=_parse_chuanyi_meta(payload.content),
        note=payload.note or "v1（首版）",
    )
    session.add(v)
    await session.flush()

    script.active_version_id = v.id
    await session.commit()

    logger.info("script_created", name=payload.name, script_id=script.id)
    return await get_script(script_id=script.id, session=session)


@router.post("/{script_id}/versions", response_model=ScriptDetail)
async def add_version(
    script_id: int,
    payload: VersionAdd,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ScriptDetail:
    s = (await session.execute(select(Script).where(Script.id == script_id))).scalar_one_or_none()
    if s is None:
        raise HTTPException(status_code=404, detail={"code": "script_not_found"})

    # 找最大 version + 1
    max_v = (
        await session.execute(
            select(ScriptVersion.version)
            .where(ScriptVersion.script_id == script_id)
            .order_by(desc(ScriptVersion.version))
            .limit(1)
        )
    ).scalar_one_or_none() or 0

    v = ScriptVersion(
        script_id=script_id,
        version=max_v + 1,
        content=payload.content,
        chuanyi_meta=_parse_chuanyi_meta(payload.content),
        note=payload.note or f"v{max_v + 1}",
    )
    session.add(v)
    await session.flush()

    if payload.set_active:
        s.active_version_id = v.id

    await session.commit()
    logger.info("script_version_added", script_id=script_id, version=v.version)
    return await get_script(script_id=script_id, session=session)


@router.patch("/{script_id}/active", response_model=ScriptDetail)
async def activate_version(
    script_id: int,
    payload: ActivateRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ScriptDetail:
    v = (
        await session.execute(
            select(ScriptVersion).where(
                ScriptVersion.script_id == script_id,
                ScriptVersion.version == payload.version,
            )
        )
    ).scalar_one_or_none()
    if v is None:
        raise HTTPException(status_code=404, detail={"code": "version_not_found"})

    await session.execute(
        update(Script).where(Script.id == script_id).values(active_version_id=v.id)
    )
    await session.commit()
    return await get_script(script_id=script_id, session=session)


@router.post("/{script_id}/test")
async def test_script(
    script_id: int,
    payload: ScriptTestRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> dict[str, Any]:
    """用 CustomPythonExecutor 跑一次 active 版本，返回 Action 或错误。"""
    s = (
        await session.execute(
            select(Script)
            .where(Script.id == script_id)
            .options(selectinload(Script.versions))
        )
    ).scalar_one_or_none()
    if s is None:
        raise HTTPException(status_code=404, detail={"code": "script_not_found"})
    if not s.active_version_id:
        raise HTTPException(status_code=400, detail={"code": "no_active_version"})

    active = next((v for v in s.versions if v.id == s.active_version_id), None)
    if active is None:
        raise HTTPException(status_code=400, detail={"code": "no_active_version"})

    # 临时构造 ToolMeta + ExecutionContext 调 CustomPythonExecutor
    from chuanyi.modes.tool.base import ExecutionContext, ToolExecutionError
    from chuanyi.modes.tool.custom_python.manager import CustomPythonExecutor
    from chuanyi.schemas.tool import ToolMeta

    fake_tool = ToolMeta(
        operation_id=s.name,
        method="POST",
        path=f"/scripts/{s.name}",
        description=s.description or "",
        semantic_mode="tool",
        executor="custom_python",
        executor_config={
            "script_inline": active.content,
            "timeout": s.timeout_seconds,
        },
        toolset_name="__test__",
        app_name="__test__",
        base_url="",
    )

    ctx = ExecutionContext(
        tool=fake_tool,
        args=payload.args,
        user_context=payload.user_context,
        trace_id=f"test_script_{script_id}_v{active.version}",
    )

    try:
        action = await CustomPythonExecutor().run(ctx)
        return {
            "ok": True,
            "version": active.version,
            "action": action.model_dump(mode="json", exclude_none=True),
        }
    except ToolExecutionError as exc:
        return {
            "ok": False,
            "version": active.version,
            "error_code": exc.code,
            "error_message": str(exc),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "version": active.version,
            "error_code": "internal_error",
            "error_message": str(exc),
        }


@router.delete("/{script_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_script(
    script_id: int,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    s = (await session.execute(select(Script).where(Script.id == script_id))).scalar_one_or_none()
    if s is None:
        raise HTTPException(status_code=404, detail={"code": "script_not_found"})
    await session.delete(s)
    await session.commit()
