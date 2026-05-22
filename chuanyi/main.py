"""FastAPI 应用入口。

启动方式：
    uvicorn chuanyi.main:app --host 0.0.0.0 --port 8000 --workers 4

或通过 CLI：
    chuanyi server start
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.middleware.gzip import GZipMiddleware

from chuanyi import __version__
from chuanyi.api.health import router as health_router
from chuanyi.observability.logging import configure_logging, get_logger
from chuanyi.settings import get_settings

logger = get_logger(__name__)


def _find_project_root():
    """向上找到含 pyproject.toml 的项目根。找不到返回 None。"""
    from pathlib import Path

    here = Path.cwd().resolve()
    for parent in [here, *list(here.parents)[:5]]:
        if (parent / "pyproject.toml").exists():
            return parent
    return None


def _autoload_dotenv() -> None:
    """启动时把项目根的 .env 加载进 os.environ（覆盖式）。

    解决 uvicorn --reload 后新 worker 不重新读 shell env 的问题。
    然后对 ENCRYPTION_KEY / JWT_SECRET 做「缺失时自动生成」，让用户首次
    启动零配置就能跑（生成的值会写回 .env，下次启动复用）。
    """
    import os

    project_root = _find_project_root()
    if project_root is None:
        return

    env_file = project_root / ".env"

    # 1) 加载现有 .env 到 os.environ（如果有）
    if env_file.exists():
        try:
            for line in env_file.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" not in line:
                    continue
                k, v = line.split("=", 1)
                k = k.strip()
                v = v.strip()
                # 去掉引号
                if (v.startswith('"') and v.endswith('"')) or (v.startswith("'") and v.endswith("'")):
                    v = v[1:-1]
                # 写入 os.environ（覆盖任何旧值，让 .env 是 source of truth）
                os.environ[k] = v
        except Exception:  # noqa: BLE001
            pass

    # 2) 自动生成缺失的安全密钥，写回 .env
    #    用户完全不用关心这两个值的存在，首次启动零配置即可
    _ensure_secret_keys(env_file)


def _ensure_secret_keys(env_file) -> None:
    """检查 ENCRYPTION_KEY / JWT_SECRET 是否存在，缺失则生成并写回 .env。

    - ENCRYPTION_KEY：加密 DB 存的下游 API key（passlib / Fernet 用）
    - JWT_SECRET：e-context HMAC 签名 + 未来 admin JWT 签名

    生成规则：32 字节随机十六进制（256 bit）。
    """
    import os
    import secrets

    required = ("ENCRYPTION_KEY", "JWT_SECRET")
    missing = [k for k in required if not os.environ.get(k)]
    if not missing:
        return  # 都有值，不动

    # 生成并写入 os.environ
    generated: dict[str, str] = {}
    for key in missing:
        value = secrets.token_hex(32)
        os.environ[key] = value
        generated[key] = value
        logger.warning(
            "secret_auto_generated",
            key=key,
            note="首次启动自动生成，已写入 .env。请妥善备份；丢失后已加密数据无法恢复。",
        )

    # 写回 .env（追加，不破坏既有内容）
    try:
        env_file.parent.mkdir(parents=True, exist_ok=True)
        existing_text = env_file.read_text(encoding="utf-8") if env_file.exists() else ""
        sep = "" if (not existing_text) or existing_text.endswith("\n") else "\n"
        block = sep + "\n# 自动生成（首次启动）—— 请勿手动修改\n"
        for k, v in generated.items():
            block += f"{k}={v}\n"
        env_file.write_text(existing_text + block, encoding="utf-8")
        try:
            env_file.chmod(0o600)
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        logger.exception("secret_write_to_env_failed", path=str(env_file))


import asyncio


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """应用生命周期管理。

    启动时：
        - 配置日志
        - 加载配置
        - 初始化数据库 / Redis 连接池
        - 初始化 Tool Registry
        - 启动 OpenAPI 后台刷新调度器（Sprint 2.4.B）

    关闭时：
        - 停止调度器
        - 关闭连接池
    """
    # 启动时主动 reload 项目根的 .env —— 让 uvicorn --reload 后新 worker 也能拿到最新 API Keys
    # （setup wizard 写入新 key 到 .env 后不用重启 mac-up.sh，下次 lifespan 重启自动捡起）
    _autoload_dotenv()

    settings = get_settings()
    configure_logging(level=settings.logging.level, fmt=settings.logging.format)
    logger.info(
        "chuanyi_starting",
        version=__version__,
        host=settings.server.host,
        port=settings.server.port,
    )

    # 注册内置执行器（http_proxy / chain）
    try:
        from chuanyi.modes.tool import register_builtin_executors

        register_builtin_executors()
    except Exception:  # noqa: BLE001
        logger.exception("register_builtin_executors_failed")

    # 初始化 Tool Registry —— 这个挂了 chat 也不能用，必须 succeed
    scheduler = None
    try:
        from chuanyi.registry.tool_store import get_registry
        from chuanyi.storage.db import session_factory

        async with await session_factory() as boot_session:
            await get_registry().load(boot_session)
    except Exception:  # noqa: BLE001
        logger.exception("registry_load_failed")

    # 后台调度器（fire-and-forget，启动失败不阻塞 lifespan）
    # v0.3：JudgeScheduler 已删除（CI 测试集替代）
    async def _start_schedulers():
        from chuanyi.registry.refresh_scheduler import RefreshScheduler
        from chuanyi.storage.db import session_factory
        from chuanyi.storage.retention import RetentionScheduler

        try:
            sch = RefreshScheduler(session_factory=session_factory, scan_interval_seconds=60)
            await sch.start()
            app.state.refresh_scheduler = sch
        except Exception:  # noqa: BLE001
            logger.exception("refresh_scheduler_failed")

        try:
            sch = RetentionScheduler(session_factory=session_factory)
            await sch.start()
            app.state.retention_scheduler = sch
        except Exception:  # noqa: BLE001
            logger.exception("retention_scheduler_failed")

    # fire and forget —— 不让调度器初始化阻塞 lifespan，HTTP server 立刻可服务
    asyncio.create_task(_start_schedulers(), name="lifespan-schedulers")
    scheduler = None  # 兼容下面的 stop 逻辑（用 app.state 拿）

    yield

    logger.info("chuanyi_stopping")
    refresh_sched = getattr(app.state, "refresh_scheduler", None)
    if refresh_sched is not None:
        try:
            await refresh_sched.stop()
        except Exception:  # noqa: BLE001
            logger.exception("refresh_scheduler_stop_failed")
    retention_sched = getattr(app.state, "retention_scheduler", None)
    if retention_sched is not None:
        try:
            await retention_sched.stop()
        except Exception:  # noqa: BLE001
            logger.exception("retention_stop_failed")
    try:
        from chuanyi.storage.db import dispose_engine

        await dispose_engine()
    except Exception:  # noqa: BLE001
        logger.exception("dispose_engine_failed")


def create_app() -> FastAPI:
    """创建 FastAPI 应用实例。

    用工厂函数模式便于测试时构造独立 app。
    """
    settings = get_settings()

    app = FastAPI(
        title="ChuanYi",
        description="给传统系统加对话能力的中间件",
        version=__version__,
        lifespan=lifespan,
        # 关闭默认的 docs（API 在控制台展示，不暴露 swagger）
        docs_url="/docs" if settings.dev.debug else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.dev.debug else None,
    )

    # 中间件
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    if settings.cors.enabled:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors.allow_origins,
            allow_credentials=settings.cors.allow_credentials,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    # 路由
    app.include_router(health_router, tags=["health"])

    # Chat API（Sprint 1.2 起）
    from chuanyi.api.chat import router as chat_router
    app.include_router(chat_router, tags=["chat"])

    # Admin API（Sprint 2.1 起：apps + openapi 导入）
    from chuanyi.api.admin import router as admin_router
    app.include_router(admin_router)

    # Feedback API（Sprint 5.1.A）
    from chuanyi.api.feedback import router as feedback_router
    app.include_router(feedback_router, tags=["feedback"])

    @app.get("/", include_in_schema=False)
    async def root() -> JSONResponse:
        """根路径返回基本信息（运维探活用）。"""
        return JSONResponse(
            {
                "service": "chuanyi",
                "version": __version__,
                "status": "running",
            }
        )

    return app


# uvicorn 入口点
app = create_app()
