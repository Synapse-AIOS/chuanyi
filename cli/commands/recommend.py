"""chuanyi recommend-models —— 根据机器配置推荐模型组合。

用法：
    chuanyi recommend-models               交互式：探测 → 显示 Top5 → 询问应用
    chuanyi recommend-models --apply 1     直接应用第 1 个推荐到 chuanyi.yaml
    chuanyi recommend-models --json        机读模式（CI 用）
"""

from __future__ import annotations

import asyncio
import json
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from chuanyi.recommendations import (
    HardwareInfo,
    Recommendation,
    detect,
    recommend as run_recommend,
)

app = typer.Typer(
    name="recommend-models",
    help="探测机器配置并推荐 Top5 模型组合",
    invoke_without_command=True,
)

console = Console()


def _format_size(gb: int) -> str:
    return f"{gb} GB" if gb else "—"


def _print_hw(hw: HardwareInfo) -> None:
    chip = hw.gpu_name or hw.cpu_model or "?"
    if hw.is_apple_silicon:
        gpu = f"Apple Silicon ({hw.gpu_name})  统一内存 {_format_size(hw.ram_gb)}"
    elif hw.gpu_kind == "nvidia":
        gpu = f"NVIDIA {hw.gpu_name}  显存 {_format_size(hw.vram_gb)}"
    else:
        gpu = "无独立 GPU（CPU only）"

    body = (
        f"[bold]系统[/]      {hw.os_name} {hw.os_version}  ({hw.cpu_arch})\n"
        f"[bold]CPU[/]       {hw.cpu_count} 核  ·  {hw.cpu_model}\n"
        f"[bold]内存[/]      {_format_size(hw.ram_gb)}\n"
        f"[bold]GPU[/]       {gpu}\n"
        f"[bold]Ollama[/]    {'✓ 运行中（' + str(len(hw.ollama_models)) + ' 个模型）' if hw.has_ollama else '✗ 未运行'}\n"
        f"[bold]网络[/]      国内：{'✓' if hw.can_reach_cn else '✗'}   海外：{'✓' if hw.can_reach_global else '✗'}"
    )
    console.print(Panel(body, title="[cyan]🖥  机器探测[/]", border_style="cyan"))


def _print_recs(recs: list[Recommendation]) -> None:
    table = Table(
        title="\n📋 Top 推荐组合",
        show_lines=True,
        header_style="bold cyan",
    )
    table.add_column("#", style="bold", width=3)
    table.add_column("场景", width=24)
    table.add_column("主模型", width=22)
    table.add_column("备用链", width=30)
    table.add_column("月成本", width=10, justify="right")
    table.add_column("评分", width=6, justify="right")

    for r in recs:
        fb = " → ".join(m.name for m in r.fallback) or "—"
        cost = "本地" if r.monthly_cost_cny == 0 else f"¥{r.monthly_cost_cny:,.0f}"
        score = f"{r.score:.0f}"
        score_color = "green" if r.score >= 70 else "yellow" if r.score >= 50 else "red"
        table.add_row(
            str(r.rank),
            r.scenario.name,
            r.primary.name,
            fb,
            cost,
            f"[{score_color}]{score}[/]",
        )
    console.print(table)


def _print_detail(r: Recommendation) -> None:
    body = Text()
    body.append(f"{r.scenario.description}\n\n", style="dim")
    body.append("主模型：", style="bold")
    body.append(f"{r.primary.name}\n")
    body.append(f"  {r.primary.description}\n", style="dim")
    if r.primary.api_key_env:
        body.append(f"  需要环境变量：{r.primary.api_key_env}\n", style="dim")
    body.append("备用链：", style="bold")
    body.append(" → ".join(m.name for m in r.fallback) or "无")
    body.append("\n\n")

    if r.reasons:
        body.append("✓ 加分项：\n", style="green")
        for msg in r.reasons:
            body.append(f"  • {msg}\n", style="dim")

    if r.warnings:
        body.append("\n⚠ 待处理：\n", style="yellow")
        for w in r.warnings:
            body.append(f"  • {w}\n", style="dim")

    console.print(
        Panel(
            body,
            title=f"[bold]#{r.rank} {r.scenario.name}[/]  ·  评分 {r.score:.0f}  ·  月估 ¥{r.monthly_cost_cny:,.0f}",
            border_style="green" if r.score >= 70 else "yellow",
        )
    )


def _to_yaml_models_block(rec: Recommendation) -> str:
    """生成 chuanyi.yaml 的 models: 段（仅含本组合涉及的模型）。"""
    lines = ["models:"]
    seen = set()
    for m in [rec.primary] + rec.fallback:
        if m.name in seen:
            continue
        seen.add(m.name)
        lines.append(f"  - name: {m.name}")
        lines.append(f"    provider: {m.provider}")
        lines.append(f"    model_id: {m.model_id}")
        if m.base_url:
            lines.append(f"    base_url: {m.base_url}")
        if m.api_key_env:
            lines.append(f"    api_key_env: {m.api_key_env}")
        if m.max_context:
            lines.append(f"    max_context: {m.max_context}")
        lines.append(f"    description: \"{m.description}\"")
        lines.append("")

    lines.append("apps:")
    lines.append("  - name: demo-app")
    lines.append(f"    model_name: {rec.primary.name}")
    if rec.fallback:
        lines.append("    fallback_chain:")
        for m in rec.fallback:
            lines.append(f"      - {m.name}")
    return "\n".join(lines)


def _apply_to_yaml(rec: Recommendation, *, path: Path) -> None:
    """把推荐写入 chuanyi.yaml。如已存在 models: 段则用 .recommend.yaml 单独输出。"""
    block = _to_yaml_models_block(rec)
    if path.exists() and "models:" in path.read_text(encoding="utf-8"):
        side = path.with_suffix(".recommend.yaml")
        side.write_text(block, encoding="utf-8")
        console.print(
            f"\n[yellow]chuanyi.yaml 已存在 models: 段，避免覆盖。[/]\n"
            f"推荐配置已写入：[bold]{side}[/]\n"
            f"复制 / 合并到主配置后重启服务即可。"
        )
        return

    path.write_text(block, encoding="utf-8")
    console.print(f"\n[green]✓ 已写入 [bold]{path}[/][/]")


# ============================================================================
# 主命令
# ============================================================================


@app.callback()
def recommend_cmd(
    apply_index: Annotated[
        int | None,
        typer.Option("--apply", "-a", help="直接应用第 N 个推荐（1-based），跳过交互"),
    ] = None,
    output_json: Annotated[
        bool,
        typer.Option("--json", help="机读模式：输出 JSON 后退出"),
    ] = False,
    yaml_path: Annotated[
        str,
        typer.Option("--yaml", help="目标 yaml 路径"),
    ] = "chuanyi.yaml",
    top: Annotated[int, typer.Option("--top", help="返回前 N 个")] = 5,
) -> None:
    """探测机器并推荐 Top N 模型组合。"""

    # 探测
    hw = asyncio.run(detect())

    # 推荐
    recs = run_recommend(hw, top_n=top)

    # JSON 输出
    if output_json:
        out = {
            "hardware": {
                "os": hw.os_name,
                "cpu_arch": hw.cpu_arch,
                "cpu_model": hw.cpu_model,
                "cpu_count": hw.cpu_count,
                "ram_gb": hw.ram_gb,
                "gpu_kind": hw.gpu_kind,
                "gpu_name": hw.gpu_name,
                "vram_gb": hw.vram_gb,
                "has_ollama": hw.has_ollama,
                "ollama_models": hw.ollama_models,
                "can_reach_cn": hw.can_reach_cn,
                "can_reach_global": hw.can_reach_global,
            },
            "recommendations": [
                {
                    "rank": r.rank,
                    "scenario_id": r.scenario.id,
                    "name": r.scenario.name,
                    "score": r.score,
                    "monthly_cost_cny": r.monthly_cost_cny,
                    "primary": r.primary.name,
                    "fallback": [m.name for m in r.fallback],
                    "reasons": r.reasons,
                    "warnings": r.warnings,
                }
                for r in recs
            ],
        }
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return

    # 交互输出
    _print_hw(hw)
    _print_recs(recs)

    # 直接应用
    if apply_index is not None:
        if apply_index < 1 or apply_index > len(recs):
            console.print(f"[red]--apply {apply_index} 越界（共 {len(recs)} 个）[/]")
            sys.exit(1)
        chosen = recs[apply_index - 1]
        _print_detail(chosen)
        _apply_to_yaml(chosen, path=Path(yaml_path))
        return

    # 交互
    console.print()
    pick = typer.prompt(
        "查看详情或应用？输入数字 (1-{n}) 看详情；输入 'a数字' 直接应用，如 'a1'；q 退出".format(n=len(recs)),
        default="q",
    )
    pick = pick.strip().lower()
    if pick in ("q", "quit", "exit", ""):
        return

    apply_mode = pick.startswith("a")
    try:
        idx = int(pick.lstrip("a"))
    except ValueError:
        console.print("[red]非法输入。[/]")
        return
    if idx < 1 or idx > len(recs):
        console.print("[red]超出范围。[/]")
        return

    chosen = recs[idx - 1]
    _print_detail(chosen)

    if apply_mode:
        _apply_to_yaml(chosen, path=Path(yaml_path))
