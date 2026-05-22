"""进程内日志广播总线 —— 给 WebSocket 实时日志用。

设计：
- 多个订阅者（每个 ws 连接一个 asyncio.Queue）
- audit.py 在写完 tool_calls 后调 publish_log_event(...) 同时投递所有订阅者
- 单实例可用；多实例后续可用 Redis pub/sub 替换（接口签名不变）
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Any

from chuanyi.observability.logging import get_logger

logger = get_logger(__name__)


@dataclass
class LogBus:
    subscribers: list[asyncio.Queue] = field(default_factory=list)
    """每个 ws 连接持有一个 Queue，断连时 unsubscribe 移除。"""

    max_queue_size: int = 200
    """单订阅者积压上限；超过 drop 最老（避免慢消费拖死全员）。"""

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=self.max_queue_size)
        self.subscribers.append(q)
        return q

    def unsubscribe(self, q: asyncio.Queue) -> None:
        try:
            self.subscribers.remove(q)
        except ValueError:
            pass

    def publish(self, event: dict[str, Any]) -> None:
        """同步 publish；订阅者用 asyncio.Queue 接收（put_nowait + drop oldest）。"""
        for q in list(self.subscribers):
            try:
                q.put_nowait(event)
            except asyncio.QueueFull:
                # drop oldest 释放一格
                try:
                    q.get_nowait()
                    q.put_nowait(event)
                except Exception:  # noqa: BLE001
                    pass

    def stats(self) -> dict[str, int]:
        return {
            "subscribers": len(self.subscribers),
            "max_queue_size": self.max_queue_size,
        }


_bus: LogBus | None = None


def get_log_bus() -> LogBus:
    global _bus
    if _bus is None:
        _bus = LogBus()
    return _bus


def publish_log_event(event: dict[str, Any]) -> None:
    """audit / chat handler 调这个。失败静默（监控不能拖业务）。"""
    try:
        get_log_bus().publish(event)
    except Exception:  # noqa: BLE001
        logger.debug("log_bus_publish_failed", exc_info=True)


__all__ = ["LogBus", "get_log_bus", "publish_log_event"]
