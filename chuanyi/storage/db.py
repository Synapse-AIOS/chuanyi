"""SQLAlchemy 2.0 async engine + session factory。

设计：
- 全局单例 engine（按 ADR-0013，连接池复用）
- AsyncSession 通过 dependency injection 获取
- 测试时通过 override 注入 SQLite in-memory engine

Phase 1.1: 基础 engine
Phase 1.1: bootstrap 时创建 schema（仅 dev）
Phase 1.2: 集成 Alembic（生产用迁移）
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Any

from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from chuanyi.observability import get_logger
from chuanyi.settings import get_settings

logger = get_logger(__name__)


_engine: AsyncEngine | None = None
_session_factory: async_sessionmaker[AsyncSession] | None = None


def get_engine() -> AsyncEngine:
    """全局 engine 单例（懒初始化）。"""
    global _engine, _session_factory
    if _engine is None:
        settings = get_settings()
        url = settings.storage.postgres.build_url()
        logger.info("db_engine_init", url=_mask_password(url))
        _engine = create_async_engine(
            url,
            pool_size=settings.storage.postgres.pool_size,
            max_overflow=settings.storage.postgres.max_overflow,
            pool_recycle=settings.storage.postgres.pool_recycle_seconds,
            pool_pre_ping=True,
            echo=settings.dev.debug,
        )
        _session_factory = async_sessionmaker(
            _engine,
            expire_on_commit=False,
            class_=AsyncSession,
        )
    return _engine


async def get_session() -> AsyncIterator[AsyncSession]:
    """FastAPI 依赖：提供请求作用域的 AsyncSession。

    用法：
        async def my_endpoint(session: AsyncSession = Depends(get_session)):
            ...
    """
    if _session_factory is None:
        get_engine()  # 懒初始化
    assert _session_factory is not None  # mypy

    async with _session_factory() as session:
        try:
            yield session
            await session.commit()
        except Exception:
            await session.rollback()
            raise


async def session_factory() -> AsyncSession:
    """非依赖注入场景下取一个 AsyncSession（如后台调度器）。

    调用方负责 commit/rollback/close。
    """
    if _session_factory is None:
        get_engine()
    assert _session_factory is not None
    return _session_factory()


async def dispose_engine() -> None:
    """应用关闭时调用，关闭连接池。"""
    global _engine, _session_factory
    if _engine is not None:
        await _engine.dispose()
        _engine = None
        _session_factory = None
        logger.info("db_engine_disposed")


def override_engine_for_test(engine: AsyncEngine) -> None:
    """测试用：注入自定义 engine（如 SQLite in-memory）。"""
    global _engine, _session_factory
    _engine = engine
    _session_factory = async_sessionmaker(
        engine,
        expire_on_commit=False,
        class_=AsyncSession,
    )


def _mask_password(url: str) -> str:
    """日志前掩码密码部分。"""
    import re

    return re.sub(r"://([^:]+):[^@]+@", r"://\1:***@", url)


async def health_check() -> dict[str, Any]:
    """供 readyz 用的快速 ping。"""
    from sqlalchemy import text

    try:
        engine = get_engine()
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        return {"status": "ok"}
    except Exception as exc:  # noqa: BLE001
        logger.warning("db_health_check_failed", error=str(exc))
        return {"status": "error", "detail": str(exc)}
