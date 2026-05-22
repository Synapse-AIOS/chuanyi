"""chuanyi setup-model —— 模型一键引导式向导。

把"选模型 + 装引擎 + 拉模型 + 改 .env + 写 DB + 切换 app" 压缩成一条命令。

四种路径：
  1. 本地（Ollama）       → 复用 install-local-model 全套
  2. 国内云端（DeepSeek/Qwen-Max/Doubao/GLM/Kimi）→ 输入 key、写 DB
  3. 海外云端（Claude/GPT-4o/Gemini）              → 输入 key、写 DB（先探测网络）
  4. 自定义 endpoint（vLLM / OpenRouter / 内网模型）→ 手填 base_url/model_id/key
"""

from __future__ import annotations

import asyncio
import os
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import typer
from rich.console import Console
from rich.panel import Panel
from rich.prompt import Prompt
from rich.table import Table

console = Console()
app = typer.Typer(
    name="setup-model",
    help="引导式模型配置：本地 / 国内云端 / 海外云端 / 自定义",
    invoke_without_command=True,
)


# ============================================================================
# 云端模型预设（与 chuanyi/recommendations/catalog.py 同步）
# ============================================================================


@dataclass
class CloudModel:
    name: str
    """逻辑名（写入 DB models.name）。"""
    provider: str
    """openai_compat / anthropic / gemini / openai。"""
    model_id: str
    base_url: str
    api_key_env: str
    description: str
    region: Literal["cn", "global"]
    register_url: str
    """注册 / 拿 key 的链接。"""
    cost_hint: str = ""


CN_MODELS: list[CloudModel] = [
    CloudModel(
        name="deepseek-v3",
        provider="openai_compat",
        model_id="deepseek-chat",
        base_url="https://api.deepseek.com/v1",
        api_key_env="DEEPSEEK_API_KEY",
        description="价格屠夫 + 工具调用稳。开发首选。",
        region="cn",
        register_url="https://platform.deepseek.com/api_keys",
        cost_hint="约 ¥10/月（按 100 次/天）",
    ),
    CloudModel(
        name="deepseek-r1",
        provider="openai_compat",
        model_id="deepseek-reasoner",
        base_url="https://api.deepseek.com/v1",
        api_key_env="DEEPSEEK_API_KEY",
        description="推理模型，思维链强。复杂数学/代码用。",
        region="cn",
        register_url="https://platform.deepseek.com/api_keys",
        cost_hint="约 ¥30/月",
    ),
    CloudModel(
        name="qwen-max",
        provider="openai_compat",
        model_id="qwen-max",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="DASHSCOPE_API_KEY",
        description="阿里云旗舰，中文最强 + 国产合规。",
        region="cn",
        register_url="https://dashscope.console.aliyun.com/apiKey",
        cost_hint="约 ¥150/月",
    ),
    CloudModel(
        name="qwen-plus",
        provider="openai_compat",
        model_id="qwen-plus",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="DASHSCOPE_API_KEY",
        description="Qwen-Plus 性价比中端，128K 长上下文。",
        region="cn",
        register_url="https://dashscope.console.aliyun.com/apiKey",
        cost_hint="约 ¥30/月",
    ),
    CloudModel(
        name="doubao-lite",
        provider="openai_compat",
        model_id="${DOUBAO_LITE_ENDPOINT_ID}",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key_env="ARK_API_KEY",
        description="豆包 Lite，超便宜，简单任务足够。",
        region="cn",
        register_url="https://console.volcengine.com/ark",
        cost_hint="约 ¥3/月",
    ),
    CloudModel(
        name="glm-4-6",
        provider="openai_compat",
        model_id="glm-4-plus",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        api_key_env="ZHIPUAI_API_KEY",
        description="智谱 GLM-4.6，国产硬件适配最完善（昇腾/海光）。",
        region="cn",
        register_url="https://open.bigmodel.cn/usercenter/apikeys",
        cost_hint="约 ¥40/月",
    ),
    CloudModel(
        name="kimi-k2",
        provider="openai_compat",
        model_id="moonshot-v1-128k",
        base_url="https://api.moonshot.cn/v1",
        api_key_env="MOONSHOT_API_KEY",
        description="Moonshot Kimi-K2，长上下文 200K 优势。",
        region="cn",
        register_url="https://platform.moonshot.cn/console/api-keys",
        cost_hint="约 ¥100/月",
    ),
]

GLOBAL_MODELS: list[CloudModel] = [
    CloudModel(
        name="claude-sonnet-4-6",
        provider="anthropic",
        model_id="claude-sonnet-4-6",
        base_url="https://api.anthropic.com",
        api_key_env="ANTHROPIC_API_KEY",
        description="Claude Sonnet 4.6，工具调用最稳，指令遵循强。",
        region="global",
        register_url="https://console.anthropic.com/settings/keys",
        cost_hint="约 ¥200/月",
    ),
    CloudModel(
        name="claude-haiku-4-5",
        provider="anthropic",
        model_id="claude-haiku-4-5-20251001",
        base_url="https://api.anthropic.com",
        api_key_env="ANTHROPIC_API_KEY",
        description="Claude Haiku 4.5，便宜且能力强。",
        region="global",
        register_url="https://console.anthropic.com/settings/keys",
        cost_hint="约 ¥30/月",
    ),
    CloudModel(
        name="gpt-4o",
        provider="openai",
        model_id="gpt-4o",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        description="GPT-4o 多模态旗舰，业界标杆。",
        region="global",
        register_url="https://platform.openai.com/api-keys",
        cost_hint="约 ¥250/月",
    ),
    CloudModel(
        name="gpt-4o-mini",
        provider="openai",
        model_id="gpt-4o-mini",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        description="GPT-4o Mini，便宜且能力够用。",
        region="global",
        register_url="https://platform.openai.com/api-keys",
        cost_hint="约 ¥15/月",
    ),
    CloudModel(
        name="gemini-2-5-pro",
        provider="gemini",
        model_id="gemini-2.5-pro",
        base_url="",
        api_key_env="GOOGLE_API_KEY",
        description="Gemini 2.5 Pro，1M 超长上下文 + 多模态。",
        region="global",
        register_url="https://aistudio.google.com/app/apikey",
        cost_hint="约 ¥100/月",
    ),
    CloudModel(
        name="gemini-2-0-flash",
        provider="gemini",
        model_id="gemini-2.0-flash",
        base_url="",
        api_key_env="GOOGLE_API_KEY",
        description="Gemini 2.0 Flash，便宜的长上下文选手。",
        region="global",
        register_url="https://aistudio.google.com/app/apikey",
        cost_hint="约 ¥10/月",
    ),
]


# ============================================================================
# DB / .env 写入
# ============================================================================


async def _register_cloud_model(
    *,
    cm: CloudModel,
    api_key_value: str | None,
    switch_app: str | None,
) -> None:
    """把云端模型写入 ChuanYi DB（更新 or 插入）+ 可选切换 app。"""
    from sqlalchemy import select, update

    from chuanyi.storage.db import session_factory
    from chuanyi.storage.models import App, Model

    async with await session_factory() as session:
        existing = (
            await session.execute(select(Model).where(Model.name == cm.name))
        ).scalar_one_or_none()
        if existing:
            existing.provider = cm.provider
            existing.base_url = cm.base_url
            existing.model_id = cm.model_id
            existing.api_key_env = cm.api_key_env
            existing.description = cm.description
            console.print(f"[green]✓[/] 已更新 model：[bold]{cm.name}[/]")
        else:
            session.add(
                Model(
                    name=cm.name,
                    provider=cm.provider,
                    base_url=cm.base_url,
                    model_id=cm.model_id,
                    api_key_env=cm.api_key_env,
                    temperature=0.1,
                    max_tokens=4096,
                    timeout_seconds=60,
                    extra={},
                    capabilities={
                        "function_calling": True,
                        "streaming": True,
                        "max_context": 32768,
                    },
                    description=cm.description,
                )
            )
            console.print(f"[green]✓[/] 注册新 model：[bold]{cm.name}[/]")

        if switch_app:
            await session.execute(
                update(App).where(App.name == switch_app).values(model_name=cm.name)
            )
            console.print(f"[green]✓[/] 切换 app [bold]{switch_app}[/] → [bold]{cm.name}[/]")

        await session.commit()


def _ensure_env_var(key: str, value: str, *, env_file: Path) -> None:
    """把 KEY=VALUE 写入 .env（已存在就更新）+ 注入当前进程。"""
    os.environ[key] = value

    if not env_file.exists():
        env_file.write_text(f"{key}={value}\n", encoding="utf-8")
        console.print(f"[green]✓[/] 已新建 [bold].env[/] 并写入 {key}")
        return

    text = env_file.read_text(encoding="utf-8")
    pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
    if pattern.search(text):
        new_text = pattern.sub(f"{key}={value}", text)
        if new_text != text:
            env_file.write_text(new_text, encoding="utf-8")
            console.print(f"[green]✓[/] 已更新 .env 中的 {key}")
        else:
            console.print(f"[dim]→ .env 中 {key} 已是当前值[/]")
    else:
        # append
        sep = "" if text.endswith("\n") else "\n"
        env_file.write_text(text + sep + f"{key}={value}\n", encoding="utf-8")
        console.print(f"[green]✓[/] 已追加 {key} 到 .env")


def _find_env_file() -> Path:
    """从 cwd 向上找项目根的 .env，找不到返回 cwd/.env。"""
    here = Path.cwd().resolve()
    for parent in [here, *list(here.parents)[:5]]:
        if (parent / "pyproject.toml").exists():
            return parent / ".env"
    return here / ".env"


# ============================================================================
# 子流程：本地 / 国内 / 海外 / 自定义
# ============================================================================


def _flow_local(switch_app: str) -> None:
    """复用 install-local-model 的全部逻辑。"""
    console.print()
    console.print(Panel(
        "本地 Ollama：免费、隐私、不用网；速度看你机器。",
        title="🏠 本地模型",
        border_style="green",
    ))
    # 直接调 install-local-model 的实现
    from cli.commands.install_local import install_local

    install_local(
        engine="auto",
        model="auto",
        mode="auto",
        register=True,
        switch_app=switch_app,
        yes=False,
    )


def _flow_cloud(models: list[CloudModel], switch_app: str, *, region_label: str) -> None:
    table = Table(
        title=f"\n📋 {region_label} 模型",
        show_lines=True,
        header_style="bold cyan",
    )
    table.add_column("#", width=3)
    table.add_column("名称", width=20)
    table.add_column("说明", width=42)
    table.add_column("月成本估", width=18)
    for i, m in enumerate(models, start=1):
        table.add_row(str(i), f"[bold]{m.name}[/]", m.description, m.cost_hint)
    console.print(table)

    choice = Prompt.ask(
        f"\n选哪一个？输入数字 (1-{len(models)})，q 退出",
        default="1",
    )
    if choice.strip().lower() in ("q", "quit", "exit"):
        raise typer.Exit(0)
    try:
        idx = int(choice)
    except ValueError:
        console.print("[red]非法输入。[/]")
        raise typer.Exit(1)
    if idx < 1 or idx > len(models):
        console.print("[red]超出范围。[/]")
        raise typer.Exit(1)

    cm = models[idx - 1]

    # API Key
    existing_key = os.environ.get(cm.api_key_env, "")
    masked = (existing_key[:4] + "***" + existing_key[-4:]) if existing_key else ""

    console.print(Panel(
        f"[bold]模型[/]      {cm.name}\n"
        f"[bold]协议[/]      {cm.provider}\n"
        f"[bold]Endpoint[/]  {cm.base_url or '(SDK 默认)'}\n\n"
        f"[bold]需要 API Key 环境变量：[/]{cm.api_key_env}\n"
        f"[bold]注册 / 获取 Key：[/]{cm.register_url}\n"
        + (f"\n[dim]检测到当前已配置：{masked}[/]" if existing_key else ""),
        title=f"📝 {cm.name} 配置",
        border_style="cyan",
    ))

    if existing_key:
        keep = typer.confirm(
            f"环境变量 {cm.api_key_env} 已经设置（{masked}），保留？",
            default=True,
        )
        api_key_value = existing_key if keep else None
    else:
        api_key_value = None

    if not api_key_value:
        api_key_value = Prompt.ask(
            f"输入 {cm.api_key_env} 的值（粘贴后回车，留空跳过）",
            password=True,
            default="",
        )
        if not api_key_value.strip():
            console.print(
                "[yellow]⚠ 没填 key，仅写 DB；下次启动后端会因缺 key 失败。[/]"
            )
            api_key_value = None

    # 写 .env
    if api_key_value:
        env_file = _find_env_file()
        _ensure_env_var(cm.api_key_env, api_key_value, env_file=env_file)

    # 写 DB
    asyncio.run(_register_cloud_model(
        cm=cm, api_key_value=api_key_value, switch_app=switch_app or None,
    ))

    # 完成
    console.print(Panel(
        f"[green]✓ 完成！[/]\n\n"
        f"模型：[bold]{cm.name}[/]\n"
        + (f"App [bold]{switch_app}[/] 默认模型已切换\n" if switch_app else "")
        + (f"API Key 已写入 .env\n" if api_key_value else "")
        + "\n[dim]在 mac-up.sh 终端 Ctrl+C 再起一次让 .env 改动生效[/]",
        title="🎉",
        border_style="green",
    ))


def _flow_custom(switch_app: str) -> None:
    console.print(Panel(
        "自定义 endpoint：vLLM / TGI / LMDeploy / OpenRouter / 内网部署 等。\n"
        "[dim]协议默认 openai_compat（绝大多数都兼容），如果是 Anthropic / Gemini 自有协议另行处理。[/]",
        title="🔧 自定义",
        border_style="cyan",
    ))

    name = Prompt.ask("逻辑模型名（如 my-vllm-qwen）")
    model_id = Prompt.ask("model_id（API 实际 model 字段）")
    base_url = Prompt.ask("base_url（如 http://10.0.0.5:8000/v1）")
    api_key_env_default = "CUSTOM_API_KEY"
    api_key_env = Prompt.ask("API Key 环境变量名（无 key 留空）", default="")

    api_key_value = ""
    if api_key_env:
        api_key_value = Prompt.ask(
            f"{api_key_env} 的值（粘贴后回车，留空跳过）",
            password=True,
            default="",
        )
        if api_key_value:
            env_file = _find_env_file()
            _ensure_env_var(api_key_env, api_key_value, env_file=env_file)

    cm = CloudModel(
        name=name,
        provider="openai_compat",
        model_id=model_id,
        base_url=base_url,
        api_key_env=api_key_env or "",
        description="自定义 endpoint",
        region="cn",
        register_url="",
    )
    asyncio.run(_register_cloud_model(
        cm=cm, api_key_value=api_key_value or None, switch_app=switch_app or None,
    ))

    console.print(Panel(
        f"[green]✓ 完成！[/]\n模型：[bold]{name}[/]\nendpoint：{base_url}",
        border_style="green",
    ))


# ============================================================================
# 主入口
# ============================================================================


@app.callback()
def setup_model(
    switch_app: Annotated[
        str,
        typer.Option("--switch-app", help="装完切到哪个 app；空字符串 = 不切"),
    ] = "demo-app",
) -> None:
    """模型配置一站式向导。"""

    console.print(Panel(
        "[bold cyan]ChuanYi 模型配置向导[/]\n"
        "[dim]4 类选择，全程引导。已经知道要装啥可以直接跑：[/]\n"
        "  • [bold]chuanyi install-local-model[/]   本地 Ollama\n"
        "  • [bold]chuanyi recommend-models[/]      看 Top5 推荐",
        title="🧙 setup-model",
        border_style="cyan",
    ))

    # 网络可达性快速探测（用于推荐第 2 还是第 3 项）
    can_reach_global = False
    try:
        import httpx

        async def _probe():
            async with httpx.AsyncClient(timeout=2.5) as c:
                try:
                    r = await c.head("https://api.openai.com")
                    return 100 <= r.status_code < 600
                except Exception:  # noqa: BLE001
                    return False
        can_reach_global = asyncio.run(_probe())
    except Exception:  # noqa: BLE001
        pass

    options = [
        ("1", "🏠 本地（Ollama）", "免费、隐私好；速度看机器；适合开发 / POC"),
        ("2", "🇨🇳 国内云端", "DeepSeek / Qwen / 豆包 / GLM / Kimi；速度快、便宜、合规"),
        (
            "3",
            "🌐 海外云端",
            f"Claude / GPT-4o / Gemini；最强能力{'（网络可达 ✓）' if can_reach_global else '（[red]网络不可达 ✗，可能要梯子[/]）'}",
        ),
        ("4", "🔧 自定义 endpoint", "vLLM / OpenRouter / 内网模型；手填 base_url"),
        ("q", "退出", ""),
    ]

    table = Table(show_header=False, show_lines=False, box=None, padding=(0, 1))
    table.add_column(width=4)
    table.add_column(width=22)
    table.add_column()
    for k, name, desc in options:
        table.add_row(f"[bold]{k}[/]", name, desc)
    console.print(table)

    pick = Prompt.ask(
        "\n选哪一类？",
        choices=["1", "2", "3", "4", "q"],
        default="1" if not can_reach_global else "2",
    )

    if pick == "q":
        raise typer.Exit(0)
    if pick == "1":
        _flow_local(switch_app)
        return
    if pick == "2":
        _flow_cloud(CN_MODELS, switch_app, region_label="🇨🇳 国内云端")
        return
    if pick == "3":
        if not can_reach_global:
            console.print(
                "[yellow]⚠ 检测不到海外网络。如果继续，调用时会因连不上而失败。[/]"
            )
            if not typer.confirm("仍然继续？", default=False):
                raise typer.Exit(0)
        _flow_cloud(GLOBAL_MODELS, switch_app, region_label="🌐 海外云端")
        return
    if pick == "4":
        _flow_custom(switch_app)
        return
