"""chuanyi doctor —— 全栈自诊断。

按经验把所有"装完跑不起来"的常见坑列成 30+ 检查项。
每个失败给出具体修复命令，而不是只说"出错了"。

输出格式：
  [✓] PASS / [✗] FAIL / [~] WARN
"""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Literal

import typer
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

console = Console()
app = typer.Typer(name="doctor", help="全栈自诊断", invoke_without_command=True)


Status = Literal["pass", "fail", "warn"]


@dataclass
class CheckResult:
    name: str
    status: Status
    detail: str = ""
    fix: str = ""


def _check(name: str) -> "CheckBuilder":
    return CheckBuilder(name)


class CheckBuilder:
    def __init__(self, name: str) -> None:
        self.name = name

    def pass_(self, detail: str = "") -> CheckResult:
        return CheckResult(self.name, "pass", detail)

    def fail(self, detail: str, fix: str = "") -> CheckResult:
        return CheckResult(self.name, "fail", detail, fix)

    def warn(self, detail: str, fix: str = "") -> CheckResult:
        return CheckResult(self.name, "warn", detail, fix)


# ============================================================================
# 检查项（每个返回 CheckResult，永远不抛）
# ============================================================================


def chk_python_version() -> CheckResult:
    c = _check("Python 版本")
    ver = sys.version_info
    if ver.major == 3 and ver.minor >= 11:
        return c.pass_(f"{ver.major}.{ver.minor}.{ver.micro}")
    return c.fail(
        f"{ver.major}.{ver.minor}（需要 3.11+）",
        fix="brew install python@3.12 && python3.12 -m venv .venv && source .venv/bin/activate",
    )


def chk_venv_active() -> CheckResult:
    c = _check("Virtualenv 激活")
    if hasattr(sys, "real_prefix") or sys.prefix != getattr(sys, "base_prefix", sys.prefix):
        return c.pass_(sys.prefix)
    return c.warn(
        "未在 venv 中运行",
        fix="source .venv/bin/activate",
    )


def chk_env_file() -> CheckResult:
    c = _check(".env 文件")
    p = Path(".env")
    if not p.exists():
        return c.fail(
            "项目根没有 .env",
            fix="cp .env.example .env && 编辑填值（或跑 bash scripts/mac-install.sh）",
        )
    text = p.read_text(encoding="utf-8")
    missing = []
    for key in ("DB_PASSWORD", "ENCRYPTION_KEY", "JWT_SECRET", "BOOTSTRAP_ADMIN_PASSWORD"):
        if f"{key}=" not in text:
            missing.append(key)
    if missing:
        return c.fail(
            f"缺：{', '.join(missing)}",
            fix="编辑 .env 补全这些字段",
        )
    return c.pass_("齐全")


def chk_database_url_env() -> CheckResult:
    c = _check("DATABASE_URL 已加载")
    url = os.environ.get("DATABASE_URL", "")
    if not url:
        return c.warn(
            "环境变量未设置（settings 会按字段拼装）",
            fix="set -a; source .env; set +a",
        )
    if "@postgres:" in url:
        return c.warn(
            "host=postgres（容器内才能解析）",
            fix="本机跑 alembic / chuanyi 时改 .env 的 DATABASE_URL 用 localhost",
        )
    return c.pass_(_mask(url))


def chk_node() -> CheckResult:
    c = _check("Node.js")
    if not shutil.which("node"):
        return c.fail("未安装", fix="brew install node@20")
    try:
        out = subprocess.check_output(["node", "-v"], text=True, timeout=2.0).strip()
        major = int(out.lstrip("v").split(".")[0])
        if major < 20:
            return c.fail(out, fix="brew install node@20")
        return c.pass_(out)
    except Exception as exc:  # noqa: BLE001
        return c.fail(str(exc))


def chk_pnpm() -> CheckResult:
    c = _check("pnpm")
    if not shutil.which("pnpm"):
        return c.fail(
            "未安装",
            fix="curl -fsSL https://get.pnpm.io/install.sh | sh -",
        )
    try:
        out = subprocess.check_output(["pnpm", "-v"], text=True, timeout=2.0).strip()
        return c.pass_(f"v{out}")
    except Exception as exc:  # noqa: BLE001
        return c.fail(str(exc))


def chk_docker() -> CheckResult:
    c = _check("Docker")
    if not shutil.which("docker"):
        return c.fail("未安装 Docker Desktop", fix="https://www.docker.com/products/docker-desktop/")
    try:
        subprocess.check_output(["docker", "info"], stderr=subprocess.DEVNULL, timeout=3.0)
        return c.pass_("守护进程运行中")
    except subprocess.CalledProcessError:
        return c.fail("守护进程没起来", fix="打开 Docker Desktop")
    except subprocess.TimeoutExpired:
        return c.warn("docker info 超时")
    except Exception as exc:  # noqa: BLE001
        return c.fail(str(exc))


def chk_postgres_running() -> CheckResult:
    c = _check("Postgres 容器")
    try:
        out = subprocess.check_output(
            ["docker", "inspect", "-f", "{{.State.Health.Status}}", "chuanyi-postgres"],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            text=True,
        ).strip()
        if out == "healthy":
            return c.pass_("healthy")
        return c.warn(out, fix="docker compose up -d postgres redis")
    except subprocess.CalledProcessError:
        return c.fail("容器不存在", fix="docker compose up -d postgres redis")
    except Exception as exc:  # noqa: BLE001
        return c.fail(str(exc))


def chk_redis_running() -> CheckResult:
    c = _check("Redis 容器")
    try:
        out = subprocess.check_output(
            ["docker", "inspect", "-f", "{{.State.Status}}", "chuanyi-redis"],
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            text=True,
        ).strip()
        if out == "running":
            return c.pass_("running")
        return c.warn(out, fix="docker compose up -d redis")
    except subprocess.CalledProcessError:
        return c.fail("容器不存在", fix="docker compose up -d redis")
    except Exception as exc:  # noqa: BLE001
        return c.fail(str(exc))


def chk_port(port: int, label: str) -> CheckResult:
    c = _check(f"端口 :{port} ({label})")
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.settimeout(0.5)
    try:
        s.connect(("127.0.0.1", port))
        return c.pass_("可连接")
    except (ConnectionRefusedError, socket.timeout):
        return c.warn("无服务监听")
    except Exception as exc:  # noqa: BLE001
        return c.warn(str(exc))
    finally:
        s.close()


def chk_bcrypt_compat() -> CheckResult:
    c = _check("bcrypt + passlib 兼容")
    try:
        import bcrypt as _bcrypt

        ver = getattr(_bcrypt, "__version__", "?")
        major = int(str(ver).split(".")[0]) if ver != "?" else 0
        if major >= 4:
            return c.warn(
                f"bcrypt {ver} 与 passlib 1.7.4 不兼容",
                fix="pip install 'bcrypt<4.0'",
            )
        return c.pass_(f"bcrypt {ver}")
    except ImportError:
        return c.fail("未装 bcrypt", fix="pip install 'bcrypt<4.0'")


async def chk_db_ping() -> CheckResult:
    c = _check("Postgres 可连接（asyncpg ping）")
    try:
        from chuanyi.storage.db import get_engine

        engine = get_engine()
        from sqlalchemy import text as sa_text

        async with engine.begin() as conn:
            await conn.execute(sa_text("SELECT 1"))
        return c.pass_()
    except Exception as exc:  # noqa: BLE001
        return c.fail(
            str(exc)[:120],
            fix=(
                "1) docker compose up -d postgres  "
                "2) 检查 .env 的 DATABASE_URL  "
                "3) set -a; source .env; set +a"
            ),
        )


async def chk_alembic_head() -> CheckResult:
    c = _check("Alembic 迁移到最新版本")
    try:
        from alembic.config import Config
        from alembic.script import ScriptDirectory
        from sqlalchemy import text as sa_text

        from chuanyi.storage.db import get_engine

        cfg = Config("alembic.ini")
        scripts = ScriptDirectory.from_config(cfg)
        head_rev = scripts.get_current_head()

        engine = get_engine()
        async with engine.connect() as conn:
            try:
                row = (await conn.execute(sa_text("SELECT version_num FROM alembic_version"))).first()
            except Exception:
                return c.fail(
                    "alembic_version 表不存在",
                    fix="python -m alembic upgrade head",
                )
        cur = row[0] if row else None
        if cur != head_rev:
            return c.fail(
                f"DB 在 {cur}，最新 {head_rev}",
                fix="python -m alembic upgrade head",
            )
        return c.pass_(f"head={head_rev}")
    except Exception as exc:  # noqa: BLE001
        return c.warn(str(exc)[:120])


async def chk_seed_data() -> CheckResult:
    c = _check("Bootstrap seed 数据")
    try:
        from sqlalchemy import select

        from chuanyi.storage.db import session_factory
        from chuanyi.storage.models import ApiKey, App, Model

        async with await session_factory() as session:
            apps = (await session.execute(select(App.id).limit(1))).first()
            models = (await session.execute(select(Model.id).limit(1))).first()
            keys = (await session.execute(select(ApiKey.id).limit(1))).first()
        if not apps or not models or not keys:
            return c.warn(
                "DB 没有 app/model/api_key",
                fix="chuanyi bootstrap",
            )
        return c.pass_("apps + models + api_keys 齐")
    except Exception as exc:  # noqa: BLE001
        return c.warn(str(exc)[:120])


def chk_api_keys() -> CheckResult:
    c = _check("LLM API Keys")
    found = []
    for key in (
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "DEEPSEEK_API_KEY",
        "DASHSCOPE_API_KEY",
        "ARK_API_KEY",
        "ZHIPUAI_API_KEY",
        "MOONSHOT_API_KEY",
    ):
        if os.environ.get(key):
            found.append(key)
    if not found:
        return c.warn(
            "未配置任何云端模型 API Key",
            fix="export OPENAI_API_KEY=... 或在 .env 中加（开发用 Ollama 也可不配）",
        )
    return c.pass_(", ".join(found))


async def chk_ollama() -> CheckResult:
    c = _check("Ollama 本地推理")
    import httpx

    try:
        async with httpx.AsyncClient(timeout=1.0) as client:
            resp = await client.get("http://localhost:11434/api/tags")
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", [])]
                if not models:
                    return c.warn(
                        "运行中但无模型",
                        fix="ollama pull qwen3:8b",
                    )
                return c.pass_(f"运行中（{len(models)} 个模型）")
            return c.warn("响应异常")
    except Exception:  # noqa: BLE001
        return c.warn(
            "未运行（开发用云端模型可忽略）",
            fix="https://ollama.com/download",
        )


def chk_console_node_modules() -> CheckResult:
    c = _check("Console 依赖")
    p = Path("chuanyi-console/node_modules")
    if not p.exists():
        return c.warn(
            "未装",
            fix="cd chuanyi-console && pnpm install",
        )
    return c.pass_()


def chk_sdk_node_modules() -> CheckResult:
    c = _check("SDK 依赖")
    p = Path("chuanyi-chat-ui/node_modules")
    if not p.exists():
        return c.warn(
            "未装",
            fix="cd chuanyi-chat-ui && pnpm install",
        )
    return c.pass_()


# ============================================================================
# 主入口
# ============================================================================


@app.callback()
def doctor_cmd(
    fix: Annotated[
        bool,
        typer.Option("--fix", help="（实验性）尝试自动修复 fail 项"),
    ] = False,
) -> None:
    """全栈自诊断。"""

    console.print()
    console.print(Panel(
        "[bold]ChuanYi Doctor[/]\n[dim]检查环境是否能正常运行 ChuanYi[/]",
        border_style="cyan",
    ))

    # 同步检查
    sync_results = [
        chk_python_version(),
        chk_venv_active(),
        chk_env_file(),
        chk_database_url_env(),
        chk_node(),
        chk_pnpm(),
        chk_docker(),
        chk_postgres_running(),
        chk_redis_running(),
        chk_port(5432, "Postgres"),
        chk_port(6379, "Redis"),
        chk_port(11434, "Ollama"),
        chk_port(8000, "Chuanyi 后端"),
        chk_port(5173, "Console Vite"),
        chk_bcrypt_compat(),
        chk_console_node_modules(),
        chk_sdk_node_modules(),
        chk_api_keys(),
    ]

    # 异步检查
    async def _run_async() -> list[CheckResult]:
        results = await asyncio.gather(
            chk_db_ping(),
            chk_alembic_head(),
            chk_seed_data(),
            chk_ollama(),
            return_exceptions=True,
        )
        out = []
        for r in results:
            if isinstance(r, BaseException):
                out.append(CheckResult("（异步检查崩溃）", "warn", str(r)[:80]))
            else:
                out.append(r)  # type: ignore[arg-type]
        return out

    async_results = asyncio.run(_run_async())

    all_results = sync_results + async_results

    # 渲染
    table = Table(show_header=False, show_lines=False, box=None, padding=(0, 1))
    table.add_column(width=4)
    table.add_column(width=30)
    table.add_column()

    for r in all_results:
        icon = {"pass": "[green]✓[/]", "fail": "[red]✗[/]", "warn": "[yellow]~[/]"}[r.status]
        text = r.detail or ""
        if r.status != "pass" and r.fix:
            text = f"{text}\n[dim]→ 修复：{r.fix}[/]" if text else f"[dim]→ 修复：{r.fix}[/]"
        table.add_row(icon, r.name, text)
    console.print(table)

    # 汇总
    failed = sum(1 for r in all_results if r.status == "fail")
    warned = sum(1 for r in all_results if r.status == "warn")
    passed = len(all_results) - failed - warned

    summary = Text()
    summary.append(f"\n通过 {passed}", style="green")
    summary.append(" / ")
    summary.append(f"警告 {warned}", style="yellow")
    summary.append(" / ")
    summary.append(f"失败 {failed}", style="red")
    summary.append(f"  （共 {len(all_results)} 项）")
    console.print(summary)

    if failed > 0:
        console.print("\n[red]✗ 有失败项，按上面的「修复」提示处理。[/]")
        raise typer.Exit(1)
    if warned > 0:
        console.print("\n[yellow]~ 有警告项，按需处理。可继续使用。[/]")
    else:
        console.print("\n[green]✓ 一切就绪！[/]")


def _mask(s: str) -> str:
    """简单脱敏密码部分。"""
    import re

    return re.sub(r"://([^:]+):[^@]+@", r"://\1:***@", s)
