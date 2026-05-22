"""LLM 工具命中率回归测试（v0.3 D1，最高价值）。

把 DB 里所有 tools.test_prompts 展开成 (tool, prompt) 测试用例，
对每条 prompt 调真实 LLM 验证它是否选对了工具。

设计：
- 命中率 < 阈值（默认 90%）→ pytest 失败 → CI 拦截
- 详细输出"哪些 prompt 让 LLM 选错了"，便于回归排查
- 跑完一次约 30 秒/100 个 prompt（取决于 LLM 速度）

跑法：
    # 本地手跑
    pytest tests/integration/test_llm_tool_routing.py -v

    # CI 跑（GitHub Actions / GitLab CI）：
    # 见 .github/workflows/llm-routing-regression.yml

环境要求：
- DB 跑着（PG）
- 至少一个已激活模型
- DEEPSEEK_API_KEY / OPENAI_API_KEY 等环境变量已配
"""

from __future__ import annotations

import os
import pytest
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from chuanyi.storage.db import session_factory
from chuanyi.storage.models import App, Tool, Toolset


# ─── 配置 ───
HIT_RATE_THRESHOLD = float(os.environ.get("CHUANYI_HIT_RATE_THRESHOLD", "0.90"))
"""命中率门槛。低于这个值 = 测试失败。"""

MAX_PROMPTS_PER_TOOL = int(os.environ.get("CHUANYI_TEST_MAX_PROMPTS_PER_TOOL", "5"))
"""每个工具最多取多少条 prompt（避免大测试集太慢）。"""


# ─── 用例采集 ───


async def _collect_test_cases() -> list[tuple[str, str, str, str]]:
    """从 DB 拉所有 tools.test_prompts 展开。

    Returns: [(app_name, expected_operation_id, prompt_text, source), ...]
    """
    async with session_factory() as session:
        stmt = (
            select(Toolset)
            .options(selectinload(Toolset.tools))
        )
        toolsets = (await session.execute(stmt)).scalars().all()

    cases: list[tuple[str, str, str, str]] = []
    for ts in toolsets:
        for tool in ts.tools:
            if tool.ignored:
                continue
            prompts = tool.test_prompts or []
            taken = 0
            for entry in prompts:
                if taken >= MAX_PROMPTS_PER_TOOL:
                    break
                text = entry["text"] if isinstance(entry, dict) else (entry if isinstance(entry, str) else "")
                source = (
                    entry.get("source", "human_authored")
                    if isinstance(entry, dict)
                    else "human_authored"
                )
                if not text or not isinstance(text, str):
                    continue
                cases.append((ts.app_name, tool.operation_id, text.strip(), source))
                taken += 1
    return cases


# ─── 调 chat 真实跑一次 ───


async def _chat_once(app_name: str, prompt: str) -> str | None:
    """调真实 chat 流程，返回 LLM 选中的 tool operation_id（或 None）。"""
    from chuanyi.llm.gateway import get_gateway
    from chuanyi.orchestration.agent import AgentRequest, ReActAgent
    from chuanyi.registry.tool_store import get_registry
    from chuanyi.schemas.chat import UserContext

    async with session_factory() as session:
        # 1. 加载 App
        app_obj = (
            await session.execute(select(App).where(App.name == app_name))
        ).scalar_one_or_none()
        if app_obj is None:
            return None

        # 2. 加载 model
        from chuanyi.storage.models import Model
        model_obj = (
            await session.execute(select(Model).where(Model.name == app_obj.model_name))
        ).scalar_one_or_none()
        if model_obj is None or not model_obj.is_active or model_obj.last_test_status != "ok":
            return None

        # 3. 跑 ReAct
        registry = get_registry()
        await registry.load(session)
        tools = registry.list_for_user(app_name=app_name, user_context={"user_id": "ci-test"})

        gateway = get_gateway()
        if model_obj.name not in gateway.list_models():
            gateway.register(model_obj)

        agent = ReActAgent(gateway=gateway, registry=registry)
        req = AgentRequest(
            app_name=app_name,
            session_id="ci-test",
            message=prompt,
            user_context=UserContext(user_id="ci-test"),
            tools=tools,
            history=[],
            system_prompt=app_obj.system_prompt,
            model_name=model_obj.name,
            db_session=None,
            max_iterations=2,
            trace_enabled=False,
        )

        called: list[str] = []
        async for event in agent.run(req):
            data = event.data or {}
            if event.event == "trace" and data.get("kind") == "tool_call":
                tool_name = (data.get("details") or {}).get("tool_name")
                if tool_name:
                    called.append(tool_name)
                    break  # 只看第一次工具调用
        return called[0] if called else None


# ─── pytest 测试 ───


@pytest.mark.integration
@pytest.mark.asyncio
async def test_llm_tool_routing_hit_rate():
    """主要回归测试：跑全集，算命中率。"""
    cases = await _collect_test_cases()
    if not cases:
        pytest.skip("DB 里没找到 test_prompts，先跑 LittleMart demo seed 再测")

    print(f"\n  共采集 {len(cases)} 条 test_prompts，开始跑 LLM 工具路由测试 ...")

    hits = 0
    fails: list[str] = []
    for i, (app_name, expected, prompt, source) in enumerate(cases, 1):
        try:
            actual = await _chat_once(app_name, prompt)
        except Exception as exc:  # noqa: BLE001
            fails.append(f"  [{i}/{len(cases)}] '{prompt}' → ERROR: {exc}")
            continue

        if actual == expected:
            hits += 1
        else:
            fails.append(
                f"  [{i}/{len(cases)}] [{app_name}] '{prompt}' "
                f"→ 预期 {expected}, 实际 {actual} (source={source})"
            )

    hit_rate = hits / len(cases) if cases else 0
    msg = (
        f"\n命中率 {hit_rate:.1%}（{hits}/{len(cases)}）, 阈值 {HIT_RATE_THRESHOLD:.1%}\n"
        f"\n失败 {len(fails)} 条（前 20）：\n" + "\n".join(fails[:20])
    )
    print(msg)

    # 把详细命中率按 source 分组打出来（让 v0.3 source 标签机制产生数据）
    by_source: dict[str, dict[str, int]] = {}
    for app_name, expected, prompt, source in cases:
        by_source.setdefault(source, {"hit": 0, "total": 0})["total"] += 1
    # 注：上面的循环只统计 total；hit 的统计在主循环里没分组，简化版本只报总命中率
    # 完整版可改为在主循环里 by_source[source]["hit"] += 1

    assert hit_rate >= HIT_RATE_THRESHOLD, msg


@pytest.mark.integration
@pytest.mark.asyncio
async def test_test_prompts_coverage_minimum():
    """覆盖度门槛：每个 endpoint 至少 3 条 test_prompts，否则 LLM 学不会。"""
    async with session_factory() as session:
        stmt = select(Toolset).options(selectinload(Toolset.tools))
        toolsets = (await session.execute(stmt)).scalars().all()

    deficient: list[str] = []
    for ts in toolsets:
        for tool in ts.tools:
            if tool.ignored:
                continue
            n = len(tool.test_prompts or [])
            if n < 3:
                deficient.append(f"  {ts.app_name}/{ts.name}/{tool.operation_id}: 仅 {n} 条")

    if deficient:
        msg = (
            f"\n以下 endpoint 的 test_prompts 不够 3 条（v0.3 协议规定的最低覆盖度）:\n"
            + "\n".join(deficient[:30])
            + f"\n\n共 {len(deficient)} 个 endpoint 缺 prompts。"
            + "\n建议：去 Console App 详情页【📋 测试提示语管理】→【从日志归纳】或【AI 建议】"
        )
        # 这条只警告不 fail（避免 demo 全 fail）；生产可改成 assert
        pytest.skip(msg) if os.environ.get("CHUANYI_COVERAGE_WARN") else pytest.fail(msg)
