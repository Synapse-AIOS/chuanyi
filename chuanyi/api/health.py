"""健康检查端点。

- GET /healthz：存活检查（liveness）—— 进程在跑就 200
- GET /readyz：就绪检查（readiness）—— 依赖（DB / Redis）健康才 200
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, status
from fastapi.responses import JSONResponse, Response

from chuanyi import __version__
from chuanyi.observability.metrics import render_metrics

router = APIRouter()


@router.get("/healthz", include_in_schema=False)
async def healthz() -> JSONResponse:
    """存活检查 —— K8s liveness probe 用。

    只要进程能响应就 200。不检查依赖（依赖坏了也不重启自己）。
    """
    return JSONResponse({"status": "ok", "version": __version__})


@router.get("/readyz", include_in_schema=False)
async def readyz() -> JSONResponse:
    """就绪检查 —— K8s readiness probe 用。

    检查所有依赖是否健康。任一失败返回 503。
    """
    checks: dict[str, Any] = {
        "version": __version__,
    }

    # TODO Phase 1.1: postgres 健康检查
    # TODO Phase 1.1: redis 健康检查
    # TODO Phase 1.2: 至少一个模型 endpoint 健康

    # MVP 占位：直接返回 ok
    checks["status"] = "ok"
    checks["dependencies"] = {
        "postgres": "not_checked",
        "redis": "not_checked",
        "models": "not_checked",
    }

    all_ok = checks["status"] == "ok"
    return JSONResponse(
        checks,
        status_code=status.HTTP_200_OK if all_ok else status.HTTP_503_SERVICE_UNAVAILABLE,
    )


@router.get("/metrics", include_in_schema=False)
async def metrics() -> Response:
    """Prometheus 抓取端点。

    格式：text/plain; version=0.0.4
    """
    body, content_type = render_metrics()
    return Response(content=body, media_type=content_type)
