"""Redis 客户端单例。

用途：
- 会话缓存（按 sessions.ttl_hours 过期）
- 限流（按 rate_limit 配置）
- LangGraph checkpoint（Phase 4）—— 实际 langgraph-checkpoint 用 PG 不用 Redis

Phase 1.1: 基础客户端 + 健康检查
Phase 4+: 限流 token bucket
"""

from __future__ import annotations

from typing import Any

import redis.asyncio as aioredis

from chuanyi.observability import get_logger
from chuanyi.settings import get_settings

logger = get_logger(__name__)

_client: aioredis.Redis | None = None


def get_redis() -> aioredis.Redis:
    """全局 Redis 客户端单例。"""
    global _client
    if _client is None:
        settings = get_settings()
        logger.info("redis_init", url=settings.storage.redis.url)
        _client = aioredis.from_url(
            settings.storage.redis.url,
            max_connections=settings.storage.redis.pool_size,
            decode_responses=True,
            socket_timeout=5,
            socket_connect_timeout=5,
        )
    return _client


async def close_redis() -> None:
    """应用关闭时调用。"""
    global _client
    if _client is not None:
        await _client.aclose()
        _client = None
        logger.info("redis_closed")


async def health_check() -> dict[str, Any]:
    """Redis 健康检查（readyz 用）。"""
    try:
        client = get_redis()
        pong = await client.ping()
        return {"status": "ok" if pong else "error"}
    except Exception as exc:  # noqa: BLE001
        logger.warning("redis_health_check_failed", error=str(exc))
        return {"status": "error", "detail": str(exc)}


def override_client_for_test(client: aioredis.Redis) -> None:
    """测试用：注入 fakeredis 等。"""
    global _client
    _client = client
