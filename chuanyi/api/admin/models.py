"""模型管理 admin API —— 单一 source of truth。

设计：
- GET /admin/models?status=all|active|configured  ← 唯一列表入口，所有用模型的页面都调它
- POST /admin/models/{name}/test                   ← 重测连接
- POST /admin/models/{name}/activate               ← 激活（运营手动）
- POST /admin/models/{name}/deactivate             ← 停用
- DELETE /admin/models/{name}                      ← 删除（确认 App 不再引用）

状态机:
  未配置 (unconfigured) : last_test_status IS NULL 或 'failed'
  已配置 (configured)   : last_test_status='ok' AND is_active=false
  已激活 (active)       : is_active=true AND last_test_status='ok'

Playground / App 创建等"功能区"只显示 status='active'，避免选错。
模型配置页（/setup）显示全部，带状态徽章，可手动激活/停用。
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import App, Model

logger = get_logger(__name__)

router = APIRouter(prefix="/models")


# ─────────────────────── Schema ───────────────────────


class ModelEntry(BaseModel):
    """模型行，所有页面共用。"""

    name: str
    provider: str
    model_id: str
    base_url: str | None = None
    api_key_env: str | None = None
    description: str | None = None

    # 状态机字段（v0.2.1）
    is_active: bool = False
    last_tested_at: datetime | None = None
    last_test_status: Literal["ok", "failed"] | None = None
    last_test_error: str | None = None

    # 派生
    status_label: Literal["unconfigured", "configured", "active"] = "unconfigured"
    used_by_apps: list[str] = []  # 哪些 App 在用 → 删除/停用要警告


def _derive_status(m: Model) -> str:
    if m.is_active and m.last_test_status == "ok":
        return "active"
    if m.last_test_status == "ok":
        return "configured"
    return "unconfigured"


async def _to_entry(session: AsyncSession, m: Model) -> ModelEntry:
    # 反查"哪些 app 在用"
    apps_using = (
        await session.execute(select(App.name).where(App.model_name == m.name))
    ).scalars().all()
    return ModelEntry(
        name=m.name,
        provider=m.provider,
        model_id=m.model_id,
        base_url=m.base_url,
        api_key_env=m.api_key_env,
        description=m.description,
        is_active=m.is_active,
        last_tested_at=m.last_tested_at,
        last_test_status=m.last_test_status,  # type: ignore[arg-type]
        last_test_error=m.last_test_error,
        status_label=_derive_status(m),  # type: ignore[arg-type]
        used_by_apps=list(apps_using),
    )


# ─────────────────────── Endpoints ───────────────────────


@router.get("", response_model=list[ModelEntry])
async def list_models(
    status_filter: Literal["all", "active", "configured"] = "all",
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[ModelEntry]:
    """列出模型（所有用模型的地方都调这里）。

    Query 参数 `status_filter` (key=status):
      - all (默认): 全部模型，模型管理页用
      - active: 已激活的（is_active=true 且测试通过），Playground / App 创建用
      - configured: 已配置但未激活的，运维想看哪些可以"晋升"

    URL 兼容：?status=active 也支持（FastAPI 自动绑定）。
    """
    stmt = select(Model).order_by(Model.is_active.desc(), Model.name.asc())
    if status_filter == "active":
        stmt = stmt.where(Model.is_active.is_(True), Model.last_test_status == "ok")
    elif status_filter == "configured":
        stmt = stmt.where(Model.is_active.is_(False), Model.last_test_status == "ok")

    rows = (await session.execute(stmt)).scalars().all()
    return [await _to_entry(session, m) for m in rows]


# 给前端一个把 ?status=active 自动映射的接口（FastAPI 用 alias）
@router.get("/list", response_model=list[ModelEntry], include_in_schema=False)
async def list_models_alias(
    status: Literal["all", "active", "configured"] = "all",
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[ModelEntry]:
    return await list_models(status_filter=status, session=session)  # type: ignore[arg-type]


# ─────────────── 单个模型操作 ───────────────


class TestRequest(BaseModel):
    timeout_seconds: int = 15


class TestResponse(BaseModel):
    ok: bool
    duration_ms: int
    error_code: str | None = None
    error_message: str | None = None


@router.post("/{name}/test", response_model=TestResponse)
async def test_model(
    name: str,
    payload: TestRequest = TestRequest(),  # noqa: B008
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> TestResponse:
    """重新测试模型连接，更新 last_test_* 字段。

    内部走 setup.test_connection 的同款逻辑（不重复实现，复用现成）。
    """
    m = (await session.execute(select(Model).where(Model.name == name))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="model_not_found")

    # 复用 setup 的测试逻辑
    from chuanyi.api.admin.setup import _run_test_connection  # type: ignore

    api_key = os.environ.get(m.api_key_env) if m.api_key_env else None
    started = datetime.now(timezone.utc)
    res = await _run_test_connection(
        provider=m.provider,
        model_id=m.model_id,
        base_url=m.base_url or "",
        api_key=api_key or "",
        timeout_seconds=payload.timeout_seconds,
    )
    duration_ms = int((datetime.now(timezone.utc) - started).total_seconds() * 1000)

    # 更新状态
    m.last_tested_at = started
    if res.ok:
        m.last_test_status = "ok"
        m.last_test_error = None
    else:
        m.last_test_status = "failed"
        m.last_test_error = (res.error_message or res.error_code or "unknown")[:500]
    await session.commit()
    logger.info("model_tested", name=name, ok=res.ok, ms=duration_ms)
    return TestResponse(
        ok=res.ok,
        duration_ms=duration_ms,
        error_code=res.error_code,
        error_message=res.error_message,
    )


# v0.3：原 GET /admin/models/active 已删除
# 多激活语义下"返单个"概念不存在；用 /admin/models/list?status=active 返所有


@router.post("/{name}/activate", response_model=ModelEntry)
async def activate_model(
    name: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ModelEntry:
    """激活模型 —— v0.3 多激活语义。

    多个模型可同时 active；App 自由选哪个 model。
    激活前必须 last_test_status='ok'。
    """
    m = (await session.execute(select(Model).where(Model.name == name))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="model_not_found")
    if m.last_test_status != "ok":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": "not_tested_ok",
                "message": "激活前请先点【测试】并通过",
            },
        )

    m.is_active = True
    await session.commit()
    logger.info("model_activated", name=name)

    # 注册到 LLM Gateway（chat 直调时确保已注册）
    try:
        from chuanyi.llm.gateway import get_gateway
        gateway = get_gateway()
        if m.name not in gateway.list_models():
            gateway.register(m)
    except Exception:  # noqa: BLE001
        logger.exception("gateway_register_after_activate_failed", name=name)

    return await _to_entry(session, m)


@router.post("/{name}/deactivate", response_model=ModelEntry)
async def deactivate_model(
    name: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ModelEntry:
    """停用唯一激活模型。

    停用后：
      - is_active=false → 全局 0 个激活
      - chat 调用会被 chat.py 拦截返 503 no_active_model
      - 控制台所有"使用模型的地方"显示"未激活"提示
    所以这等于"暂停服务"。运营要恢复，再次激活同一个或换一个模型。
    """
    m = (await session.execute(select(Model).where(Model.name == name))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="model_not_found")
    if not m.is_active:
        return await _to_entry(session, m)
    m.is_active = False
    await session.commit()
    apps_using = (
        await session.execute(select(App.name).where(App.model_name == m.name))
    ).scalars().all()
    logger.warning(
        "model_deactivated_no_active",
        name=name,
        affected_apps=list(apps_using),
        note="全局 0 个激活模型，chat 已暂停",
    )
    return await _to_entry(session, m)


@router.delete("/{name}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_model(
    name: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> None:
    """删除模型。如果还有 App 引用就拒绝（防止破坏 chat 流量）。"""
    m = (await session.execute(select(Model).where(Model.name == name))).scalar_one_or_none()
    if m is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="model_not_found")
    apps_using = (
        await session.execute(select(App.name).where(App.model_name == m.name))
    ).scalars().all()
    if apps_using:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "code": "model_in_use",
                "message": f"还有 App 引用此模型: {list(apps_using)}。请先把 App 切到别的 model。",
            },
        )
    await session.delete(m)
    await session.commit()
    logger.info("model_deleted", name=name)


# ============================================================================
# /admin/models/sync-ollama —— 把"DB 里有的"和"本机 Ollama 实装的"对账
# ============================================================================
#
# 设计：
#   GET  /admin/models/sync-ollama  → 返 diff（不写）
#   POST /admin/models/sync-ollama  → 应用 diff（注册新发现 / 删孤立 / 合并重复）
#
# 解决用户反馈的 3 个问题：
#   1. 模型管理页看不到本机已装的 Ollama 模型 → diff 把这些标 "new"
#   2. DB 有"已删除的 Ollama tag" 引用 → diff 标 "orphan"
#   3. 同一 model_id 多条 DB 行 → diff 标 "duplicate"
# ============================================================================


class SyncOllamaItem(BaseModel):
    """同步对账的一行。"""

    tag: str | None = None
    """Ollama 实装的 tag（orphan 项为 None，因为本机没了）。"""
    kind: Literal["synced", "new", "orphan", "duplicate"]
    """
    synced    : 1 个 DB 行 ↔ 1 个 Ollama tag，对得上
    new       : 本机有 Ollama tag，DB 没注册
    orphan    : DB 有行，但 Ollama 已经删了对应 tag
    duplicate : 同一 (base_url, model_id) 在 DB 有 2+ 行（旧数据，005 之前）
    """
    suggested_name: str | None = None
    """new 时给的建议名（统一 slug 规则）。"""
    db_rows: list[ModelEntry] = []
    """该项关联的 DB 行（synced=1 / new=0 / orphan>=1 / duplicate>=2）。"""


class SyncOllamaResponse(BaseModel):
    ollama_running: bool
    ollama_base_url: str
    items: list[SyncOllamaItem]
    summary: dict[str, int]
    """{synced, new, orphan, duplicate} 计数。"""


@router.get("/sync-ollama", response_model=SyncOllamaResponse)
async def sync_ollama_preview(
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> SyncOllamaResponse:
    """对账：返本机 Ollama vs DB 的 diff，不写。"""
    from chuanyi.recommendations.detector import _probe_ollama
    from chuanyi.recommendations.ollama_slug import (
        OLLAMA_BASE_URL,
        OLLAMA_PROVIDER,
        ollama_tag_to_model_name,
    )

    probe = await _probe_ollama(timeout=2.0)
    ollama_tags: set[str] = set(probe.get("models", []) or [])
    running = bool(probe.get("running"))

    # DB 中所有走本地 Ollama endpoint 的行
    rows = (
        await session.execute(
            select(Model).where(
                Model.provider == OLLAMA_PROVIDER,
                Model.base_url == OLLAMA_BASE_URL,
            )
        )
    ).scalars().all()
    # 按 model_id（=tag）分组
    by_tag: dict[str, list[Model]] = {}
    for m in rows:
        by_tag.setdefault(m.model_id, []).append(m)

    items: list[SyncOllamaItem] = []
    counts = {"synced": 0, "new": 0, "orphan": 0, "duplicate": 0}

    # 1. 本机有 + DB 有
    for tag in sorted(ollama_tags):
        db_rows = by_tag.get(tag, [])
        if len(db_rows) == 1:
            kind = "synced"
        elif len(db_rows) == 0:
            kind = "new"
        else:
            kind = "duplicate"
        counts[kind] += 1
        items.append(
            SyncOllamaItem(
                tag=tag,
                kind=kind,  # type: ignore[arg-type]
                suggested_name=ollama_tag_to_model_name(tag) if kind == "new" else None,
                db_rows=[await _to_entry(session, m) for m in db_rows],
            )
        )

    # 2. DB 有 + 本机没有 → orphan
    for tag, db_rows in by_tag.items():
        if tag in ollama_tags:
            continue
        counts["orphan"] += 1
        items.append(
            SyncOllamaItem(
                tag=None,
                kind="orphan",
                db_rows=[await _to_entry(session, m) for m in db_rows],
            )
        )

    return SyncOllamaResponse(
        ollama_running=running,
        ollama_base_url=OLLAMA_BASE_URL,
        items=items,
        summary=counts,
    )


class SyncOllamaApplyRequest(BaseModel):
    register_tags: list[str] = []
    """要注册成新 Model 的 Ollama tag。"""
    delete_names: list[str] = []
    """要从 DB 删的 Model name（孤立或重复）。"""


class SyncOllamaApplyResponse(BaseModel):
    registered: list[str] = []
    """成功注册的 model name。"""
    deleted: list[str] = []
    skipped: list[dict[str, str]] = []
    """{name, reason}，比如"被 App 引用不能删"。"""


@router.post("/sync-ollama", response_model=SyncOllamaApplyResponse)
async def sync_ollama_apply(
    req: SyncOllamaApplyRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> SyncOllamaApplyResponse:
    """应用同步：批量注册新 tag + 删孤立/重复。"""
    from chuanyi.recommendations.ollama_slug import (
        OLLAMA_BASE_URL,
        OLLAMA_PROVIDER,
        ollama_tag_to_model_name,
    )

    res = SyncOllamaApplyResponse()

    # 1) 注册新 tag
    for tag in req.register_tags:
        name = ollama_tag_to_model_name(tag)
        # 已存在同名（多次点击同步）→ 跳过
        existing_same_name = (
            await session.execute(select(Model).where(Model.name == name))
        ).scalar_one_or_none()
        if existing_same_name is not None:
            res.skipped.append({"name": name, "reason": "name_exists"})
            continue
        # 已存在同 endpoint+model_id（兜底，防唯一索引冲突）→ 跳过
        existing_same_endpoint = (
            await session.execute(
                select(Model).where(
                    Model.provider == OLLAMA_PROVIDER,
                    Model.base_url == OLLAMA_BASE_URL,
                    Model.model_id == tag,
                )
            )
        ).scalar_one_or_none()
        if existing_same_endpoint is not None:
            res.skipped.append({"name": name, "reason": "endpoint_already_registered"})
            continue

        m = Model(
            name=name,
            provider=OLLAMA_PROVIDER,
            model_id=tag,
            base_url=OLLAMA_BASE_URL,
            api_key_env=None,
            temperature=0.1,
            max_tokens=4096,
            # 本地模型 prompt encoding + 推理可能 2-5 分钟（Intel Mac 跑 3B 实测 1-3 分钟），
            # 60s 不够。给宽裕的 5 分钟，避免 Playground 还在算时被 chat 路径主动超时。
            timeout_seconds=300,
            extra={},
            capabilities={"function_calling": True, "streaming": True, "max_context": 32768},
            description=f"本地 Ollama 模型 {tag}",
            is_active=False,  # 默认不激活，让用户先点"测试"通过再激活
        )
        session.add(m)
        res.registered.append(name)

    # 2) 删孤立/重复
    for name in req.delete_names:
        m = (
            await session.execute(select(Model).where(Model.name == name))
        ).scalar_one_or_none()
        if m is None:
            res.skipped.append({"name": name, "reason": "not_found"})
            continue
        apps_using = (
            await session.execute(select(App.name).where(App.model_name == name))
        ).scalars().all()
        if apps_using:
            res.skipped.append(
                {"name": name, "reason": f"used_by_apps:{','.join(apps_using)}"}
            )
            continue
        await session.delete(m)
        res.deleted.append(name)

    await session.commit()
    logger.info(
        "ollama_synced",
        registered=res.registered,
        deleted=res.deleted,
        skipped=len(res.skipped),
    )
    return res
