"""chuanyi tool - 工具管理命令。"""

from __future__ import annotations

import asyncio
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

console = Console()
app = typer.Typer(name="tool", help="工具管理")


@app.command("list")
def list_tools(
    app_name: Annotated[str | None, typer.Option("--app", help="按 app 筛选")] = None,
) -> None:
    """列出已注册的工具（从 DB 读取）。"""
    asyncio.run(_list_async(app_name))


async def _list_async(app_name: str | None) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload

    from chuanyi.storage.db import get_engine
    from chuanyi.storage.models import Tool, Toolset
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    engine = get_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with factory() as session:
        stmt = select(Toolset).options(selectinload(Toolset.tools))
        if app_name:
            stmt = stmt.where(Toolset.app_name == app_name)
        toolsets = (await session.execute(stmt)).scalars().all()

    if not toolsets:
        console.print("[yellow]未找到工具[/]")
        return

    table = Table(title="工具列表", show_lines=False)
    table.add_column("App", style="cyan")
    table.add_column("Toolset", style="cyan")
    table.add_column("Mode", style="magenta")
    table.add_column("Method")
    table.add_column("Operation ID")
    table.add_column("Path")

    total = 0
    for toolset in toolsets:
        for tool in toolset.tools:
            if tool.ignored:
                continue
            table.add_row(
                toolset.app_name,
                toolset.name,
                tool.semantic_mode,
                tool.method,
                tool.operation_id,
                tool.path,
            )
            total += 1

    console.print(table)
    console.print(f"\n[green]共 {total} 个工具[/]")


@app.command("show")
def show_tool(
    operation_id: Annotated[str, typer.Argument(help="工具 operation_id")],
    app_name: Annotated[str, typer.Option("--app")] = "",
) -> None:
    """显示单个工具的详细信息。"""
    asyncio.run(_show_async(operation_id, app_name))


async def _show_async(operation_id: str, app_name: str) -> None:
    from sqlalchemy import select
    from sqlalchemy.orm import selectinload
    from sqlalchemy.ext.asyncio import async_sessionmaker, AsyncSession

    from chuanyi.storage.db import get_engine
    from chuanyi.storage.models import Tool, Toolset

    engine = get_engine()
    factory = async_sessionmaker(engine, expire_on_commit=False, class_=AsyncSession)

    async with factory() as session:
        stmt = select(Tool).join(Toolset).where(Tool.operation_id == operation_id)
        if app_name:
            stmt = stmt.where(Toolset.app_name == app_name)
        tool = (await session.execute(stmt)).scalar_one_or_none()

    if tool is None:
        console.print(f"[red]✗ 未找到工具：{operation_id}[/]")
        return

    console.print_json(data={
        "operation_id": tool.operation_id,
        "method": tool.method,
        "path": tool.path,
        "semantic_mode": tool.semantic_mode,
        "description": tool.description,
        "parameters": tool.parameters,
        "link_template": tool.link_template,
        "render": tool.render,
        "chart_type": tool.chart_type,
        "executor": tool.executor,
    })


# ============================================================================
# tool test —— 离线直调（不经过 LLM）
# ============================================================================


@app.command("test")
def test_tool(
    operation_id: Annotated[str, typer.Argument(help="工具 operation_id")],
    app_name: Annotated[str, typer.Option("--app", "-a", help="App 名")] = "demo-app",
    args_json: Annotated[
        str,
        typer.Option("--args", "-A", help="JSON 格式的参数，如 '{\"q\":\"abc\"}'"),
    ] = "{}",
    user_json: Annotated[
        str,
        typer.Option("--user", "-u", help="JSON 格式 user_context"),
    ] = '{"user_id":"cli-tester"}',
) -> None:
    """直接走 mode_dispatcher 调一次工具，不经过 LLM。

    用于：
      • 验证 OpenAPI x-chuanyi-* 配置是否符合预期
      • 排查为什么某个工具调用失败
      • 不消耗 LLM 配额的快速联调

    示例：
      chuanyi tool test searchOrders --args '{"q":"abc","limit":5}'
    """
    import json

    try:
        args = json.loads(args_json)
        user_ctx = json.loads(user_json)
    except json.JSONDecodeError as exc:
        console.print(f"[red]JSON 解析失败：{exc}[/]")
        raise typer.Exit(1)

    asyncio.run(_test_async(operation_id, app_name, args, user_ctx))


async def _test_async(
    operation_id: str,
    app_name: str,
    args: dict,
    user_context: dict,
) -> None:
    import time
    import uuid

    from rich.panel import Panel
    from rich.syntax import Syntax

    from chuanyi.modes.tool import register_builtin_executors
    from chuanyi.orchestration.mode_dispatcher import (
        InlineFetchError,
        ModeNotImplementedError,
        UnknownModeError,
        dispatch,
    )
    from chuanyi.modes.tool.base import ToolExecutionError
    from chuanyi.registry.tool_store import get_registry
    from chuanyi.storage.db import session_factory

    register_builtin_executors()

    # 加载 Registry
    async with await session_factory() as session:
        registry = get_registry()
        await registry.load(session)

    tool = registry.get(app_name, operation_id)
    if tool is None:
        console.print(
            f"[red]✗ 未找到工具：{app_name}/{operation_id}[/]\n"
            f"[dim]用 `chuanyi tool list --app {app_name}` 看可用列表。[/]"
        )
        raise typer.Exit(1)

    trace_id = f"trace_cli_{uuid.uuid4().hex[:12]}"
    console.print(Panel(
        f"[bold]Tool[/]    {tool.operation_id}\n"
        f"[bold]Mode[/]    {tool.semantic_mode}\n"
        f"[bold]Method[/]  {tool.method}  {tool.path}\n"
        f"[bold]Args[/]    {args}\n"
        f"[bold]Trace[/]   {trace_id}",
        title="[cyan]🔧 直调工具[/]",
        border_style="cyan",
    ))

    start = time.perf_counter()
    try:
        action = await dispatch(
            tool=tool,
            args=args,
            user_context=user_context,
            trace_id=trace_id,
        )
    except (
        ModeNotImplementedError,
        UnknownModeError,
        InlineFetchError,
        ToolExecutionError,
    ) as exc:
        from chuanyi.errors import explain

        code = getattr(exc, "code", type(exc).__name__)
        info = explain(str(code) if code else "internal_error", detail=str(exc))
        console.print(Panel(
            f"[bold red]{info['code']}[/]\n\n"
            f"{info['message']}\n\n"
            f"[bold]下一步：[/]\n{info['next_step']}\n"
            + (f"\n[dim]文档：{info['docs_url']}[/]" if info.get("docs_url") else ""),
            title="✗ 失败",
            border_style="red",
        ))
        raise typer.Exit(2)
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]内部错误：{type(exc).__name__}: {exc}[/]")
        raise typer.Exit(2)

    duration_ms = int((time.perf_counter() - start) * 1000)

    payload = action.model_dump(mode="json", exclude_none=True)
    syntax = Syntax(
        json.dumps(payload, ensure_ascii=False, indent=2),
        "json",
        theme="monokai",
        line_numbers=False,
        word_wrap=True,
    )
    console.print(Panel(
        syntax,
        title=f"[green]✓ {action.type}.{action.subtype}[/]  ·  {duration_ms}ms",
        border_style="green",
    ))
