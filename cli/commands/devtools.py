"""chuanyi mock-server / chuanyi quickstart —— 开发者工具命令。"""

from __future__ import annotations

from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel

console = Console()

# ─────────────── mock-server ───────────────

mock_app = typer.Typer(
    name="mock-server",
    help="DEPRECATED v0.3：用 LittleMart Demo 替代",
    invoke_without_command=True,
)


@mock_app.callback()
def mock_server_cmd() -> None:
    """v0.3 起 deprecated → 用 LittleMart 替代。"""
    console.print(Panel(
        "[yellow]chuanyi mock-server 已 deprecated（v0.3）[/]\n\n"
        "请用 [bold cyan]LittleMart Demo[/] 替代（14 个端点 + 500 条数据 + 业务前端 + AI 版）：\n\n"
        "  [dim]cd demos/littlemart[/]\n"
        "  [dim]pip install -r requirements.txt[/]   [dim]# 首次[/]\n"
        "  [dim]python -m littlemart.app[/]          [dim]# 监听 :9100[/]\n\n"
        "启动后将看到可复制的集成 URL。",
        title="✗ Deprecated",
        border_style="yellow",
    ))


# ─────────────── quickstart ───────────────

quickstart_app = typer.Typer(name="quickstart", help="一键起完整 demo（30 秒看效果）", invoke_without_command=True)


@quickstart_app.callback()
def quickstart_cmd() -> None:
    """一条命令引导走完：

      1) 检查环境（chuanyi doctor 简版）
      2) 起 docker postgres + redis（如果没起）
      3) 跑迁移（如果落后）
      4) bootstrap 种子（如果空）
      5) 引导用户：起 mock-server / 起后端 / 起 console
    """
    import asyncio
    import shutil
    import subprocess
    import sys
    import time

    console.print(Panel(
        "[bold cyan]ChuanYi Quickstart[/]\n[dim]30 秒内看到 ChuanYi 跑起来[/]",
        border_style="cyan",
    ))

    # ── Step 1: 简版 doctor ──
    console.print("\n[bold]1/5[/] 环境检查 ...")
    if not shutil.which("docker"):
        console.print("[red]✗ 没装 Docker。[/]安装 Docker Desktop 再来：https://www.docker.com")
        raise typer.Exit(1)
    try:
        subprocess.check_output(["docker", "info"], stderr=subprocess.DEVNULL, timeout=3.0)
        console.print("[green]✓[/] Docker OK")
    except Exception:  # noqa: BLE001
        console.print("[red]✗ Docker 守护进程没起，打开 Docker Desktop。[/]")
        raise typer.Exit(1)

    # ── Step 2: docker postgres + redis ──
    console.print("\n[bold]2/5[/] 启动 Postgres + Redis ...")
    subprocess.run(["docker", "compose", "up", "-d", "postgres", "redis"], check=False)
    # 等 healthy
    for _ in range(20):
        try:
            out = subprocess.check_output(
                ["docker", "inspect", "-f", "{{.State.Health.Status}}", "chuanyi-postgres"],
                text=True,
                timeout=2.0,
            ).strip()
            if out == "healthy":
                console.print("[green]✓[/] Postgres healthy")
                break
        except Exception:  # noqa: BLE001
            pass
        time.sleep(1)

    # ── Step 3: alembic ──
    console.print("\n[bold]3/5[/] 数据库迁移 ...")
    try:
        from alembic.config import Config
        from alembic import command as alembic_cmd

        alembic_cfg = Config("alembic.ini")
        alembic_cmd.upgrade(alembic_cfg, "head")
        console.print("[green]✓[/] 迁移到 head")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]✗ 迁移失败：{exc}[/]")
        console.print("[dim]如果是 'datetime | None'，说明用了系统 alembic。请：source .venv/bin/activate 后重试。[/]")
        raise typer.Exit(1)

    # ── Step 4: bootstrap ──
    console.print("\n[bold]4/5[/] Bootstrap 种子 ...")
    try:
        from chuanyi.bootstrap import seed_from_config
        from chuanyi.settings import get_settings
        from chuanyi.storage.db import session_factory

        async def _seed():
            settings = get_settings()
            async with await session_factory() as session:
                return await seed_from_config(session, settings)

        counts = asyncio.run(_seed())
        if counts.get("dev_api_key"):
            console.print(f"[green]✓[/] DEV API KEY: [bold]{counts['dev_api_key']}[/]")
            console.print("[yellow]复制保存这个 key（明文不会再显示）[/]")
        else:
            console.print("[green]✓[/] DB 已有数据，跳过 seed")
    except Exception as exc:  # noqa: BLE001
        console.print(f"[yellow]~ Bootstrap 跳过：{exc}[/]")

    # ── Step 5: 后续指引 ──
    console.print("\n[bold]5/5[/] 后续步骤")
    console.print(Panel(
        """请在 [bold]4 个新终端[/]里分别跑：

  [cyan]# 终端 A: 后端[/]
  bash scripts/mac-up.sh

  [cyan]# 终端 B: 控制台[/]
  bash scripts/mac-console.sh
  # 浏览器打开 http://localhost:5173

  [cyan]# 终端 C: Mock 业务 API（演示用）[/]
  chuanyi mock-server

  [cyan]# 终端 D: 直调单个工具试试[/]
  chuanyi tool test openCustomer --args '{"id":"42"}'

[bold]在控制台导入演示 OpenAPI：[/]
  • App 详情 → 导入 OpenAPI
  • 来源类型 = URL
  • URL = http://localhost:9100/openapi.yaml
  • base_url = http://localhost:9100""",
        border_style="green",
    ))
