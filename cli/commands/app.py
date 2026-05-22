"""chuanyi app - 应用管理命令。"""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

console = Console()
app = typer.Typer(name="app", help="应用管理")


@app.command("list")
def list_apps() -> None:
    """列出所有应用。"""
    asyncio.run(_list_async())


async def _list_async() -> None:
    from sqlalchemy import select
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    from chuanyi.storage.db import get_engine
    from chuanyi.storage.models import App, Toolset

    engine = get_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with factory() as session:
        apps = (await session.execute(select(App))).scalars().all()
        # 统计每个 app 的工具数
        toolsets_by_app: dict[str, int] = {}
        for ts in (await session.execute(select(Toolset))).scalars().all():
            toolsets_by_app[ts.app_name] = toolsets_by_app.get(ts.app_name, 0) + 1

    if not apps:
        console.print("[yellow]未配置任何应用。提示：通过控制台或 chuanyi.yaml bootstrap 段添加。[/]")
        return

    table = Table(title="应用列表")
    table.add_column("Name", style="cyan")
    table.add_column("Description")
    table.add_column("Model", style="magenta")
    table.add_column("Toolsets", justify="right")
    for a in apps:
        table.add_row(
            a.name,
            a.description or "-",
            a.model_name,
            str(toolsets_by_app.get(a.name, 0)),
        )
    console.print(table)


@app.command("info")
def info(
    name: Annotated[str, typer.Argument(help="应用名")],
) -> None:
    """显示应用详情。"""
    asyncio.run(_info_async(name))


async def _info_async(name: str) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    from chuanyi.storage.db import get_engine
    from chuanyi.storage.models import App

    engine = get_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with factory() as session:
        stmt = select(App).where(App.name == name).options(selectinload(App.toolsets))
        a = (await session.execute(stmt)).scalar_one_or_none()

    if a is None:
        console.print(f"[red]✗ 未找到应用：{name}[/]")
        return

    console.print_json(data={
        "name": a.name,
        "description": a.description,
        "model": a.model_name,
        "system_prompt": a.system_prompt,
        "fallback_chain": a.fallback_chain,
        "toolsets": [{"name": ts.name, "base_url": ts.base_url} for ts in a.toolsets],
    })
