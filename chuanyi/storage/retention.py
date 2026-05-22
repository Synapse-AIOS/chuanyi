"""数据保留 cron。

周期性清理过期的 tool_calls / feedback / openapi_snapshots。

按 v4 §11.7 默认：
- tool_calls 保留 90 天
- feedback 保留 365 天（反馈是宝贵数据）
- openapi_snapshots 保留最近 10 个 / toolset
- audit_log 保留 180 天
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, select

from chuanyi.observability import get_logger

logger = get_logger(__name__)


class RetentionScheduler:
    """每天凌晨跑一次，清理过期数据。"""

    def __init__(
        self,
        session_factory,
        *,
        scan_interval_seconds: int = 24 * 3600,
        tool_calls_days: int = 90,
        feedback_days: int = 365,
        audit_log_days: int = 180,
        snapshots_keep_per_toolset: int = 10,
    ) -> None:
        self._session_factory = session_factory
        self._interval = scan_interval_seconds
        self._tool_calls_days = tool_calls_days
        self._feedback_days = feedback_days
        self._audit_log_days = audit_log_days
        self._snapshots_keep = snapshots_keep_per_toolset
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._loop(), name="retention")
        logger.info(
            "retention_scheduler_started",
            tool_calls_days=self._tool_calls_days,
            feedback_days=self._feedback_days,
            audit_log_days=self._audit_log_days,
        )

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except (asyncio.TimeoutError, Exception):  # noqa: BLE001
                pass
        logger.info("retention_scheduler_stopped")

    async def _loop(self) -> None:
        # 启动后先等 30 秒再跑首次（避免和其它启动 IO 抢资源）
        try:
            await asyncio.wait_for(self._stop.wait(), timeout=30)
        except asyncio.TimeoutError:
            pass
        while not self._stop.is_set():
            try:
                await self._tick()
            except Exception:  # noqa: BLE001
                logger.exception("retention_tick_failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._interval)
            except asyncio.TimeoutError:
                continue

    async def _tick(self) -> None:
        from chuanyi.storage.models import (
            AuditLog,
            Feedback,
            OpenApiSnapshot,
            ToolCall,
        )

        session = await self._session_factory()
        try:
            now = datetime.now(timezone.utc)

            # 1. tool_calls
            cutoff = now - timedelta(days=self._tool_calls_days)
            r = await session.execute(
                delete(ToolCall).where(ToolCall.created_at < cutoff)
            )
            tc_n = r.rowcount or 0

            # 2. feedback
            cutoff = now - timedelta(days=self._feedback_days)
            r = await session.execute(
                delete(Feedback).where(Feedback.created_at < cutoff)
            )
            fb_n = r.rowcount or 0

            # 3. audit_log
            cutoff = now - timedelta(days=self._audit_log_days)
            try:
                r = await session.execute(
                    delete(AuditLog).where(AuditLog.created_at < cutoff)
                )
                al_n = r.rowcount or 0
            except Exception:  # noqa: BLE001
                al_n = 0  # audit_log 可能没用 created_at 字段；忽略

            # 4. openapi_snapshots：每 toolset 仅保留最近 N
            snap_n = await self._prune_snapshots(session, OpenApiSnapshot)

            await session.commit()
            logger.info(
                "retention_swept",
                tool_calls_deleted=tc_n,
                feedback_deleted=fb_n,
                audit_deleted=al_n,
                snapshots_deleted=snap_n,
            )
        finally:
            await session.close()

    async def _prune_snapshots(self, session, OpenApiSnapshot) -> int:
        """每 toolset 保留最近 self._snapshots_keep 个。"""
        # 拿所有 distinct toolset_id
        rows = (
            await session.execute(
                select(OpenApiSnapshot.toolset_id).distinct()
            )
        ).all()
        deleted = 0
        for (tid,) in rows:
            ids = (
                await session.execute(
                    select(OpenApiSnapshot.id)
                    .where(OpenApiSnapshot.toolset_id == tid)
                    .order_by(OpenApiSnapshot.id.desc())
                    .offset(self._snapshots_keep)
                )
            ).scalars().all()
            if not ids:
                continue
            r = await session.execute(
                delete(OpenApiSnapshot).where(OpenApiSnapshot.id.in_(ids))
            )
            deleted += r.rowcount or 0
        return deleted


__all__ = ["RetentionScheduler"]
