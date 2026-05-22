"""配置文件 reload 监听（watchdog）。

按 docs/v4/11-基础设施与部署.md §2.4 实现。

启动配置（chuanyi.yaml）变更时：
1. 校验新配置（Pydantic）
2. 校验通过 → 原子替换 settings 缓存 + 通知订阅者
3. 校验失败 → 保留旧配置 + 写错误日志

业务配置（apps / tools / models）走 DB + UI，不在本模块。
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from pathlib import Path
from typing import Any

from chuanyi.observability import get_logger
from chuanyi.settings import Settings, get_settings, load_settings

logger = get_logger(__name__)


# 订阅者：当配置 reload 成功时被调用
ReloadCallback = Callable[[Settings, Settings], None]


class ConfigWatcher:
    """监听 chuanyi.yaml 变化并触发 reload。"""

    def __init__(self, path: Path) -> None:
        self._path = path
        self._callbacks: list[ReloadCallback] = []
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self._last_mtime: float | None = None

    def subscribe(self, callback: ReloadCallback) -> None:
        """订阅 reload 事件。"""
        self._callbacks.append(callback)

    async def start(self, poll_interval_seconds: float = 2.0) -> None:
        """启动监听任务。

        简化实现：用 mtime 轮询。生产可换 watchdog 库的 inotify。
        """
        if self._task is not None:
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._poll_loop(poll_interval_seconds))
        logger.info("config_watcher_started", path=str(self._path))

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stop_event.set()
        try:
            await asyncio.wait_for(self._task, timeout=5)
        except (TimeoutError, asyncio.CancelledError):
            pass
        self._task = None

    async def reload_now(self) -> bool:
        """手动触发 reload。返回是否成功。"""
        return await self._do_reload()

    # ========================================================================
    # 内部
    # ========================================================================

    async def _poll_loop(self, interval: float) -> None:
        try:
            self._last_mtime = self._path.stat().st_mtime if self._path.exists() else None
        except OSError:
            self._last_mtime = None

        while not self._stop_event.is_set():
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=interval)
                return  # stop 了
            except TimeoutError:
                pass  # 继续轮询

            try:
                if not self._path.exists():
                    continue
                mtime = self._path.stat().st_mtime
                if self._last_mtime is None:
                    self._last_mtime = mtime
                    continue
                if mtime > self._last_mtime:
                    self._last_mtime = mtime
                    await self._do_reload()
            except OSError as exc:
                logger.warning("config_watcher_poll_error", error=str(exc))

    async def _do_reload(self) -> bool:
        try:
            new_settings = load_settings(self._path)
        except Exception as exc:  # noqa: BLE001
            logger.error("config_reload_validation_failed", error=str(exc))
            return False

        old_settings = get_settings()
        # 替换缓存（清掉 lru_cache）
        get_settings.cache_clear()  # type: ignore[attr-defined]
        # 重新填充
        get_settings()

        for callback in self._callbacks:
            try:
                callback(old_settings, new_settings)
            except Exception as exc:  # noqa: BLE001
                logger.error("config_reload_callback_failed", error=str(exc))

        logger.info("config_reloaded", path=str(self._path))
        return True


# 全局单例
_watcher: ConfigWatcher | None = None


def get_watcher() -> ConfigWatcher:
    """获取全局 ConfigWatcher 单例。"""
    global _watcher
    if _watcher is None:
        from chuanyi.settings import _find_config_path

        _watcher = ConfigWatcher(_find_config_path())
    return _watcher
