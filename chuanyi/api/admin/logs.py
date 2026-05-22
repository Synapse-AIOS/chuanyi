"""审计日志查询 API（Sprint 3.1.F）。

GET /admin/logs              列表（按 app / time / status 过滤，分页）
GET /admin/logs/{id}         单条详情（含完整 action_payload）
GET /admin/logs/trace/{trace_id}  按 trace_id 聚合（一次对话所有工具调用）
"""

from __future__ import annotations

import asyncio
import json
from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel
from sqlalchemy import desc, select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.observability.log_bus import get_log_bus
from chuanyi.storage.db import get_session
from chuanyi.storage.models import ToolCall

router = APIRouter(prefix="/logs")
logger = get_logger(__name__)


class LogEntry(BaseModel):
    id: int
    trace_id: str
    session_id: str
    app_name: str
    user_id: str | None
    tool_name: str
    semantic_mode: str
    action_type: str | None
    status: str
    error_code: str | None
    duration_ms: int
    external_status: int | None
    created_at: str


class LogDetail(LogEntry):
    arguments: dict[str, Any]
    action_payload: dict[str, Any] | None
    error_message: str | None
    external_url: str | None
    model_name: str | None
    # v0.2.2 强化日志字段（trace 详情用）
    user_message: str | None = None
    assistant_reasoning: str | None = None
    tool_call_seq: int = 0


def _to_entry(t: ToolCall) -> LogEntry:
    return LogEntry(
        id=t.id,
        trace_id=t.trace_id,
        session_id=t.session_id,
        app_name=t.app_name,
        user_id=t.user_id,
        tool_name=t.tool_name,
        semantic_mode=t.semantic_mode,
        action_type=t.action_type,
        status=t.status,
        error_code=t.error_code,
        duration_ms=t.duration_ms,
        external_status=t.external_status,
        created_at=t.created_at.isoformat() if t.created_at else "",
    )


@router.get("", response_model=list[LogEntry])
async def list_logs(
    app: str | None = Query(default=None),
    status_: Literal["ok", "error"] | None = Query(default=None, alias="status"),
    tool: str | None = Query(default=None),
    user_id: str | None = Query(default=None),
    since: datetime | None = Query(default=None),
    until: datetime | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[LogEntry]:
    """列出审计日志。"""
    stmt = select(ToolCall).order_by(desc(ToolCall.id))
    if app:
        stmt = stmt.where(ToolCall.app_name == app)
    if status_:
        stmt = stmt.where(ToolCall.status == status_)
    if tool:
        stmt = stmt.where(ToolCall.tool_name == tool)
    if user_id:
        stmt = stmt.where(ToolCall.user_id == user_id)
    if since:
        stmt = stmt.where(ToolCall.created_at >= since)
    if until:
        stmt = stmt.where(ToolCall.created_at <= until)
    stmt = stmt.offset(offset).limit(limit)
    rows = (await session.execute(stmt)).scalars().all()
    return [_to_entry(r) for r in rows]


@router.get("/{log_id}", response_model=LogDetail)
async def get_log(
    log_id: int,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> LogDetail:
    row = (
        await session.execute(select(ToolCall).where(ToolCall.id == log_id))
    ).scalar_one_or_none()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail={"code": "log_not_found", "message": "日志不存在"},
        )
    base = _to_entry(row).model_dump()
    return LogDetail(
        **base,
        arguments=row.arguments or {},
        action_payload=row.action_payload,
        error_message=row.error_message,
        external_url=row.external_url,
        model_name=row.model_name,
    )


# ============================================================================
# WebSocket 实时日志流（/admin/logs/stream）
# ============================================================================


@router.websocket("/stream")
async def stream_logs(
    websocket: WebSocket,
    app: str | None = None,
    status_: str | None = None,
) -> None:
    """订阅实时 tool_calls 事件流。

    每次后端写一条 audit log 都会推到这里。
    可选 query 参数 ?app=demo-app&status=error 做服务端过滤。

    协议：
        Server → Client: {"type": "log", "data": {...一行 audit json...}}
        Server → Client: {"type": "ping"}（每 30s 心跳）
        Client → Server: 任意消息（用于保活，会被忽略）
    """
    await websocket.accept()

    # 鉴权（可选）：从 query 拿 token，简单起见暂不强制
    bus = get_log_bus()
    queue = bus.subscribe()

    async def heartbeat() -> None:
        while True:
            await asyncio.sleep(30)
            try:
                await websocket.send_json({"type": "ping"})
            except Exception:  # noqa: BLE001
                return

    hb_task = asyncio.create_task(heartbeat())

    try:
        # 发一个 hello 包让客户端确认
        await websocket.send_json({
            "type": "hello",
            "subscribers": len(bus.subscribers),
            "filters": {"app": app, "status": status_},
        })

        while True:
            event = await queue.get()
            # 服务端过滤
            if app and event.get("app_name") != app:
                continue
            if status_ and event.get("status") != status_:
                continue
            await websocket.send_json({"type": "log", "data": event})
    except WebSocketDisconnect:
        pass
    except Exception as exc:  # noqa: BLE001
        logger.warning("ws_log_stream_error", error=str(exc))
    finally:
        hb_task.cancel()
        bus.unsubscribe(queue)


@router.get("/trace/{trace_id}", response_model=list[LogDetail])
async def get_logs_by_trace(
    trace_id: str,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> list[LogDetail]:
    """按 trace_id 取一次对话的全部工具调用（按时间顺序）。"""
    stmt = (
        select(ToolCall)
        .where(ToolCall.trace_id == trace_id)
        .order_by(ToolCall.id.asc())
    )
    rows = (await session.execute(stmt)).scalars().all()
    out: list[LogDetail] = []
    for r in rows:
        base = _to_entry(r).model_dump()
        out.append(
            LogDetail(
                **base,
                arguments=r.arguments or {},
                action_payload=r.action_payload,
                error_message=r.error_message,
                external_url=r.external_url,
                model_name=r.model_name,
                user_message=getattr(r, "user_message", None),
                assistant_reasoning=getattr(r, "assistant_reasoning", None),
                tool_call_seq=getattr(r, "tool_call_seq", 0),
            )
        )
    return out
