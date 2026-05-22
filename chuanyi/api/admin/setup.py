"""Setup Wizard 后端 API（B.1）。

4 个端点支持 Console 的可视化向导：

- GET  /admin/setup/catalog          模型目录（本地/国内/海外/自定义）
- GET  /admin/setup/probe            硬件 + 网络 + Ollama + 已有 API Key 探测
- POST /admin/setup/test-connection  连接测试（不写 DB，临时调一次）
- POST /admin/setup/apply            写 .env + 写 DB + 切换 app + reload registry
"""

from __future__ import annotations

import asyncio
import os
import re
from pathlib import Path
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from chuanyi.observability import get_logger
from chuanyi.storage.db import get_session
from chuanyi.storage.models import App, Model

router = APIRouter(prefix="/setup")
logger = get_logger(__name__)


# ============================================================================
# /admin/setup/catalog —— 全部模型目录
# ============================================================================


class ModelCatalogEntry(BaseModel):
    name: str
    """逻辑名（写入 DB models.name）。"""
    provider: str
    model_id: str
    base_url: str = ""
    api_key_env: str = ""

    description: str = ""
    cost_hint: str = ""
    """月成本预估（人话）。"""

    region: Literal["cn", "global", "local"] = "cn"

    register_url: str = ""
    """注册 / 拿 key 的链接。"""

    # 仅本地模型
    is_local: bool = False
    size_gb: float = 0.0
    min_ram_gb: int = 0
    chinese: int = 0
    tool_calls: bool = True


class CategoryEntry(BaseModel):
    id: str
    label: str
    icon: str
    description: str
    models: list[ModelCatalogEntry]


@router.get("/catalog", response_model=dict[str, list[CategoryEntry]])
async def get_catalog() -> dict[str, list[CategoryEntry]]:
    """返回所有可选模型，按 4 大类分组。"""
    from cli.commands.install_local import LOCAL_MODELS
    from cli.commands.setup_model import CN_MODELS, GLOBAL_MODELS

    local_entries = [
        ModelCatalogEntry(
            name=f"local-{m.tag.replace(':', '-').replace('/', '-')}",
            provider="openai_compat",
            model_id=m.tag,
            base_url="http://localhost:11434/v1",
            api_key_env="",
            description=m.description,
            cost_hint="本地运行，¥0",
            region="local",
            register_url="https://ollama.com/library",
            is_local=True,
            size_gb=m.size_gb,
            min_ram_gb=m.min_ram_gb,
            chinese=m.chinese,
            tool_calls=m.tool_calls,
        )
        for m in LOCAL_MODELS
    ]

    # v0.4.4：合并本机实际 pull 但不在推荐列表的 Ollama tag。
    # 之前的设计 bug —— 用户 pull 了 qwen2.5:7b 但 catalog 里没有，导致向导里看不到。
    # 现在：扫 /api/tags，把额外的 tag 也加进 local 类目，标记 description="本机已下载"。
    try:
        from chuanyi.recommendations.detector import _probe_ollama

        probe = await _probe_ollama(timeout=2.0)
        installed_tags: list[str] = list(probe.get("models") or [])
        known_tags = {m.tag for m in LOCAL_MODELS}
        for tag in installed_tags:
            if tag in known_tags:
                continue
            local_entries.append(
                ModelCatalogEntry(
                    name=f"local-{tag.replace(':', '-').replace('/', '-')}",
                    provider="openai_compat",
                    model_id=tag,
                    base_url="http://localhost:11434/v1",
                    api_key_env="",
                    description=f"本机已下载（非推荐表内）：{tag}",
                    cost_hint="本地运行，¥0",
                    region="local",
                    register_url="https://ollama.com/library",
                    is_local=True,
                    size_gb=0.0,  # 未知，不显示
                    min_ram_gb=0,
                    chinese=0,
                    tool_calls=True,  # 默认乐观；用户测试时知道
                )
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("catalog_probe_ollama_failed", error=str(exc))

    cn_entries = [
        ModelCatalogEntry(
            name=cm.name,
            provider=cm.provider,
            model_id=cm.model_id,
            base_url=cm.base_url,
            api_key_env=cm.api_key_env,
            description=cm.description,
            cost_hint=cm.cost_hint,
            region="cn",
            register_url=cm.register_url,
        )
        for cm in CN_MODELS
    ]

    global_entries = [
        ModelCatalogEntry(
            name=cm.name,
            provider=cm.provider,
            model_id=cm.model_id,
            base_url=cm.base_url,
            api_key_env=cm.api_key_env,
            description=cm.description,
            cost_hint=cm.cost_hint,
            region="global",
            register_url=cm.register_url,
        )
        for cm in GLOBAL_MODELS
    ]

    return {
        "categories": [
            CategoryEntry(
                id="local",
                label="本地（Ollama）",
                icon="🏠",
                description="免费、隐私好；速度看机器；适合开发 / POC",
                models=local_entries,
            ),
            CategoryEntry(
                id="cn_cloud",
                label="国内云端",
                icon="🇨🇳",
                description="速度快、便宜、合规；DeepSeek / Qwen / 豆包 / GLM / Kimi",
                models=cn_entries,
            ),
            CategoryEntry(
                id="global_cloud",
                label="海外云端",
                icon="🌐",
                description="最强能力；Claude / GPT-4o / Gemini；要可访问海外网络",
                models=global_entries,
            ),
            CategoryEntry(
                id="custom",
                label="自定义 endpoint",
                icon="🔧",
                description="vLLM / OpenRouter / 内网部署；手填 base_url + model_id",
                models=[],
            ),
        ]
    }


# ============================================================================
# /admin/setup/probe —— 探测当前环境
# ============================================================================


class ProbeResponse(BaseModel):
    os: str
    arch: str
    is_apple_silicon: bool
    ram_gb: int
    vram_gb: int
    gpu_kind: str
    has_ollama: bool
    ollama_models: list[str]
    can_reach_cn: bool
    can_reach_global: bool
    configured_api_keys: list[str]
    """已经在 os.environ 里有值的 key 名列表。"""

    current_app_model: str | None = None
    """demo-app 当前用的模型名。"""


@router.get("/probe", response_model=ProbeResponse)
async def probe(session: AsyncSession = Depends(get_session)) -> ProbeResponse:  # noqa: B008
    from chuanyi.recommendations.detector import detect

    hw = await detect()

    # 已配置的 API Key
    candidate_envs = [
        "OPENAI_API_KEY",
        "ANTHROPIC_API_KEY",
        "GOOGLE_API_KEY",
        "GEMINI_API_KEY",
        "DEEPSEEK_API_KEY",
        "DASHSCOPE_API_KEY",
        "ARK_API_KEY",
        "ZHIPUAI_API_KEY",
        "MOONSHOT_API_KEY",
    ]
    configured = [k for k in candidate_envs if os.environ.get(k)]

    # demo-app 当前模型
    cur_app = (
        await session.execute(select(App).where(App.name == "demo-app"))
    ).scalar_one_or_none()
    current_model = cur_app.model_name if cur_app else None

    return ProbeResponse(
        os=hw.os_name,
        arch=hw.cpu_arch,
        is_apple_silicon=hw.is_apple_silicon,
        ram_gb=hw.ram_gb,
        vram_gb=hw.vram_gb,
        gpu_kind=hw.gpu_kind,
        has_ollama=hw.has_ollama,
        ollama_models=hw.ollama_models,
        can_reach_cn=hw.can_reach_cn,
        can_reach_global=hw.can_reach_global,
        configured_api_keys=configured,
        current_app_model=current_model,
    )


# ============================================================================
# /admin/setup/test-connection —— 不写 DB，调一次试试
# ============================================================================


class TestConnectionRequest(BaseModel):
    provider: Literal["openai", "openai_compat", "anthropic", "gemini"]
    model_id: str
    base_url: str = ""
    api_key: str = ""
    """临时凭据，不入库。"""

    timeout_seconds: int = Field(default=180, ge=2, le=300)
    """本地模型 cold start + CPU 推理可能很慢，给宽裕些。"""


class TestConnectionResponse(BaseModel):
    ok: bool
    duration_ms: int = 0
    sample_reply: str = ""
    error_code: str = ""
    error_message: str = ""


@router.post("/test-connection", response_model=TestConnectionResponse)
async def test_connection(
    req: TestConnectionRequest,
) -> TestConnectionResponse:
    """临时建一个 adapter 直接调一次"你好"，确认配置可用。"""
    return await _run_test_connection(
        provider=req.provider,
        model_id=req.model_id,
        base_url=req.base_url,
        api_key=req.api_key,
        timeout_seconds=req.timeout_seconds,
    )


async def _run_test_connection(
    *,
    provider: str,
    model_id: str,
    base_url: str = "",
    api_key: str = "",
    timeout_seconds: int = 60,
) -> TestConnectionResponse:
    """连接测试核心逻辑（被 setup.test-connection 和 models.test 共用）。"""
    import time

    started = time.perf_counter()

    # 临时塞个伪 request 复用 _build_temp_adapter
    fake = TestConnectionRequest(
        provider=provider,  # type: ignore[arg-type]
        model_id=model_id,
        base_url=base_url,
        api_key=api_key,
        timeout_seconds=timeout_seconds,
    )

    try:
        adapter = _build_temp_adapter(fake)
    except Exception as exc:  # noqa: BLE001
        return TestConnectionResponse(
            ok=False,
            error_code="adapter_init_failed",
            error_message=str(exc)[:500],
        )

    try:
        sample_text_chunks: list[str] = []
        stream_iter = await adapter.chat_completion(
            model_id=model_id,
            messages=[
                {"role": "user", "content": "回复一个字：好"},
            ],
            tools=None,
            temperature=0.1,
            max_tokens=8,
            stream=True,
            timeout_seconds=timeout_seconds,
        )
        async for chunk in stream_iter:
            if chunk.delta_text:
                sample_text_chunks.append(chunk.delta_text)
            if chunk.finish_reason:
                break
            if len("".join(sample_text_chunks)) > 200:
                break

        sample = "".join(sample_text_chunks).strip() or "(无文本输出)"
        return TestConnectionResponse(
            ok=True,
            duration_ms=int((time.perf_counter() - started) * 1000),
            sample_reply=sample[:200],
        )
    except Exception as exc:  # noqa: BLE001
        return TestConnectionResponse(
            ok=False,
            duration_ms=int((time.perf_counter() - started) * 1000),
            error_code=type(exc).__name__,
            error_message=str(exc)[:500],
        )
    finally:
        try:
            await adapter.close()
        except Exception:  # noqa: BLE001
            pass


def _build_temp_adapter(req: TestConnectionRequest):
    """按 provider 临时构造 adapter（绕过 LLMGateway，不入注册表）。"""
    if req.provider in ("openai", "openai_compat"):
        from chuanyi.llm.adapters.openai_compat import OpenAICompatAdapter

        return OpenAICompatAdapter(
            base_url=req.base_url or "https://api.openai.com/v1",
            api_key=req.api_key or None,
        )
    if req.provider == "anthropic":
        from chuanyi.llm.adapters.anthropic import AnthropicAdapter

        return AnthropicAdapter(
            base_url=req.base_url or None,
            api_key=req.api_key or None,
        )
    if req.provider == "gemini":
        from chuanyi.llm.adapters.gemini import GeminiAdapter

        return GeminiAdapter(api_key=req.api_key or None)
    raise ValueError(f"未知 provider：{req.provider}")


# ============================================================================
# /admin/setup/apply —— 写 .env + 写 DB + 切 app + reload
# ============================================================================


class ApplyRequest(BaseModel):
    model_name: str = Field(min_length=1)
    provider: str
    model_id: str
    base_url: str = ""
    api_key_env: str = ""
    api_key_value: str = ""
    """如有，写入 .env 并设到当前进程。"""
    description: str = ""
    capabilities: dict[str, Any] = Field(default_factory=dict)

    switch_app: str = "demo-app"
    """空字符串 = 不切。"""


class ApplyResponse(BaseModel):
    ok: bool = True
    written_env: bool = False
    model_id_in_db: int | None = None
    switched_app: str | None = None


@router.post("/apply", response_model=ApplyResponse)
async def apply(
    req: ApplyRequest,
    session: AsyncSession = Depends(get_session),  # noqa: B008
) -> ApplyResponse:
    written_env = False

    # 1) 写 .env（如有 key）
    if req.api_key_env and req.api_key_value:
        env_file = _find_env_file()
        _ensure_env_var(req.api_key_env, req.api_key_value, env_file=env_file)
        os.environ[req.api_key_env] = req.api_key_value
        written_env = True

    # 2) 写 DB
    existing = (
        await session.execute(select(Model).where(Model.name == req.model_name))
    ).scalar_one_or_none()

    capabilities = {
        "function_calling": True,
        "streaming": True,
        "max_context": 32768,
        **req.capabilities,
    }

    # 走到这一步说明 wizard step 4 已经测过且通过了，落状态：
    #   last_test_status = 'ok'
    #   is_active = true（首次配置默认激活，方便用户立刻在 App 里选到）
    # v0.3 多激活：不再 deactivate 其它模型；多个 active 模型可共存，App 自选
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc)

    if existing:
        existing.provider = req.provider
        existing.model_id = req.model_id
        existing.base_url = req.base_url
        existing.api_key_env = req.api_key_env or None
        existing.description = req.description or existing.description
        existing.capabilities = capabilities
        existing.is_active = True
        existing.last_tested_at = now
        existing.last_test_status = "ok"
        existing.last_test_error = None
        model_db_id = existing.id
    else:
        new = Model(
            name=req.model_name,
            provider=req.provider,
            model_id=req.model_id,
            base_url=req.base_url,
            api_key_env=req.api_key_env or None,
            temperature=0.1,
            max_tokens=4096,
            timeout_seconds=60,
            extra={},
            capabilities=capabilities,
            description=req.description,
            is_active=True,
            last_tested_at=now,
            last_test_status="ok",
            last_test_error=None,
        )
        session.add(new)
        await session.flush()
        model_db_id = new.id

    # v0.3 多激活：只切 req.switch_app 一个 App（运营要求时），不再覆盖所有
    switched: str | None = None
    if req.switch_app:
        await session.execute(
            update(App).where(App.name == req.switch_app).values(model_name=req.model_name)
        )
        switched = req.switch_app

    await session.commit()

    # 3) Reload tool registry（让本进程立即用上新 model）
    try:
        from chuanyi.llm.gateway import get_gateway
        from chuanyi.registry.tool_store import get_registry

        # 重新注册到 gateway
        gateway = get_gateway()
        if req.model_name in gateway.list_models():
            gateway.unregister(req.model_name)
        # gateway.register 期望 ORM Model；从 DB 重读
        new_model = (
            await session.execute(select(Model).where(Model.name == req.model_name))
        ).scalar_one()
        gateway.register(new_model)

        # registry 也 reload 一下（虽然 model 不影响 tools）
        await get_registry().reload(session)
    except Exception:  # noqa: BLE001
        logger.exception("reload_after_apply_failed")

    return ApplyResponse(
        ok=True,
        written_env=written_env,
        model_id_in_db=model_db_id,
        switched_app=switched,
    )


# ============================================================================
# .env 辅助
# ============================================================================


def _find_env_file() -> Path:
    here = Path.cwd().resolve()
    for parent in [here, *list(here.parents)[:5]]:
        if (parent / "pyproject.toml").exists():
            return parent / ".env"
    return here / ".env"


def _ensure_env_var(key: str, value: str, *, env_file: Path) -> None:
    if not env_file.exists():
        env_file.write_text(f"{key}={value}\n", encoding="utf-8")
        return
    text = env_file.read_text(encoding="utf-8")
    pattern = re.compile(rf"^{re.escape(key)}=.*$", re.MULTILINE)
    if pattern.search(text):
        new_text = pattern.sub(f"{key}={value}", text)
        if new_text != text:
            env_file.write_text(new_text, encoding="utf-8")
        return
    sep = "" if text.endswith("\n") else "\n"
    env_file.write_text(text + sep + f"{key}={value}\n", encoding="utf-8")
