"""ChuanYi CLI 主入口（Typer）。

注册到 pyproject.toml [project.scripts]:
    chuanyi = "cli.main:app"

Phase 1.2 实现的命令：
    chuanyi server start
    chuanyi config validate
    chuanyi health

后续 Phase 增量。
"""

from __future__ import annotations

import sys
from typing import Annotated, Any

import typer
from rich.console import Console
from rich.panel import Panel

from chuanyi import __version__

app = typer.Typer(
    name="chuanyi",
    help="ChuanYi CLI - 给传统系统加对话能力的中间件",
    add_completion=True,
    pretty_exceptions_show_locals=False,
)

# 子命令
from cli.commands.app import app as app_command_app  # noqa: E402
from cli.commands.chat import app as chat_command_app  # noqa: E402
from cli.commands.devtools import (  # noqa: E402
    mock_app as mock_command_app,
    quickstart_app as quickstart_command_app,
)
from cli.commands.doctor import app as doctor_command_app  # noqa: E402
from cli.commands.install_local import app as install_local_app  # noqa: E402
from cli.commands.setup_model import app as setup_model_app  # noqa: E402
from cli.commands.openapi import app as openapi_command_app  # noqa: E402
from cli.commands.recommend import app as recommend_command_app  # noqa: E402
from cli.commands.tool import app as tool_command_app  # noqa: E402

server_app = typer.Typer(name="server", help="服务管理")
config_app = typer.Typer(name="config", help="配置管理")
app.add_typer(server_app, name="server")
app.add_typer(config_app, name="config")
app.add_typer(app_command_app, name="app")
app.add_typer(tool_command_app, name="tool")
app.add_typer(openapi_command_app, name="openapi")
app.add_typer(chat_command_app, name="chat")
app.add_typer(recommend_command_app, name="recommend-models")
app.add_typer(doctor_command_app, name="doctor")
app.add_typer(mock_command_app, name="mock-server")
app.add_typer(quickstart_command_app, name="quickstart")
app.add_typer(install_local_app, name="install-local-model")
app.add_typer(setup_model_app, name="setup-model")

console = Console()


# ============================================================================
# 顶层命令
# ============================================================================
@app.command()
def version() -> None:
    """显示版本号。"""
    console.print(f"[bold]ChuanYi[/] v{__version__}")


@app.command()
def bootstrap(
    rotate_dev_key: Annotated[
        bool,
        typer.Option(
            "--rotate-dev-key",
            help="即使 DB 已有数据，也删除旧的 bootstrap-dev key 并重新生成（明文打印）",
        ),
    ] = False,
) -> None:
    """首次启动种子：建默认 model + demo-app + 一个 dev API Key。

    幂等：DB 已有 model/app 时跳过 seed。
    --rotate-dev-key：单独重新生成 dev key（找回丢失的明文用）。
    """
    import asyncio
    import os
    import secrets

    from chuanyi.bootstrap import seed_from_config
    from chuanyi.settings import get_settings
    from chuanyi.storage.db import session_factory

    async def _run() -> dict[str, Any]:
        settings = get_settings()
        async with await session_factory() as session:
            return await seed_from_config(session, settings)

    async def _rotate() -> str:
        """删除旧 bootstrap-dev key，写入新的明文 key。

        同步把明文写到 data/.dev_key，避免 DB 和文件不同步
        （Playground / admin/dev-key 接口都从文件读）。
        """
        from sqlalchemy import delete, select

        from chuanyi.api.security import hash_api_key
        from chuanyi.bootstrap import write_dev_key_file
        from chuanyi.storage.models import ApiKey

        new_plain = os.environ.get("BOOTSTRAP_DEV_API_KEY") or (
            f"sk-app-dev-{secrets.token_urlsafe(24)}"
        )
        async with await session_factory() as session:
            await session.execute(delete(ApiKey).where(ApiKey.name == "bootstrap-dev"))
            session.add(ApiKey(
                name="bootstrap-dev",
                key_hash=hash_api_key(new_plain),
                apps=["demo-app"],
                enabled=True,
            ))
            await session.commit()
        # 落地到文件 —— 保证 DB hash 和文件明文一致
        write_dev_key_file(new_plain)
        return new_plain

    if rotate_dev_key:
        new_key = asyncio.run(_rotate())
        console.print(Panel.fit(
            f"[green]✓ 已重新生成 bootstrap-dev key[/]",
            title="ChuanYi Bootstrap (rotate)",
        ))
        console.print()
        console.print(Panel.fit(
            f"[bold yellow]DEV API KEY:[/] [bold]{new_key}[/]\n\n"
            f"[dim]旧 key 已撤销。这次记得保存（明文不再显示）。[/]",
            title="API Key",
        ))
        return

    counts = asyncio.run(_run())

    int_counts = (
        counts.get("models", 0)
        + counts.get("apps", 0)
        + counts.get("admins", 0)
        + counts.get("api_keys", 0)
    )
    if int_counts == 0:
        console.print("[yellow]DB 已有数据，跳过 seed。[/]")
        return

    api_key = counts.get("dev_api_key")

    console.print(Panel.fit(
        f"[green]✓ Bootstrap 完成[/]\n"
        f"  models   : {counts['models']}\n"
        f"  apps     : {counts['apps']}\n"
        f"  admins   : {counts['admins']}\n"
        f"  api_keys : {counts['api_keys']}\n",
        title="ChuanYi Bootstrap",
    ))
    if api_key:
        console.print()
        console.print(Panel.fit(
            f"[bold yellow]DEV API KEY:[/] [bold]{api_key}[/]\n\n"
            f"[dim]请妥善保存（哈希存 DB，明文不再显示）。\n"
            f"使用：curl -H 'Authorization: Bearer {api_key}' http://localhost:8000/v1/chat[/]",
            title="API Key",
        ))


@app.command()
def health(
    url: Annotated[str, typer.Option(help="ChuanYi 服务地址")] = "http://localhost:8000",
) -> None:
    """检查服务健康状态。"""
    import httpx

    try:
        resp = httpx.get(f"{url}/healthz", timeout=5)
        resp.raise_for_status()
        console.print(Panel.fit(
            f"[green]✓ ChuanYi is healthy[/]\n{resp.json()}",
            title="Health Check",
        ))
    except httpx.HTTPError as exc:
        console.print(f"[red]✗ Health check failed: {exc}[/]")
        sys.exit(1)


# ============================================================================
# server start / stop
# ============================================================================
@server_app.command("start")
def server_start(
    host: Annotated[str, typer.Option(help="监听地址")] = "0.0.0.0",
    port: Annotated[int, typer.Option(help="监听端口")] = 8000,
    workers: Annotated[int, typer.Option(help="worker 数量")] = 4,
    reload: Annotated[bool, typer.Option(help="开发模式自动 reload")] = False,
    config: Annotated[
        str | None,
        typer.Option(help="配置文件路径（覆盖 CHUANYI_CONFIG_PATH）"),
    ] = None,
) -> None:
    """启动 ChuanYi 服务。"""
    import os

    if config:
        os.environ["CHUANYI_CONFIG_PATH"] = config

    import uvicorn

    console.print(f"[cyan]🚀 启动 ChuanYi v{__version__}[/]")
    console.print(f"   地址：http://{host}:{port}")
    console.print(f"   Workers：{workers}{' (reload)' if reload else ''}")

    uvicorn.run(
        "chuanyi.main:app",
        host=host,
        port=port,
        workers=workers if not reload else 1,
        reload=reload,
        log_config=None,  # 用我们自己的 structlog
    )


# ============================================================================
# config validate
# ============================================================================
@config_app.command("validate")
def config_validate(
    path: Annotated[
        str | None,
        typer.Argument(help="配置文件路径（不传用自动发现）"),
    ] = None,
) -> None:
    """校验配置文件语法与字段。"""
    from pathlib import Path

    from chuanyi.settings import load_settings

    config_path = Path(path) if path else None

    try:
        settings = load_settings(config_path)
        console.print("[green]✓ 配置文件校验通过[/]")
        console.print(f"  端口：{settings.server.port} / {settings.console.port}")
        console.print(f"  日志：{settings.logging.level} / {settings.logging.format}")
    except FileNotFoundError as exc:
        console.print(f"[red]✗ {exc}[/]")
        sys.exit(1)
    except Exception as exc:
        console.print(f"[red]✗ 配置无效：{exc}[/]")
        sys.exit(1)


@config_app.command("show")
def config_show() -> None:
    """显示当前生效的配置（敏感字段已脱敏）。"""
    from chuanyi.settings import get_settings

    settings = get_settings()
    console.print_json(data=settings.model_dump(mode="json"))


# ============================================================================
# 入口
# ============================================================================
if __name__ == "__main__":
    app()
