"""chuanyi chat - 命令行对话工具。"""

from __future__ import annotations

import asyncio
import json
import sys
import uuid
from typing import Annotated

import httpx
import typer
from rich.console import Console
from rich.panel import Panel

console = Console()
app = typer.Typer(name="chat", help="命令行对话工具")


@app.callback(invoke_without_command=True)
def chat(
    ctx: typer.Context,
    message: Annotated[str | None, typer.Argument(help="用户消息")] = None,
    app_name: Annotated[str, typer.Option("--app", "-a", help="目标应用名")] = "demo-app",
    api_url: Annotated[str, typer.Option("--url", help="ChuanYi 服务地址")] = "http://localhost:8000",
    api_key: Annotated[str | None, typer.Option("--key", help="API Key（也可读 CHUANYI_DEV_API_KEY）")] = None,
    user_id: Annotated[str, typer.Option("--user-id", help="user_context.user_id")] = "cli-user",
    session_id: Annotated[str | None, typer.Option("--session", help="会话 ID（不传则自动生成）")] = None,
    trace: Annotated[bool, typer.Option("--trace", help="开启 trace 事件输出")] = False,
) -> None:
    """从命令行向 ChuanYi 发起一次对话，流式打印结果。

    用法：
      chuanyi chat "查询订单" --app demo-app
      chuanyi chat "你好" --key sk-app-xxx --trace
    """
    if ctx.invoked_subcommand is not None:
        return

    if not message:
        console.print("[red]✗ 请提供 message 参数[/]")
        console.print("用法: chuanyi chat \"你的消息\" --app demo-app")
        sys.exit(1)

    import os
    actual_key = api_key or os.environ.get("CHUANYI_DEV_API_KEY")
    if not actual_key:
        console.print("[red]✗ 缺少 API Key。设置 CHUANYI_DEV_API_KEY 环境变量或用 --key[/]")
        sys.exit(1)

    actual_session = session_id or f"cli_{uuid.uuid4().hex[:12]}"

    asyncio.run(_chat_async(
        api_url=api_url,
        api_key=actual_key,
        app_name=app_name,
        message=message,
        user_id=user_id,
        session_id=actual_session,
        trace=trace,
    ))


async def _chat_async(
    *,
    api_url: str,
    api_key: str,
    app_name: str,
    message: str,
    user_id: str,
    session_id: str,
    trace: bool,
) -> None:
    payload = {
        "app": app_name,
        "session_id": session_id,
        "message": message,
        "user_context": {"user_id": user_id},
        "options": {"stream": True, "trace": trace},
    }
    console.print(f"[cyan]👤 {message}[/]")
    console.print(f"[dim]session={session_id} app={app_name}[/]\n")

    try:
        async with httpx.AsyncClient(timeout=300) as client:
            async with client.stream(
                "POST",
                f"{api_url}/v1/chat",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Accept": "text/event-stream",
                    "Content-Type": "application/json",
                },
                json=payload,
            ) as resp:
                if resp.status_code != 200:
                    body = await resp.aread()
                    console.print(f"[red]✗ HTTP {resp.status_code}: {body.decode(errors='replace')}[/]")
                    sys.exit(1)

                event_name = "message"
                buffer = ""
                async for raw in resp.aiter_text():
                    buffer += raw
                    while "\n\n" in buffer:
                        block, buffer = buffer.split("\n\n", 1)
                        _handle_block(block, event_name_holder=[event_name])
    except httpx.HTTPError as exc:
        console.print(f"[red]✗ 请求失败: {exc}[/]")
        sys.exit(1)


def _handle_block(block: str, event_name_holder: list[str]) -> None:
    """解析一个 SSE 事件块并打印到控制台。"""
    event_name = "message"
    data_str = ""
    for line in block.split("\n"):
        if line.startswith(":"):
            continue
        if line.startswith("event:"):
            event_name = line[6:].strip()
        elif line.startswith("data:"):
            data_str = line[5:].strip()

    if not data_str:
        return

    try:
        data = json.loads(data_str)
    except json.JSONDecodeError:
        data = data_str

    if event_name == "text":
        text = data.get("content", "") if isinstance(data, dict) else str(data)
        console.print(f"[white]{text}[/]", end="")
    elif event_name == "action":
        _print_action(data if isinstance(data, dict) else {})
    elif event_name == "error":
        msg = data.get("message", str(data)) if isinstance(data, dict) else str(data)
        console.print(f"\n[red]✗ {msg}[/]")
    elif event_name == "done":
        if isinstance(data, dict):
            tokens = data.get("tokens", {}) or {}
            console.print(
                f"\n[dim]── 完成 · trace={data.get('trace_id')} "
                f"· {data.get('duration_ms')}ms "
                f"· tokens={tokens.get('total_tokens', 0)} ──[/]"
            )
    elif event_name == "trace":
        console.print(f"\n[dim italic]🔍 {json.dumps(data, ensure_ascii=False)}[/]")


def _print_action(action: dict) -> None:
    """美化打印 Action 卡片。"""
    if not action:
        return

    type_ = action.get("type", "?")
    subtype = action.get("subtype", "?")
    title = action.get("title", "")

    if subtype == "link":
        url = action.get("url", "")
        console.print()
        console.print(Panel(
            f"[bold cyan]🔗 {title}[/]\n[blue underline]{url}[/]",
            title=f"{type_}.{subtype}",
            border_style="cyan",
        ))
    elif subtype == "embed":
        url = action.get("url", "")
        console.print()
        console.print(Panel(
            f"[bold cyan]📺 {title}[/]\n嵌入: [blue]{url}[/]",
            title=f"{type_}.{subtype}",
            border_style="cyan",
        ))
    else:
        console.print()
        console.print(Panel(
            json.dumps(action, ensure_ascii=False, indent=2),
            title=f"{type_}.{subtype} (未细化渲染)",
            border_style="yellow",
        ))
