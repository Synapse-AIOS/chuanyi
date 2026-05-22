"""Sprint 0 烟雾测试 - /healthz 端点。

这是 Sprint 0 验收的关键测试：能跑通即证明
- pytest 配置生效
- FastAPI 应用能启动
- 配置加载正常
- ASGI transport 工作
"""

from __future__ import annotations

import pytest
from httpx import AsyncClient


@pytest.mark.unit
async def test_healthz_returns_ok(client: AsyncClient) -> None:
    """/healthz 应返回 200 + {"status": "ok"}。"""
    resp = await client.get("/healthz")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "version" in body


@pytest.mark.unit
async def test_root_returns_service_info(client: AsyncClient) -> None:
    """根路径返回服务信息。"""
    resp = await client.get("/")
    assert resp.status_code == 200
    body = resp.json()
    assert body["service"] == "chuanyi"
    assert body["status"] == "running"
    assert "version" in body


@pytest.mark.unit
async def test_readyz_responds(client: AsyncClient) -> None:
    """/readyz 应有响应（Sprint 0 阶段允许 ok 占位）。"""
    resp = await client.get("/readyz")
    # Sprint 0：依赖检查未实现，返回 200 占位
    # Sprint 1.1 后：未连 DB / Redis 时应返回 503
    assert resp.status_code in (200, 503)
