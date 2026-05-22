"""chuanyi openapi - OpenAPI 解析 / 导入命令。"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

console = Console()
app = typer.Typer(name="openapi", help="OpenAPI 解析与导入")


@app.command("parse")
def parse(
    source: Annotated[str, typer.Argument(help="OpenAPI URL 或文件路径")],
    base_url: Annotated[str, typer.Option(help="业务系统 base_url（兜底用）")] = "https://example.com",
) -> None:
    """解析 OpenAPI 文档，展示工具列表与警告（不入库）。

    用法：
      chuanyi openapi parse https://company.com/openapi.yaml
      chuanyi openapi parse ./openapi.yaml
    """
    asyncio.run(_parse_async(source, base_url))


async def _parse_async(source: str, base_url: str) -> None:
    from chuanyi.registry import fetch_openapi, parse_openapi

    # 自动判断 source 类型
    if source.startswith(("http://", "https://")):
        source_type = "openapi_url"
        kwargs = {"source_url": source}
    else:
        path = Path(source)
        if not path.exists():
            console.print(f"[red]✗ 文件不存在：{source}[/]")
            sys.exit(1)
        source_type = "openapi_file"
        kwargs = {"source_path": str(path)}

    console.print(f"[cyan]📥 拉取 {source}[/]")
    try:
        raw = await fetch_openapi(source_type=source_type, **kwargs)  # type: ignore[arg-type]
    except Exception as exc:  # noqa: BLE001
        console.print(f"[red]✗ 拉取失败：{exc}[/]")
        sys.exit(1)

    console.print(f"[cyan]🔍 解析（base_url={base_url}）[/]")
    result = parse_openapi(
        raw,
        toolset_name="cli-preview",
        app_name="cli-preview",
        base_url=base_url,
    )

    if result.has_errors():
        console.print("[red]✗ 解析失败：[/]")
        for err in result.errors:
            console.print(f"  - {err.message}")
        sys.exit(1)

    # 概览
    console.print(f"[green]✓ OpenAPI {result.info['openapi_version']} 解析成功[/]")
    console.print(f"  标题：{result.info['title']}")
    console.print(f"  版本：{result.info['version']}")
    console.print(f"  服务器：{', '.join(result.servers)}")
    console.print(f"  发现工具：[bold]{len(result.tools)}[/] 个")

    by_mode = {"link": 0, "inline": 0, "tool": 0}
    for tool in result.tools:
        by_mode[tool.semantic_mode] += 1
    console.print(f"    - 链接模式：{by_mode['link']}")
    console.print(f"    - 即时查询：{by_mode['inline']}")
    console.print(f"    - 工具执行：{by_mode['tool']}")

    # 工具表格
    if result.tools:
        table = Table(title="工具列表", show_lines=False)
        table.add_column("Mode", style="cyan", no_wrap=True)
        table.add_column("Method", style="magenta", no_wrap=True)
        table.add_column("Operation ID")
        table.add_column("Path")
        for tool in result.tools:
            table.add_row(
                tool.semantic_mode,
                tool.method,
                tool.operation_id,
                tool.path,
            )
        console.print(table)

    # 警告
    if result.warnings:
        console.print(f"\n[yellow]⚠ {len(result.warnings)} 个警告：[/]")
        for w in result.warnings[:20]:
            console.print(f"  [{w.level}] {w.message}")
        if len(result.warnings) > 20:
            console.print(f"  ... 另有 {len(result.warnings) - 20} 个警告")


@app.command("validate")
def validate(
    source: Annotated[str, typer.Argument(help="OpenAPI URL 或文件路径")],
) -> None:
    """仅校验 OpenAPI 文档，不入库不展示工具。"""
    asyncio.run(_parse_async(source, "https://example.com"))
