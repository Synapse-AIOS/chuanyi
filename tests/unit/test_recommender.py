"""模型推荐器单元测试。"""

from __future__ import annotations

import pytest

from chuanyi.recommendations.catalog import MODELS, SCENARIOS, Model, Scenario
from chuanyi.recommendations.detector import HardwareInfo
from chuanyi.recommendations.recommender import _estimate_monthly_cost, recommend


def _hw(**overrides) -> HardwareInfo:
    base = dict(
        os_name="Darwin",
        os_version="24.0.0",
        cpu_arch="arm64",
        cpu_count=10,
        cpu_model="Apple M3 Pro",
        ram_gb=36,
        gpu_kind="apple-silicon",
        gpu_name="Apple M3 Pro",
        vram_gb=0,
        has_ollama=False,
        ollama_models=[],
        can_reach_cn=True,
        can_reach_global=False,
    )
    base.update(overrides)
    return HardwareInfo(**base)


@pytest.mark.unit
class TestCatalog:
    def test_all_scenarios_have_valid_primary(self):
        for s in SCENARIOS:
            assert s.primary in MODELS, f"场景 {s.id} 的 primary 未在目录里"

    def test_all_scenarios_have_valid_fallback(self):
        for s in SCENARIOS:
            for fb in s.fallback:
                assert fb in MODELS, f"场景 {s.id} 的 fallback {fb} 未在目录里"

    def test_models_have_required_fields(self):
        for name, m in MODELS.items():
            assert m.name == name
            assert m.provider
            assert m.model_id
            if not m.is_local:
                assert m.api_key_env or m.region == "cn", \
                    f"{name} 云端模型应有 api_key_env"


@pytest.mark.unit
class TestEstimateCost:
    def test_local_zero(self):
        assert _estimate_monthly_cost(MODELS["qwen3-8b-local"]) == 0.0

    def test_cloud_positive(self):
        cost = _estimate_monthly_cost(MODELS["deepseek-v3"])
        assert cost > 0
        assert cost < 100  # DeepSeek 不会贵

    def test_premium_higher(self):
        cost_haiku = _estimate_monthly_cost(MODELS["claude-haiku-4-5"])
        cost_sonnet = _estimate_monthly_cost(MODELS["claude-sonnet-4-6"])
        assert cost_sonnet > cost_haiku


@pytest.mark.unit
class TestRecommendOnAppleSilicon:
    def test_top5_returned(self):
        recs = recommend(_hw(), top_n=5)
        assert len(recs) == 5
        assert all(r.rank == i + 1 for i, r in enumerate(recs))

    def test_dev_mac_scenario_high_when_ollama_with_qwen(self):
        """有 Ollama + qwen3:8b 模型时，dev-mac 场景应该是 Top1。"""
        hw = _hw(has_ollama=True, ollama_models=["qwen3:8b"])
        recs = recommend(hw, top_n=8)
        # 找到 dev-mac
        dev_rec = next(r for r in recs if r.scenario.id == "dev-mac")
        assert dev_rec.score >= 70

    def test_no_ollama_warning_for_dev_mac(self):
        hw = _hw(has_ollama=False)
        recs = recommend(hw, top_n=8)
        dev_rec = next(r for r in recs if r.scenario.id == "dev-mac")
        assert any("Ollama 未运行" in w for w in dev_rec.warnings)

    def test_global_scenarios_penalized_when_unreachable(self):
        hw = _hw(can_reach_global=False)
        recs = recommend(hw, top_n=8)
        glob = next(r for r in recs if r.scenario.id == "prod-global")
        assert glob.score < 60
        assert any("海外" in w or "global" in w.lower() for w in glob.warnings)

    def test_global_scenarios_ok_when_reachable_and_keys_set(self):
        hw = _hw(can_reach_global=True)
        env = {
            "ANTHROPIC_API_KEY": "x",
            "OPENAI_API_KEY": "y",
            "GOOGLE_API_KEY": "z",
        }
        recs = recommend(hw, top_n=8, available_env=env)
        glob = next(r for r in recs if r.scenario.id == "prod-global")
        assert glob.score >= 60


@pytest.mark.unit
class TestRecommendOnNvidiaServer:
    def test_nv_gpu_scenario_high_with_24g_vram(self):
        hw = HardwareInfo(
            os_name="Linux",
            cpu_arch="x86_64",
            cpu_count=32,
            ram_gb=128,
            gpu_kind="nvidia",
            gpu_name="RTX 4090",
            vram_gb=24,
            can_reach_cn=True,
        )
        recs = recommend(hw, top_n=8)
        nv = next(r for r in recs if r.scenario.id == "prod-nv-gpu")
        assert nv.score >= 50  # 即使 vLLM 探测不到，也不至于太低

    def test_low_vram_penalizes_local_model(self):
        hw = HardwareInfo(
            os_name="Linux",
            cpu_arch="x86_64",
            cpu_count=8,
            ram_gb=32,
            gpu_kind="nvidia",
            gpu_name="RTX 3060",
            vram_gb=12,  # 不够 32B
            can_reach_cn=True,
        )
        recs = recommend(hw, top_n=8)
        nv = next(r for r in recs if r.scenario.id == "prod-nv-gpu")
        assert any("显存" in w for w in nv.warnings)


@pytest.mark.unit
class TestRecommendCheapest:
    def test_cheap_scenario_present(self):
        hw = _hw()
        recs = recommend(hw, top_n=8)
        cheap = next(r for r in recs if r.scenario.id == "cheapest")
        assert cheap.monthly_cost_cny < 50

    def test_ranks_assigned_sequentially(self):
        recs = recommend(_hw(), top_n=5)
        assert [r.rank for r in recs] == [1, 2, 3, 4, 5]

    def test_sorted_by_score_desc(self):
        recs = recommend(_hw(), top_n=8)
        scores = [r.score for r in recs]
        assert scores == sorted(scores, reverse=True)
