"""Bootstrap seed —— 首次启动时把 chuanyi.yaml 的 seed 段写入 DB。

按 docs/v4/11-基础设施与部署.md §2.1 实现。

仅在 DB 为空（没有 apps 且没有 models）时执行 seed。
后续启动时 seed 段被忽略。
"""

from __future__ import annotations

import hashlib
import os
import secrets
from typing import Any

from passlib.context import CryptContext
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.api.security import hash_api_key
from chuanyi.observability import get_logger
from chuanyi.storage.models import AdminUser, ApiKey, App, Model

logger = get_logger(__name__)

_pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


# ─────────────────── Dev Key 持久化 ───────────────────
# Bootstrap 生成的 dev_key 明文必须能被 admin 控制台读到，
# 否则 Playground 没法自动用，要让用户手填 = 设置/功能混合。
# 解法：写到 data/.dev_key（gitignore 防止提交）。

def _dev_key_path():
    """返回 data/.dev_key 的绝对路径。"""
    from pathlib import Path

    here = Path.cwd().resolve()
    project_root = None
    for parent in [here, *list(here.parents)[:5]]:
        if (parent / "pyproject.toml").exists():
            project_root = parent
            break
    if project_root is None:
        project_root = here
    data_dir = project_root / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    return data_dir / ".dev_key"


def read_dev_key_file() -> str | None:
    p = _dev_key_path()
    try:
        if p.exists():
            return p.read_text(encoding="utf-8").strip() or None
    except Exception:  # noqa: BLE001
        pass
    return None


def write_dev_key_file(value: str) -> None:
    p = _dev_key_path()
    try:
        p.write_text(value.strip() + "\n", encoding="utf-8")
        try:
            p.chmod(0o600)  # 仅 owner 可读
        except Exception:  # noqa: BLE001
            pass
    except Exception:  # noqa: BLE001
        logger.exception("write_dev_key_file_failed", path=str(p))


async def is_db_empty(session: AsyncSession) -> bool:
    """判断 DB 是否需要 seed（无 model 且无 app）。"""
    has_model = (await session.execute(select(Model.id).limit(1))).first()
    has_app = (await session.execute(select(App.id).limit(1))).first()
    return has_model is None and has_app is None


async def ensure_bootstrap_dev_api_key(session: AsyncSession) -> str | None:
    """无论 DB 状态如何都保证 `bootstrap-dev` 这条 API Key 存在。

    解决场景：DB partial-state（model/app 有数据但 api_keys 空），
    `is_db_empty()` 看到有数据就跳过整段 seed，导致 dev key 永远补不上。

    幂等：
        - 表里已有 bootstrap-dev → 直接返回 None（不动 DB / 不动文件）
        - 没有 → 读 env / data/.dev_key / 新生成，写回文件 + 插入 DB

    Returns:
        本次新插入的 dev key 明文（仅在新建时返回），否则 None。
    """
    existing = (
        await session.execute(select(ApiKey).where(ApiKey.name == "bootstrap-dev"))
    ).scalar_one_or_none()
    if existing is not None:
        return None  # 已存在，不动

    # 优先级：env > data/.dev_key 文件 > 新生成
    dev_key_plain = os.environ.get("BOOTSTRAP_DEV_API_KEY")
    if not dev_key_plain:
        dev_key_plain = read_dev_key_file()
    if not dev_key_plain:
        dev_key_plain = f"sk-app-dev-{secrets.token_urlsafe(24)}"
        logger.warning(
            "bootstrap_dev_api_key_generated",
            note="自动生成的开发用 key，已写入 data/.dev_key",
            key=dev_key_plain,
        )

    write_dev_key_file(dev_key_plain)

    session.add(ApiKey(
        name="bootstrap-dev",
        key_hash=hash_api_key(dev_key_plain),
        apps=["demo-app"],
        enabled=True,
    ))
    await session.commit()

    logger.info("bootstrap_dev_api_key_ensured", dev_api_key=dev_key_plain)
    return dev_key_plain


async def seed_from_config(session: AsyncSession, settings: Any) -> dict[str, Any]:
    """从 chuanyi.yaml 的 bootstrap.seed 段执行首次种子。

    幂等：DB 不空时跳过 bulk seed，但仍会确保 dev API Key 存在
        （修 partial-state bug：model/app 有数据但 api_keys 空时永远补不上）。

    Returns:
        {models, apps, admins, api_keys, dev_api_key}
    """
    counts: dict[str, Any] = {"models": 0, "apps": 0, "admins": 0, "api_keys": 0, "dev_api_key": None}

    if not await is_db_empty(session):
        logger.info("bootstrap_skipped_db_not_empty")
        # 即使 DB 已有数据，也保证 bootstrap-dev key 存在
        recovered = await ensure_bootstrap_dev_api_key(session)
        if recovered is not None:
            counts["api_keys"] = 1
            counts["dev_api_key"] = recovered
            logger.info("bootstrap_partial_state_recovered", dev_api_key=recovered)
        return counts

    # 1. Bootstrap admin（来自 console.auth.bootstrap_admin）
    admin_username = settings.console.auth.bootstrap_admin.username
    admin_pwd_env = settings.console.auth.bootstrap_admin.password_env
    admin_pwd = os.environ.get(admin_pwd_env)
    if admin_pwd:
        existing = (
            await session.execute(select(AdminUser).where(AdminUser.username == admin_username))
        ).scalar_one_or_none()
        if existing is None:
            admin = AdminUser(
                username=admin_username,
                password_hash=_pwd_context.hash(admin_pwd),
                enabled=True,
            )
            session.add(admin)
            counts["admins"] += 1
            logger.info("bootstrap_admin_created", username=admin_username)

    # 2. Seed models / apps from chuanyi.yaml bootstrap section
    # 注意：当前 settings 模型还没正式定义 bootstrap 段，所以先做兜底
    bootstrap_cfg = getattr(settings, "bootstrap", None)
    seed_data = getattr(bootstrap_cfg, "seed", None) if bootstrap_cfg else None

    # 兜底：如果没显式 seed 段，至少创建一个默认的 Ollama qwen3-8b 模型
    if seed_data is None:
        # base_url 自动选择：
        # - 后端在 docker 里跑 → 用容器名 ollama:11434
        # - 后端在 host 里跑（uvicorn --reload，本地开发常态）→ 用 localhost:11434
        # 通过环境变量 CHUANYI_RUNTIME=docker 区分；默认 host
        runtime = os.environ.get("CHUANYI_RUNTIME", "host")
        ollama_host = "ollama" if runtime == "docker" else "localhost"
        default_base_url = f"http://{ollama_host}:11434/v1"

        default_model = Model(
            name="qwen3-8b-local",
            provider="openai_compat",
            base_url=default_base_url,
            model_id="qwen3:8b",
            api_key_env=None,
            temperature=0.1,
            max_tokens=4096,
            timeout_seconds=60,
            extra={},
            capabilities={
                "function_calling": True,
                "streaming": True,
                "max_context": 32768,
            },
            description="默认本地 Ollama Qwen3-8B 模型（首次启动 seed）",
        )
        session.add(default_model)
        await session.flush()
        counts["models"] += 1

        default_app = App(
            name="demo-app",
            description="演示应用（首次启动 seed）",
            model_name="qwen3-8b-local",
            system_prompt=(
                "你是 ChuanYi 的演示助手。把用户的自然语言转成对应的工具调用。"
                "只调 tools 列表中的工具，不要编造。"
            ),
            fallback_chain=[],
            session_config={},
        )
        session.add(default_app)
        counts["apps"] += 1

    # 先 commit 一次（model/app/admin 落库），然后用 ensure 函数补 dev key
    # ensure 函数会自己再 commit 一次（包含独立的 api_key 事务）
    await session.commit()

    # 3. Bootstrap API Key —— 走统一的 ensure 路径（跟 partial-state recovery 共用一份代码）
    dev_key_plain = await ensure_bootstrap_dev_api_key(session)
    if dev_key_plain is not None:
        counts["api_keys"] = 1
        counts["dev_api_key"] = dev_key_plain

    logger.info(
        "bootstrap_seed_complete",
        models=counts["models"],
        apps=counts["apps"],
        admins=counts["admins"],
        api_keys=counts["api_keys"],
        dev_api_key=dev_key_plain,
    )
    return counts


async def sync_api_keys_from_config(session: AsyncSession, settings: Any) -> int:
    """把 chuanyi.yaml security.api_keys 中的明文 key 哈希写入 DB。

    每次启动同步一次。已存在的 key（按 name）会更新 hash 与 apps。
    """
    keys_cfg = getattr(getattr(settings, "security", None), "api_keys", None)
    if not keys_cfg:
        return 0

    synced = 0
    for entry in keys_cfg:
        name = entry.get("name")
        key_env = entry.get("key_env")
        apps = entry.get("apps", [])
        if not name or not key_env:
            continue
        plain = os.environ.get(key_env)
        if not plain:
            logger.warning("bootstrap_api_key_env_missing", name=name, env=key_env)
            continue
        key_hash = hash_api_key(plain)
        existing = (
            await session.execute(select(ApiKey).where(ApiKey.name == name))
        ).scalar_one_or_none()
        if existing:
            existing.key_hash = key_hash
            existing.apps = apps
            existing.enabled = True
        else:
            session.add(ApiKey(name=name, key_hash=key_hash, apps=apps, enabled=True))
        synced += 1

    await session.commit()
    return synced
