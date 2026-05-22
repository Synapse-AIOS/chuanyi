"""pytest 全局 fixture。

按 docs/v4/11-基础设施与部署.md §4.3：
- 单元测试用 SQLite in-memory（启动 < 1s）
- 集成测试用真实 PG（docker-compose 起的测试库）

测试用 chuanyi.example.yaml 作为配置。
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from pathlib import Path

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

# 测试配置：在导入 chuanyi.* 前设置
os.environ.setdefault("CHUANYI_CONFIG_PATH", str(Path(__file__).parent.parent / "chuanyi.example.yaml"))
os.environ.setdefault("DB_PASSWORD", "test")
os.environ.setdefault("BOOTSTRAP_ADMIN_PASSWORD", "test")
os.environ.setdefault("ENCRYPTION_KEY", "test-encryption-key-32-bytes-long!")
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-32-bytes-long!!!")


# ============================================================================
# 数据库（单元测试用 SQLite in-memory）
# ============================================================================
@pytest.fixture
async def sqlite_engine():
    """每个测试一个独立的 in-memory SQLite。"""
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        echo=False,
    )

    # 应用 schema（仅有的 model）
    from chuanyi.storage.models.base import Base

    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    yield engine

    await engine.dispose()


@pytest.fixture
async def db_session(sqlite_engine) -> AsyncIterator[AsyncSession]:
    """提供 AsyncSession（使用 SQLite engine）。"""
    factory = async_sessionmaker(sqlite_engine, expire_on_commit=False, class_=AsyncSession)
    async with factory() as session:
        yield session


# ============================================================================
# FastAPI 测试客户端
# ============================================================================
@pytest.fixture
async def client() -> AsyncIterator[AsyncClient]:
    """异步 HTTP 测试客户端（直接打 ASGI app，不用真实端口）。"""
    from chuanyi.main import create_app

    app = create_app()
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
    ) as ac:
        yield ac
