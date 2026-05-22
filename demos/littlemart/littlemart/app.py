"""LittleMart FastAPI 入口。

启动:
    python -m littlemart.app

OpenAPI:
    http://localhost:9100/openapi.json   ← ChuanYi Console 直接导
    http://localhost:9100/docs           ← Swagger UI

每个端点的 OpenAPI 都带 x-cy-* 扩展，告诉 ChuanYi 该用什么 Action 渲染。
"""

from __future__ import annotations

import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.openapi.utils import get_openapi

from littlemart.db import init_schema, seed
from littlemart.frontend import router as frontend_router
from littlemart.routers import (
    customers_router,
    inventory_router,
    orders_router,
    products_router,
    reports_router,
)


def _print_banner():
    """启动后打印集成 URL + 导入 OpenAPI 表单的完整填充值，方便复制粘贴到 ChuanYi Console。"""
    G = "\033[0;32m"; C = "\033[0;36m"; B = "\033[1m"; D = "\033[2m"; Y = "\033[1;33m"; N = "\033[0m"
    line = "═" * 70
    print(f"\n{G}{line}{N}")
    print(f"{B}🛒 LittleMart Demo 已启动{N}")
    print(f"{G}{line}{N}")
    print(f"  {B}业务前端（普通版）{N}    : {C}http://localhost:9100/console{N}")
    print(f"  {B}业务前端（AI 助手版）{N}  : {C}http://localhost:9100/console?ai=1{N}")
    print(f"  {B}Swagger UI{N}            : {C}http://localhost:9100/docs{N}")
    print()
    print(f"{Y}─── 接入 ChuanYi（Console → App 详情 → 导入 OpenAPI）───{N}")
    print()
    print(f"  {B}OpenAPI URL{N}     : {C}http://localhost:9100/openapi.json{N}")
    print(f"  {B}Base URL{N}        : {C}http://localhost:9100{N}")
    print(f"  {B}Toolset 名{N}      : {C}littlemart{N}")
    print(f"  {B}来源类型{N}        : {C}openapi_url{N}  {D}（远端拉取，60s 自动 refresh）{N}")
    print()
    print(f"  {D}注意：URL 用 .json（不是 .yaml）；用 localhost（不是 0.0.0.0）{N}")
    print(f"{G}{line}{N}\n")


def _customize_openapi(app: FastAPI):
    """把每个 route 的 x-cy-* 扩展嵌到 OpenAPI 文档。

    FastAPI 默认不会展开非标准扩展，要手工注入。
    """
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=app.description,
        routes=app.routes,
    )

    # 注入每个 path operation 的 x-cy-* 扩展
    for route in app.routes:
        if not hasattr(route, "endpoint"):
            continue
        cy_ext = getattr(route.endpoint, "__cy_ext__", None)
        if not cy_ext:
            continue
        path = route.path
        for method in route.methods or []:
            method_l = method.lower()
            if method_l in ("head", "options"):
                continue
            try:
                op = schema["paths"][path][method_l]
                for k, v in cy_ext.items():
                    op[k] = v
            except KeyError:
                continue

    app.openapi_schema = schema
    return schema


def _short_operation_id(route) -> str:
    """让 OpenAPI operationId 用函数名（list_orders），而不是 FastAPI 默认的
    'list_orders_orders_get' 这种长拼。

    LLM 看短名命中率高；test_prompts 用 operation_id 关联也准。
    """
    return route.name  # function name


def create_app() -> FastAPI:
    app = FastAPI(
        title="LittleMart Demo API",
        version="0.1.0",
        description=(
            "ChuanYi 传译演示用的小电商业务系统。\n\n"
            "每个端点的 OpenAPI 都带 `x-cy-*` 扩展，告诉 ChuanYi 该如何渲染 Action。"
        ),
        generate_unique_id_function=_short_operation_id,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.on_event("startup")
    async def _startup():
        init_schema()
        seed()
        _print_banner()

    app.include_router(products_router.router)
    app.include_router(customers_router.router)
    app.include_router(orders_router.router)
    app.include_router(reports_router.router)
    app.include_router(inventory_router.router)

    # 业务前端（HTML）—— 给运营/客服直接看的 UI
    app.include_router(frontend_router)

    # 后置注入 cy 扩展
    app.openapi = lambda: _customize_openapi(app)  # type: ignore[assignment]
    return app


app = create_app()


def main():
    uvicorn.run(
        "littlemart.app:app",
        host="0.0.0.0",
        port=9100,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
