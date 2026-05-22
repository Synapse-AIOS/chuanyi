"""chuanyi install-local-model —— 一键装本地推理引擎 + 拉模型 + 注册到 ChuanYi。

策略：
    Mac 原生  → Ollama（Metal GPU 加速，brew install）
    Linux+NV  → 推荐 vLLM Docker（高吞吐）
    Linux 无 GPU → Docker Ollama
    Windows   → Ollama 原生

跑完会：
    1. Ollama / vLLM 装好且服务在跑
    2. 指定模型已下载
    3. ChuanYi DB 里注册一条 model 记录
    4. （可选）把 demo-app 默认模型切换到它
"""

from __future__ import annotations

import asyncio
import platform
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Annotated, Literal

import typer
from rich.console import Console
from rich.panel import Panel
from rich.progress import Progress, SpinnerColumn, TextColumn, BarColumn, TaskProgressColumn
from rich.table import Table

console = Console()
app = typer.Typer(
    name="install-local-model",
    help="一键装本地模型（Ollama / vLLM）+ 注册到 ChuanYi",
    invoke_without_command=True,
)

Engine = Literal["ollama", "vllm", "auto"]


# ============================================================================
# 本地模型目录 + 按机器推荐
# ============================================================================


@dataclass
class LocalModel:
    """Ollama 模型条目（仅用于推荐表）。"""

    tag: str
    """ollama pull 用的标签，如 qwen3:8b。"""

    size_gb: float
    """下载大小（FP16 量化估算）。"""

    min_ram_gb: int
    """运行时建议最小内存。"""

    chinese: int
    """中文能力评分 1-5。"""

    tool_calls: bool
    """工具调用支持。"""

    description: str = ""


# 重要的本地模型候选（按从小到大）
LOCAL_MODELS: list[LocalModel] = [
    LocalModel(
        tag="qwen3:1.7b",
        size_gb=1.4,
        min_ram_gb=4,
        chinese=4,
        tool_calls=True,
        description="超轻量，能跑就行的设备首选",
    ),
    LocalModel(
        tag="qwen3:4b",
        size_gb=2.6,
        min_ram_gb=8,
        chinese=4,
        tool_calls=True,
        description="低端设备 / 8GB 内存的均衡选",
    ),
    LocalModel(
        tag="qwen3:8b",
        size_gb=4.7,
        min_ram_gb=16,
        chinese=5,
        tool_calls=True,
        description="主流首选：中文好、工具调用稳、Mac 16+ GB 流畅",
    ),
    LocalModel(
        tag="qwen3:14b",
        size_gb=8.0,
        min_ram_gb=24,
        chinese=5,
        tool_calls=True,
        description="比 8B 强一档，需要 24+ GB 内存或 12+ GB 显存",
    ),
    LocalModel(
        tag="qwen3:32b",
        size_gb=18.0,
        min_ram_gb=48,
        chinese=5,
        tool_calls=True,
        description="接近 GPT-4 mini，需要 48+ GB 内存或 24+ GB 显存",
    ),
    LocalModel(
        tag="llama3.1:8b",
        size_gb=4.7,
        min_ram_gb=16,
        chinese=3,
        tool_calls=True,
        description="英文工具调用稳；中文一般",
    ),
    LocalModel(
        tag="qwen2.5:7b",
        size_gb=4.7,
        min_ram_gb=16,
        chinese=5,
        tool_calls=True,
        description="实测 tool_calls 最稳：原生 OpenAI 格式输出（非 markdown JSON）。中文好、Intel Mac 友好。强烈推荐本地首选。",
    ),
    LocalModel(
        tag="qwen2.5-coder:7b",
        size_gb=4.4,
        min_ram_gb=16,
        chinese=4,
        tool_calls=True,
        description="代码生成 / 改写专用；tool_calls 会包 markdown，不推荐做 Agent。",
    ),
    LocalModel(
        tag="deepseek-r1:7b",
        size_gb=4.7,
        min_ram_gb=16,
        chinese=4,
        tool_calls=False,
        description="思维链推理强；工具调用支持差",
    ),
]


def _effective_memory_gb(plat: dict) -> int:
    """估算可用于跑模型的内存（GB）。

    Apple Silicon → 统一内存（保留 4G 给系统）
    NVIDIA GPU   → 显存
    其他         → 系统内存（CPU 推理慢，仅做参考）
    """
    if plat.get("is_apple_silicon"):
        # ChuanYi 探测器已经填了 ram_gb；这里再独立读一次
        ram = _detect_ram_gb()
        return max(0, ram - 4)
    if plat.get("has_nvidia_smi"):
        vram = _detect_nvidia_vram_gb()
        if vram > 0:
            return vram
    return _detect_ram_gb()


def _detect_ram_gb() -> int:
    sys_name = platform.system()
    try:
        if sys_name == "Darwin":
            out = subprocess.check_output(
                ["sysctl", "-n", "hw.memsize"], text=True, timeout=1.5
            ).strip()
            return int(int(out) / (1024**3))
        if sys_name == "Linux":
            with open("/proc/meminfo", "r", encoding="utf-8") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return int(int(line.split()[1]) / (1024**2))
    except Exception:  # noqa: BLE001
        pass
    return 0


def _detect_nvidia_vram_gb() -> int:
    if not shutil.which("nvidia-smi"):
        return 0
    try:
        out = subprocess.check_output(
            ["nvidia-smi", "--query-gpu=memory.total", "--format=csv,noheader,nounits"],
            text=True,
            timeout=2.5,
        ).strip()
        first = out.splitlines()[0]
        return int(int(first) / 1024)
    except Exception:  # noqa: BLE001
        return 0


def _recommend_local_models(plat: dict, *, top: int = 4) -> list[tuple[LocalModel, str]]:
    """按机器配置选 top N 个候选。

    Returns:
        [(model, note), ...]，note 是给用户的简短理由。
    """
    eff = _effective_memory_gb(plat)
    chip = "Apple Silicon" if plat.get("is_apple_silicon") else (
        "NVIDIA GPU" if plat.get("has_nvidia_smi") else "CPU only"
    )

    out: list[tuple[LocalModel, str]] = []
    for m in LOCAL_MODELS:
        if m.min_ram_gb > eff + 4:
            # 内存差太多，不推荐
            continue
        gap = eff - m.min_ram_gb
        if gap < 0:
            note = f"⚠ 内存吃紧（{eff}GB / 建议 {m.min_ram_gb}GB），可能慢但能跑"
        elif gap < 8:
            note = f"✓ 刚好（{eff}GB / 建议 {m.min_ram_gb}GB）"
        else:
            note = f"✓ 流畅（{eff}GB / 建议 {m.min_ram_gb}GB）"
        out.append((m, note))

    # 排序：min_ram_gb 升序，先匹配最大不超的
    out.sort(key=lambda x: x[0].min_ram_gb)

    # 截断到 top N，但优先放离 eff 最近且不超的
    # 找出最大不超的索引
    fits = [i for i, (m, _) in enumerate(out) if m.min_ram_gb <= eff]
    if fits:
        # 把"刚刚好"的放最前
        best_idx = fits[-1]
        # 重新排：best、其前一个（更小，备选）、其后（warning）
        ranked = [out[best_idx]]
        # 备用：更小的（往前 1-2 个）
        for i in range(best_idx - 1, max(-1, best_idx - 3), -1):
            if i >= 0:
                ranked.append(out[i])
        # 高一档（warning）
        if best_idx + 1 < len(out):
            ranked.append(out[best_idx + 1])
        return ranked[:top]

    # 一个都不匹配（机器太小）
    return out[:top]


def _print_recommendations(
    plat: dict,
    candidates: list[tuple[LocalModel, str]],
) -> None:
    eff = _effective_memory_gb(plat)
    chip = (
        "Apple Silicon 统一内存"
        if plat.get("is_apple_silicon")
        else (
            "NVIDIA 显存"
            if plat.get("has_nvidia_smi")
            else "系统内存（CPU 推理）"
        )
    )

    console.print(Panel(
        f"[bold]{chip}[/]：{eff} GB 可用",
        title="💻 你的机器",
        border_style="cyan",
    ))

    if not candidates:
        console.print(
            "[yellow]⚠ 内存太小，本地跑不动任何主流模型。建议用云端：[/]\n"
            "  • DeepSeek（¥0.5/百万 token，最便宜）\n"
            "  • Doubao Lite（¥0.3/百万）"
        )
        return

    table = Table(
        title="\n📋 适合你这台机器的本地模型",
        show_lines=True,
        header_style="bold cyan",
    )
    table.add_column("#", width=3)
    table.add_column("模型", width=22)
    table.add_column("大小", width=10, justify="right")
    table.add_column("最低内存", width=10, justify="right")
    table.add_column("中文", width=6)
    table.add_column("工具调用", width=8)
    table.add_column("说明", width=40)
    for i, (m, note) in enumerate(candidates, start=1):
        cn = "⭐" * m.chinese
        tools = "✓" if m.tool_calls else "—"
        table.add_row(
            f"{i}",
            f"[bold]{m.tag}[/]" if i == 1 else m.tag,
            f"{m.size_gb:.1f} GB",
            f"{m.min_ram_gb} GB",
            cn,
            tools,
            f"{m.description}\n[dim]{note}[/]",
        )
    console.print(table)


# ============================================================================
# 平台探测
# ============================================================================


def _detect_platform() -> dict:
    """探测平台 → 推荐引擎。"""
    sys_name = platform.system()
    arch = platform.machine()

    info: dict = {
        "os": sys_name,
        "arch": arch,
        "is_mac": sys_name == "Darwin",
        "is_apple_silicon": sys_name == "Darwin" and arch in ("arm64", "aarch64"),
        "is_linux": sys_name == "Linux",
        "is_windows": sys_name == "Windows",
        "has_brew": bool(shutil.which("brew")),
        "has_docker": bool(shutil.which("docker")),
        "has_nvidia_smi": bool(shutil.which("nvidia-smi")),
        "has_ollama": bool(shutil.which("ollama")),
    }

    # 推荐引擎
    if info["is_apple_silicon"]:
        info["recommended_engine"] = "ollama"
        info["mode"] = "native"  # brew install
        info["reason"] = "Mac (Apple Silicon)：原生 Ollama 能拿 Metal GPU 加速，速度最快"
    elif info["is_mac"]:
        info["recommended_engine"] = "ollama"
        info["mode"] = "native"
        info["reason"] = "Mac (Intel)：原生 Ollama，CPU 推理；7B 模型推理 ~5 token/s，14B 更慢"
    elif info["is_linux"] and info["has_nvidia_smi"]:
        info["recommended_engine"] = "ollama"
        info["mode"] = "native"
        info["reason"] = "Linux+NVIDIA：原生 Ollama 简单，要更高吞吐再换 vLLM"
    elif info["is_linux"]:
        info["recommended_engine"] = "ollama"
        info["mode"] = "docker"
        info["reason"] = "Linux 无 GPU：Docker Ollama 隔离干净"
    elif info["is_windows"]:
        info["recommended_engine"] = "ollama"
        info["mode"] = "native"
        info["reason"] = "Windows 走原生 Ollama 安装包"
    else:
        info["recommended_engine"] = "ollama"
        info["mode"] = "native"
        info["reason"] = "兜底：Ollama"

    return info


# ============================================================================
# Ollama 装 / 起 / 拉模型
# ============================================================================


def _install_ollama_native(plat: dict) -> bool:
    """Mac/Linux 原生装 Ollama。返回 True 表示装成功 / 已装。"""
    if plat["has_ollama"]:
        console.print("[green]✓[/] Ollama 已经装了")
        return True

    if plat["is_mac"]:
        if plat["has_brew"]:
            console.print("[cyan]→[/] 用 brew 装 Ollama ...")
            try:
                subprocess.check_call(["brew", "install", "ollama"])
                return True
            except subprocess.CalledProcessError as exc:
                console.print(f"[red]✗ brew install 失败：{exc}[/]")
                console.print(
                    "[yellow]  手动装：https://ollama.com/download[/]"
                )
                return False
        else:
            console.print(
                "[yellow]⚠ Mac 没装 brew。请去 https://ollama.com/download 下载 dmg。[/]"
            )
            return False

    if plat["is_linux"]:
        console.print("[cyan]→[/] 用官方脚本装 Ollama ...")
        try:
            subprocess.check_call(
                ["sh", "-c", "curl -fsSL https://ollama.com/install.sh | sh"]
            )
            return True
        except subprocess.CalledProcessError as exc:
            console.print(f"[red]✗ 安装失败：{exc}[/]")
            return False

    console.print("[yellow]⚠ Windows 请手动下载安装包：https://ollama.com/download[/]")
    return False


def _install_ollama_docker() -> bool:
    """用 Docker 起 Ollama 容器。"""
    # 先检查是否已经有容器
    try:
        out = subprocess.check_output(
            ["docker", "ps", "-a", "--format", "{{.Names}}"],
            text=True,
            timeout=5.0,
        )
        if "chuanyi-ollama" in out.split():
            console.print("[green]✓[/] chuanyi-ollama 容器已存在")
            # 启动它
            subprocess.run(["docker", "start", "chuanyi-ollama"], check=False)
            return True
    except Exception:  # noqa: BLE001
        pass

    console.print("[cyan]→[/] 启动 Docker Ollama 容器（首次会拉镜像）...")

    # GPU 支持探测
    gpu_args = []
    try:
        subprocess.check_output(
            ["docker", "info"], stderr=subprocess.DEVNULL, timeout=3.0
        )
    except Exception:  # noqa: BLE001
        console.print("[red]✗ Docker 守护进程没起[/]")
        return False

    # 检测 nvidia-container-runtime
    try:
        info_out = subprocess.check_output(["docker", "info"], text=True, timeout=5.0)
        if "nvidia" in info_out.lower():
            gpu_args = ["--gpus", "all"]
    except Exception:  # noqa: BLE001
        pass

    cmd = [
        "docker", "run", "-d",
        "--name", "chuanyi-ollama",
        "-p", "11434:11434",
        "-v", "chuanyi-ollama-data:/root/.ollama",
        *gpu_args,
        "ollama/ollama:latest",
    ]
    try:
        subprocess.check_call(cmd)
        return True
    except subprocess.CalledProcessError as exc:
        console.print(f"[red]✗ docker run 失败：{exc}[/]")
        return False


async def _wait_ollama(timeout: int = 60) -> bool:
    """等 Ollama 端口起来。"""
    import httpx

    start = time.time()
    while time.time() - start < timeout:
        try:
            async with httpx.AsyncClient(timeout=1.0) as client:
                resp = await client.get("http://localhost:11434/api/tags")
                if resp.status_code == 200:
                    return True
        except Exception:  # noqa: BLE001
            pass
        await asyncio.sleep(1)
    return False


def _start_ollama_native(plat: dict) -> bool:
    """启动原生 Ollama 服务（如果没在跑）。"""
    # 先看下是不是已经在跑
    import socket

    s = socket.socket()
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", 11434))
        s.close()
        console.print("[green]✓[/] Ollama 已在 11434 端口跑")
        return True
    except OSError:
        pass

    # 启动 ollama serve（后台）
    console.print("[cyan]→[/] 启动 Ollama 服务 ...")
    if plat["is_mac"]:
        # 用 launchctl 或直接 nohup
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    else:
        subprocess.Popen(
            ["ollama", "serve"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )

    # 等起来
    return asyncio.run(_wait_ollama(timeout=15))


async def _pull_ollama_model(model: str, *, in_docker: bool = False) -> bool:
    """拉模型（流式输出进度）。"""
    import httpx

    url = "http://localhost:11434/api/pull"
    payload = {"name": model, "stream": True}

    console.print(f"[cyan]→[/] 拉模型 [bold]{model}[/]（首次约 5–10 分钟）...")

    with Progress(
        SpinnerColumn(),
        TextColumn("[bold]{task.description}"),
        BarColumn(),
        TaskProgressColumn(),
        console=console,
    ) as progress:
        task = progress.add_task(model, total=100)
        last_status = ""
        try:
            async with httpx.AsyncClient(timeout=None) as client:
                async with client.stream("POST", url, json=payload) as resp:
                    async for line in resp.aiter_lines():
                        if not line.strip():
                            continue
                        import json

                        try:
                            data = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        status = data.get("status", "")
                        if status != last_status:
                            progress.update(task, description=f"{model} · {status}")
                            last_status = status
                        if "completed" in data and "total" in data and data["total"]:
                            pct = data["completed"] / data["total"] * 100
                            progress.update(task, completed=pct)
                        if data.get("status") == "success":
                            progress.update(task, completed=100)
                            return True
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]✗ 拉取失败：{exc}[/]")
            return False
    return True


# ============================================================================
# 注册到 ChuanYi DB
# ============================================================================


async def _register_to_db(
    *,
    name: str,
    model_id: str,
    base_url: str,
    description: str,
    switch_app: str | None = None,
) -> None:
    """在 ChuanYi models 表写一条；可选把 demo-app 切到它。"""
    from sqlalchemy import select, update

    from chuanyi.storage.db import session_factory
    from chuanyi.storage.models import App, Model

    async with await session_factory() as session:
        existing = (
            await session.execute(select(Model).where(Model.name == name))
        ).scalar_one_or_none()
        if existing:
            existing.base_url = base_url
            existing.model_id = model_id
            existing.description = description
            console.print(f"[green]✓[/] 已更新 model 记录：{name}")
        else:
            session.add(
                Model(
                    name=name,
                    provider="openai_compat",
                    base_url=base_url,
                    model_id=model_id,
                    api_key_env=None,
                    temperature=0.1,
                    max_tokens=4096,
                    timeout_seconds=120,
                    extra={},
                    capabilities={
                        "function_calling": True,
                        "streaming": True,
                        "max_context": 32768,
                    },
                    description=description,
                )
            )
            console.print(f"[green]✓[/] 注册新 model：{name}")

        if switch_app:
            await session.execute(
                update(App).where(App.name == switch_app).values(model_name=name)
            )
            console.print(f"[green]✓[/] 切换 app [bold]{switch_app}[/] 默认模型 → [bold]{name}[/]")

        await session.commit()


# ============================================================================
# 主命令
# ============================================================================


@app.callback()
def install_local(
    engine: Annotated[
        str,
        typer.Option("--engine", help="ollama / vllm / auto"),
    ] = "auto",
    model: Annotated[
        str,
        typer.Option(
            "--model", "-m",
            help="模型 ID（如 qwen3:8b）；写 'auto' 让脚本按机器配置推荐",
        ),
    ] = "auto",
    mode: Annotated[
        str,
        typer.Option(
            "--mode",
            help="装法：auto（默认按平台选）/ native（直装）/ docker（容器）",
        ),
    ] = "auto",
    register: Annotated[
        bool,
        typer.Option("--register/--no-register", help="是否写入 ChuanYi DB"),
    ] = True,
    switch_app: Annotated[
        str,
        typer.Option("--switch-app", help="把哪个 app 切到这个模型；空字符串=不切"),
    ] = "demo-app",
    yes: Annotated[
        bool,
        typer.Option("--yes", "-y", help="跳过确认"),
    ] = False,
) -> None:
    """探测 → 装 → 拉 → 注册的一站式命令。"""

    plat = _detect_platform()

    # 模型推荐：--model auto 时按机器配置选；明确指定的就直接用
    actual_model = model
    if model == "auto":
        candidates = _recommend_local_models(plat)
        _print_recommendations(plat, candidates)
        if not candidates:
            console.print("[red]✗ 没有合适的本地模型，建议用云端。[/]")
            raise typer.Exit(1)

        if yes:
            actual_model = candidates[0][0].tag
            console.print(f"\n[green]→[/] 自动选用 [bold]{actual_model}[/]（top1）")
        else:
            choice = typer.prompt(
                f"\n输入数字选模型（1-{len(candidates)}），回车默认 1，q 退出",
                default="1",
            )
            if choice.strip().lower() in ("q", "quit", "exit"):
                raise typer.Exit(0)
            try:
                idx = int(choice)
            except ValueError:
                console.print("[red]非法输入。[/]")
                raise typer.Exit(1)
            if idx < 1 or idx > len(candidates):
                console.print("[red]超出范围。[/]")
                raise typer.Exit(1)
            actual_model = candidates[idx - 1][0].tag

    # 注意：plat 显示用，下面 mode 决策在后面做
    pass

    # 决定 engine
    actual_engine = engine if engine != "auto" else plat["recommended_engine"]
    if actual_engine != "ollama":
        console.print(f"[yellow]⚠ engine={actual_engine} 暂未实现，先用 ollama[/]")
        actual_engine = "ollama"

    # 决定 native vs docker
    if mode == "auto":
        use_docker_actual = plat["mode"] == "docker"
        chosen_reason = plat["reason"]
    elif mode == "docker":
        use_docker_actual = True
        chosen_reason = "用户指定 --mode docker"
    elif mode == "native":
        use_docker_actual = False
        chosen_reason = "用户指定 --mode native"
    else:
        console.print(f"[red]未知 --mode：{mode}（用 auto/native/docker）[/]")
        raise typer.Exit(1)

    # Mac 选 docker 时强烈警告
    if use_docker_actual and plat.get("is_mac"):
        console.print(Panel(
            "[bold yellow]⚠ Mac 上用 Docker 跑 Ollama：[/]\n\n"
            "  • Docker for Mac 拿不到 Apple Silicon 的 Metal GPU\n"
            "  • 你会得到 [bold red]10× 慢[/] 的纯 CPU 推理（7B 模型 ~2 token/s）\n"
            "  • 强烈建议改 --mode native（brew install ollama）",
            title="性能警告",
            border_style="yellow",
        ))
        if not yes and not typer.confirm("还是用 Docker？", default=False):
            console.print("[green]→[/] 改为 native")
            use_docker_actual = False
            chosen_reason = "Mac 平台改回 native（性能考量）"

    # Linux 选 native 时温和提示
    if not use_docker_actual and plat.get("is_linux") and mode == "native":
        if plat.get("has_nvidia_smi"):
            console.print(
                "[dim]→ Linux + NVIDIA：原生 Ollama 需要先装 cuda 驱动；如未配好建议改 docker[/]"
            )
        else:
            console.print(
                "[dim]→ Linux 无 GPU：原生 / docker 性能基本一致，docker 隔离更干净[/]"
            )

    chosen_mode = "Docker" if use_docker_actual else "原生"

    # 安装计划总结（让用户看清楚要做什么）
    console.print(Panel(
        f"[bold]系统[/]      {plat['os']} · {plat['arch']}\n"
        f"[bold]引擎[/]      Ollama\n"
        f"[bold]装法[/]      [cyan]{chosen_mode}[/]\n"
        f"[bold]理由[/]      {chosen_reason}\n\n"
        f"[bold]模型[/]      {actual_model}\n"
        f"[bold]切换 app[/]  {switch_app or '不切'}",
        title="[cyan]🚀 ChuanYi 本地模型一键装 · 计划[/]",
        border_style="cyan",
    ))

    if not yes:
        if not typer.confirm("继续？", default=True):
            raise typer.Exit(0)

    # ── 1. 装 ──
    console.print("\n[bold]Step 1/4[/] 装 Ollama")
    ok = _install_ollama_docker() if use_docker_actual else _install_ollama_native(plat)
    if not ok:
        raise typer.Exit(1)

    # ── 2. 起服务 ──
    console.print("\n[bold]Step 2/4[/] 启动 Ollama 服务")
    if use_docker_actual:
        # Docker 模式上面已经 docker run -d 了，等就行
        if not asyncio.run(_wait_ollama(timeout=30)):
            console.print("[red]✗ Ollama 启动超时[/]")
            raise typer.Exit(1)
        console.print("[green]✓[/] Ollama 服务可达")
    else:
        if not _start_ollama_native(plat):
            console.print("[red]✗ Ollama 启动失败[/]")
            raise typer.Exit(1)

    # ── 3. 拉模型 ──
    console.print(f"\n[bold]Step 3/4[/] 拉模型 {actual_model}")
    if not asyncio.run(_pull_ollama_model(actual_model, in_docker=use_docker_actual)):
        raise typer.Exit(1)

    # ── 4. 注册到 DB ──
    logical_name = f"local-{actual_model.replace(':', '-').replace('/', '-')}"
    if register:
        console.print("\n[bold]Step 4/4[/] 注册到 ChuanYi 数据库")
        base_url = "http://localhost:11434/v1"
        try:
            asyncio.run(
                _register_to_db(
                    name=logical_name,
                    model_id=actual_model,
                    base_url=base_url,
                    description=f"本地 Ollama 跑 {actual_model}",
                    switch_app=switch_app or None,
                )
            )
        except Exception as exc:  # noqa: BLE001
            console.print(f"[red]✗ DB 注册失败：{exc}[/]")
            console.print(
                "[yellow]  手动注册：用 chuanyi.yaml 加 model 段 + 重启后端[/]"
            )
            raise typer.Exit(1)
    else:
        console.print("\n[yellow]Step 4/4 跳过（--no-register）[/]")

    # 完成
    console.print()
    console.print(Panel(
        f"[green]✓ 完成！[/]\n\n"
        f"模型：[bold]{actual_model}[/]\n"
        f"端点：http://localhost:11434/v1\n"
        + (f"已注册到 ChuanYi DB，名为 [bold]{logical_name}[/]\n"
           if register else "")
        + (f"App [bold]{switch_app}[/] 默认模型已切换到本地模型\n"
           if register and switch_app else "")
        + "\n[dim]重启后端让 DB 改动生效（mac-up.sh 终端 Ctrl+C 再起）[/]",
        title="🎉",
        border_style="green",
    ))
