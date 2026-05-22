"""OpenAPI 后台刷新调度（Sprint 2.4.B）。

按 v4 §03 / §10 设计：
- 周期性扫描 toolsets 表
- 对 source_type=openapi_url 且 refresh_interval_minutes>0 的，按间隔重新拉取
- 对比 sha256 -> 变更则重新解析 + 导入 + reload Registry
- 失败仅记 warning（不抛出，避免 schedule loop 崩溃）

启动方式：
    在 FastAPI lifespan 中：
        scheduler = RefreshScheduler(session_factory)
        await scheduler.start()
        yield
        await scheduler.stop()
"""

from __future__ import annotations

import asyncio
import hashlib
from datetime import datetime, timezone
from typing import Awaitable, Callable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.registry.openapi_importer import import_openapi
from chuanyi.registry.openapi_parser import fetch_openapi, parse_openapi
from chuanyi.registry.tool_store import get_registry
from chuanyi.storage.models import Toolset

logger = get_logger(__name__)


SessionFactory = Callable[[], Awaitable[AsyncSession]]


class RefreshScheduler:
    """OpenAPI 后台刷新调度器。"""

    def __init__(
        self,
        session_factory: SessionFactory,
        *,
        scan_interval_seconds: int = 60,
    ) -> None:
        """
        Args:
            session_factory: 每次刷新临时拿一个 AsyncSession 的工厂
            scan_interval_seconds: scheduler 唤醒频率（默认 60 秒）
        """
        self._session_factory = session_factory
        self._scan_interval = scan_interval_seconds
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self._task = asyncio.create_task(self._loop(), name="refresh-scheduler")
        logger.info("refresh_scheduler_started", interval_s=self._scan_interval)

    async def stop(self) -> None:
        self._stop.set()
        if self._task:
            try:
                await asyncio.wait_for(self._task, timeout=5)
            except asyncio.TimeoutError:
                self._task.cancel()
            except Exception:  # noqa: BLE001
                pass
        logger.info("refresh_scheduler_stopped")

    # ------------------------------------------------------------------------

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                await self._tick()
            except Exception:  # noqa: BLE001
                logger.exception("refresh_scheduler_tick_failed")
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self._scan_interval)
            except asyncio.TimeoutError:
                continue

    async def _tick(self) -> None:
        """一轮扫描：找需要刷新的 toolset，逐个刷新。"""
        session = await self._session_factory()
        try:
            stmt = select(Toolset).where(Toolset.source_type == "openapi_url")
            toolsets = (await session.execute(stmt)).scalars().all()

            now = datetime.now(timezone.utc)
            refreshed_any = False
            for toolset in toolsets:
                if toolset.refresh_interval_minutes <= 0:
                    continue
                if toolset.last_refreshed_at:
                    elapsed = (now - toolset.last_refreshed_at).total_seconds() / 60
                    if elapsed < toolset.refresh_interval_minutes:
                        continue

                changed = await self._refresh_one(session, toolset)
                refreshed_any = refreshed_any or changed

            if refreshed_any:
                # Reload Tool Registry 一次（覆盖所有变更）
                try:
                    await get_registry().reload(session)
                except Exception:  # noqa: BLE001
                    logger.exception("registry_reload_after_refresh_failed")
        finally:
            await session.close()

    async def _refresh_one(self, session: AsyncSession, toolset: Toolset) -> bool:
        """对单个 toolset 拉取并对比 sha256；变更才重新导入。

        Returns:
            是否真的更新了。
        """
        if not toolset.source_url:
            return False
        try:
            raw = await fetch_openapi(
                source_type="openapi_url",
                source_url=toolset.source_url,
                timeout=toolset.timeout_seconds or 10,
            )
        except Exception as exc:  # noqa: BLE001
            logger.warning(
                "refresh_fetch_failed",
                toolset=f"{toolset.app_name}/{toolset.name}",
                url=toolset.source_url,
                error=str(exc),
            )
            toolset.refresh_status = "error"
            toolset.refresh_error = f"fetch failed: {exc}"
            await session.commit()
            return False

        sha256 = hashlib.sha256(raw.encode("utf-8")).hexdigest()
        if sha256 == toolset.source_content_sha256:
            # 没变化，仅更新 last_refreshed_at
            toolset.last_refreshed_at = datetime.now(timezone.utc)
            toolset.refresh_status = "success"
            toolset.refresh_error = None
            await session.commit()
            return False

        # 内容变了 → 重新解析 + 重新导入（覆盖式）
        parse_result = parse_openapi(
            raw,
            toolset_name=toolset.name,
            app_name=toolset.app_name,
            base_url=toolset.base_url,
            auth_config=toolset.auth_config,
            identity_passthrough=toolset.identity_passthrough,
            timeout_seconds=toolset.timeout_seconds or 10,
        )
        try:
            await import_openapi(
                session=session,
                app_name=toolset.app_name,
                toolset_name=toolset.name,
                raw_content=raw,
                parse_result=parse_result,
                source_type="openapi_url",
                source_url=toolset.source_url,
                base_url=toolset.base_url,
                auth_config=toolset.auth_config,
                identity_passthrough=toolset.identity_passthrough,
                timeout_seconds=toolset.timeout_seconds,
            )
            logger.info(
                "openapi_refreshed",
                toolset=f"{toolset.app_name}/{toolset.name}",
                tools_count=len(parse_result.tools),
            )
            return True
        except Exception as exc:  # noqa: BLE001
            await session.rollback()
            logger.exception(
                "openapi_refresh_import_failed",
                toolset=f"{toolset.app_name}/{toolset.name}",
            )
            return False


__all__ = ["RefreshScheduler"]
