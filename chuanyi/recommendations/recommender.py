"""推荐引擎：硬件 + 网络 → 评分排序 → Top N。

评分维度（每场景计算分数，0-100）：
- 硬件契合（local 模型缺资源 → 大幅扣分）
- 网络可达（主模型 / 备用都挂 → 扣分；越多 fallback 可达分越高）
- 默认 tag 偏好（dev / prod 默认偏哪个）
- 成本（同分时便宜的优先）
"""

from __future__ import annotations

from dataclasses import dataclass

from chuanyi.recommendations.catalog import MODELS, SCENARIOS, Model, Scenario
from chuanyi.recommendations.detector import HardwareInfo


# 月对话量假设：100 次/天 × 30 天 × 4K tokens/次 = 12M tokens/月
# input/output 估按 3:1 比例
_MONTHLY_TOKENS = 12_000_000
_INPUT_RATIO = 0.75
_OUTPUT_RATIO = 0.25


@dataclass
class Recommendation:
    """单个推荐结果。"""

    rank: int
    scenario: Scenario
    score: float
    monthly_cost_cny: float
    """主模型按假设月用量的月成本（仅供排序，不当账单）。"""

    primary: Model
    fallback: list[Model]

    reasons: list[str]
    """为什么推荐 / 为什么扣分。"""

    warnings: list[str]
    """需要用户注意的（如缺 API Key、本地模型未部署等）。"""

    def primary_available(self) -> bool:
        """主模型是否真的能用（环境变量 / Ollama 都齐）。"""
        return all("[需配置]" not in w for w in self.warnings if w.startswith("primary:"))


# ============================================================================
# 主入口
# ============================================================================


def recommend(
    hw: HardwareInfo,
    *,
    top_n: int = 5,
    available_env: dict[str, str] | None = None,
) -> list[Recommendation]:
    """对所有场景打分，返回 Top N。

    Args:
        hw: 硬件 / 网络快照
        top_n: 返回前 N 个
        available_env: 已配置的环境变量字典（用于检查 API Key 是否存在）。
            未传则从 os.environ 读。
    """
    import os

    env = available_env if available_env is not None else dict(os.environ)

    scored: list[Recommendation] = []
    for scenario in SCENARIOS:
        primary = MODELS.get(scenario.primary)
        if primary is None:
            continue
        fallbacks = [MODELS[n] for n in scenario.fallback if n in MODELS]

        score, reasons, warnings = _score(scenario, primary, fallbacks, hw, env)
        monthly_cost = _estimate_monthly_cost(primary)

        scored.append(
            Recommendation(
                rank=0,
                scenario=scenario,
                score=score,
                monthly_cost_cny=monthly_cost,
                primary=primary,
                fallback=fallbacks,
                reasons=reasons,
                warnings=warnings,
            )
        )

    # 排序：score 降序；成本升序作 tiebreaker
    scored.sort(key=lambda r: (-r.score, r.monthly_cost_cny))
    for i, r in enumerate(scored[:top_n], start=1):
        r.rank = i
    return scored[:top_n]


# ============================================================================
# 评分
# ============================================================================


def _score(
    scenario: Scenario,
    primary: Model,
    fallbacks: list[Model],
    hw: HardwareInfo,
    env: dict[str, str],
) -> tuple[float, list[str], list[str]]:
    score = 50.0
    reasons: list[str] = []
    warnings: list[str] = []

    # 1) 主模型硬件契合
    p_score, p_msgs, p_warns = _model_fit(primary, hw, env, role="primary")
    score += p_score
    reasons.extend(p_msgs)
    warnings.extend(p_warns)

    # 2) fallback 链覆盖度（越多可用越稳）
    fb_available = 0
    for fb in fallbacks:
        s, _, w = _model_fit(fb, hw, env, role="fallback")
        if s >= 0:
            fb_available += 1
        warnings.extend(w)
    if fallbacks:
        score += min(fb_available, 3) * 5  # 最多 +15
        reasons.append(f"备用链：{fb_available}/{len(fallbacks)} 可用")

    # 3) 成本偏好（极便宜场景额外加分）
    monthly = _estimate_monthly_cost(primary)
    if "cheap" in scenario.tags and monthly < 50:
        score += 10
        reasons.append(f"成本极低（约 ¥{monthly:.0f}/月）")
    elif monthly == 0:
        reasons.append("本地模型 → 边际成本 0")

    # 4) tag 偏好
    if scenario.requires_local_runner:
        # 主模型是本地的，但本机没有 Ollama / vLLM → 大扣分
        if not _local_runner_ready(primary, hw):
            score -= 25
            warnings.append(
                f"primary: 需要本地推理服务（{primary.base_url}）"
                f"，但当前未检测到。请先 `ollama pull {primary.model_id}` 或部署 vLLM。"
            )

    # 5) 海外场景 + 不可达
    if "global" in scenario.tags and not hw.can_reach_global:
        score -= 20
        warnings.append("当前网络无法访问海外 endpoint（OpenAI / Anthropic / Google）")

    # 6) 国产合规场景 + 不可达
    if "cn-compliance" in scenario.tags and not hw.can_reach_cn:
        score -= 10
        warnings.append("当前网络无法访问国内云端 API")

    # 限幅
    score = max(0.0, min(100.0, score))
    return score, reasons, warnings


def _model_fit(
    model: Model,
    hw: HardwareInfo,
    env: dict[str, str],
    *,
    role: str = "primary",
) -> tuple[float, list[str], list[str]]:
    """单个模型对硬件 / 网络 / 凭据的契合度。"""
    msgs: list[str] = []
    warns: list[str] = []
    score = 0.0

    if model.is_local:
        # 本地模型：检查内存 / 显存
        if model.min_vram_gb > 0:
            if hw.vram_gb >= model.min_vram_gb:
                score += 15
                msgs.append(f"显存 {hw.vram_gb}GB ≥ 需求 {model.min_vram_gb}GB")
            else:
                score -= 20
                warns.append(
                    f"{role}: {model.name} 需要 ≥ {model.min_vram_gb}GB 显存，"
                    f"当前 {hw.vram_gb}GB"
                )
        elif model.min_ram_gb > 0:
            if hw.ram_gb >= model.min_ram_gb:
                score += 10
                msgs.append(f"内存 {hw.ram_gb}GB ≥ 需求 {model.min_ram_gb}GB")
            else:
                score -= 15
                warns.append(
                    f"{role}: {model.name} 建议内存 ≥ {model.min_ram_gb}GB，"
                    f"当前 {hw.ram_gb}GB"
                )
        # 本地推理需要 Ollama / vLLM 服务
        if model.base_url and "11434" in model.base_url:
            if hw.has_ollama:
                short_id = model.model_id.split(":")[0]
                pulled = any(short_id in m for m in hw.ollama_models)
                if pulled:
                    score += 10
                    msgs.append(f"Ollama 已拉模型 {model.model_id}")
                else:
                    warns.append(
                        f"{role}: Ollama 在跑但未拉模型，"
                        f"需 `ollama pull {model.model_id}`"
                    )
            else:
                warns.append(
                    f"{role}: Ollama 未运行（http://localhost:11434）。"
                    f"安装：https://ollama.com/download"
                )
    else:
        # 云端模型：检查 API Key + 网络
        if model.api_key_env:
            if env.get(model.api_key_env):
                score += 10
                msgs.append(f"{model.api_key_env} 已配置")
            else:
                score -= 5
                warns.append(
                    f"{role}: 需配置环境变量 {model.api_key_env}（{model.name}）"
                )

        # 海外 vs 国内
        is_global = model.region == "global"
        if is_global and not hw.can_reach_global:
            score -= 15
            warns.append(f"{role}: {model.name} 在海外，当前网络不可达")
        if not is_global and not hw.can_reach_cn:
            score -= 5

    return score, msgs, warns


def _local_runner_ready(model: Model, hw: HardwareInfo) -> bool:
    if not model.is_local:
        return True
    if model.base_url and "11434" in model.base_url:
        return hw.has_ollama
    # vLLM / TGI 我们没法标准探测，留警告即可
    return True


def _estimate_monthly_cost(model: Model) -> float:
    """按 _MONTHLY_TOKENS / 输入输出比例估算月成本（CNY）。"""
    if model.is_local:
        return 0.0
    input_tokens = _MONTHLY_TOKENS * _INPUT_RATIO
    output_tokens = _MONTHLY_TOKENS * _OUTPUT_RATIO
    return (
        (input_tokens / 1_000_000) * model.input_price_cny
        + (output_tokens / 1_000_000) * model.output_price_cny
    )


__all__ = ["Recommendation", "recommend"]
