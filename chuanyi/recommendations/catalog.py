"""模型目录 + 场景预设。

按 docs/v4/09-模型网关与多模型支持.md §2 编排。

价格估算口径（2026 Q2 公开报价，**仅供推荐引擎排序参考**，可能与实际账单有偏差）：
- 单位：CNY / 1M tokens
- 假设：input + output 比例 1:1
- 月对话量假设：100 次 / 天，每次平均 4K tokens（input 3K + output 1K）→ 12 万 tokens / 天 → 360 万 / 月

成本估算函数见 recommender.py
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

ModelTier = Literal["flagship", "mainstream", "lite", "open_local"]
Region = Literal["cn", "global"]
Provider = Literal[
    "openai", "anthropic", "gemini",
    "deepseek", "doubao", "qwen", "dashscope", "glm", "zhipu",
    "kimi", "moonshot", "wenxin", "qianfan",
    "openai_compat", "ollama", "vllm",
]


@dataclass
class Model:
    """目录中一个模型条目。"""

    name: str
    """逻辑名（写入 chuanyi.yaml 的 models[].name）。"""

    provider: Provider
    """适配器协议归属。"""

    model_id: str
    """API 实际 model 字段。"""

    base_url: str | None = None
    """endpoint，本地 Ollama / vLLM 用 host:port/v1。"""

    api_key_env: str | None = None
    """从哪个环境变量读 API Key。本地 Ollama 留空。"""

    tier: ModelTier = "mainstream"
    region: Region = "cn"
    description: str = ""

    # 能力
    function_calling: bool = True
    max_context: int = 32_768
    streaming: bool = True
    vision: bool = False

    # 价格 CNY / 1M tokens
    input_price_cny: float = 0.0
    output_price_cny: float = 0.0
    is_local: bool = False
    """本地推理（Ollama / vLLM）→ 边际成本 0。"""

    # 硬件需求（仅本地模型）
    min_vram_gb: int = 0
    min_ram_gb: int = 0


# ============================================================================
# 模型目录
# ============================================================================

MODELS: dict[str, Model] = {
    # ────────────────────────── 阿里 Qwen ──────────────────────────
    "qwen3-8b-local": Model(
        name="qwen3-8b-local",
        provider="openai_compat",
        model_id="qwen3:8b",
        base_url="http://localhost:11434/v1",
        tier="open_local",
        is_local=True,
        min_ram_gb=16,
        max_context=32_768,
        description="Qwen3-8B 本地（Ollama）。开发首选，免费、隐私好。",
    ),
    "qwen3-14b-local": Model(
        name="qwen3-14b-local",
        provider="openai_compat",
        model_id="qwen3:14b",
        base_url="http://localhost:11434/v1",
        tier="open_local",
        is_local=True,
        min_ram_gb=24,
        max_context=32_768,
        description="Qwen3-14B 本地。比 8B 强，需 24G+ 内存或 GPU。",
    ),
    "qwen3-32b-vllm": Model(
        name="qwen3-32b-vllm",
        provider="openai_compat",
        model_id="Qwen/Qwen3-32B",
        base_url="http://localhost:8000/v1",
        tier="open_local",
        is_local=True,
        min_vram_gb=24,
        min_ram_gb=64,
        max_context=32_768,
        description="Qwen3-32B vLLM 部署，生产单卡 4090/A6000+。",
    ),
    "qwen-max": Model(
        name="qwen-max",
        provider="openai_compat",
        model_id="qwen-max",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="DASHSCOPE_API_KEY",
        tier="flagship",
        max_context=32_768,
        input_price_cny=20.0,
        output_price_cny=60.0,
        description="阿里云 Qwen-Max 旗舰，国产合规首选。",
    ),
    "qwen-plus": Model(
        name="qwen-plus",
        provider="openai_compat",
        model_id="qwen-plus",
        base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
        api_key_env="DASHSCOPE_API_KEY",
        tier="mainstream",
        max_context=131_072,
        input_price_cny=4.0,
        output_price_cny=12.0,
        description="Qwen-Plus 性价比中端，128K 长上下文。",
    ),

    # ────────────────────────── DeepSeek ──────────────────────────
    "deepseek-v3": Model(
        name="deepseek-v3",
        provider="openai_compat",
        model_id="deepseek-chat",
        base_url="https://api.deepseek.com/v1",
        api_key_env="DEEPSEEK_API_KEY",
        tier="mainstream",
        max_context=65_536,
        input_price_cny=2.0,
        output_price_cny=8.0,
        description="DeepSeek-V3，价格屠夫 + 工具调用稳。开发优选。",
    ),
    "deepseek-r1": Model(
        name="deepseek-r1",
        provider="openai_compat",
        model_id="deepseek-reasoner",
        base_url="https://api.deepseek.com/v1",
        api_key_env="DEEPSEEK_API_KEY",
        tier="flagship",
        max_context=65_536,
        input_price_cny=4.0,
        output_price_cny=16.0,
        description="DeepSeek-R1 推理模型，复杂推理任务用。",
    ),

    # ────────────────────────── 字节豆包 ──────────────────────────
    "doubao-pro": Model(
        name="doubao-pro",
        provider="openai_compat",
        model_id="${DOUBAO_PRO_ENDPOINT_ID}",  # 火山引擎用 endpoint_id
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key_env="ARK_API_KEY",
        tier="flagship",
        max_context=32_768,
        input_price_cny=3.0,
        output_price_cny=10.0,
        description="豆包 1.5 Pro，火山引擎 ARK 平台。推理速度快。",
    ),
    "doubao-lite": Model(
        name="doubao-lite",
        provider="openai_compat",
        model_id="${DOUBAO_LITE_ENDPOINT_ID}",
        base_url="https://ark.cn-beijing.volces.com/api/v3",
        api_key_env="ARK_API_KEY",
        tier="lite",
        max_context=32_768,
        input_price_cny=0.3,
        output_price_cny=0.6,
        description="豆包 Lite，超便宜。简单任务足够。",
    ),

    # ────────────────────────── 智谱 GLM ──────────────────────────
    "glm-4-6": Model(
        name="glm-4-6",
        provider="openai_compat",
        model_id="glm-4-plus",
        base_url="https://open.bigmodel.cn/api/paas/v4",
        api_key_env="ZHIPUAI_API_KEY",
        tier="flagship",
        max_context=128_000,
        input_price_cny=5.0,
        output_price_cny=15.0,
        description="智谱 GLM-4.6，国产硬件适配最完善（昇腾/海光）。",
    ),

    # ────────────────────────── Moonshot Kimi ──────────────────────────
    "kimi-k2": Model(
        name="kimi-k2",
        provider="openai_compat",
        model_id="moonshot-v1-128k",
        base_url="https://api.moonshot.cn/v1",
        api_key_env="MOONSHOT_API_KEY",
        tier="flagship",
        max_context=128_000,
        input_price_cny=12.0,
        output_price_cny=12.0,
        description="Moonshot Kimi-K2，长上下文 200K 优势。",
    ),

    # ────────────────────────── OpenAI ──────────────────────────
    "gpt-4o": Model(
        name="gpt-4o",
        provider="openai",
        model_id="gpt-4o",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        tier="flagship",
        region="global",
        max_context=128_000,
        vision=True,
        input_price_cny=18.0,
        output_price_cny=72.0,
        description="GPT-4o 多模态旗舰，业界标杆。",
    ),
    "gpt-4o-mini": Model(
        name="gpt-4o-mini",
        provider="openai",
        model_id="gpt-4o-mini",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
        tier="lite",
        region="global",
        max_context=128_000,
        input_price_cny=1.1,
        output_price_cny=4.3,
        description="GPT-4o Mini，便宜且能力够用。",
    ),

    # ────────────────────────── Anthropic ──────────────────────────
    "claude-sonnet-4-6": Model(
        name="claude-sonnet-4-6",
        provider="anthropic",
        model_id="claude-sonnet-4-6",
        base_url="https://api.anthropic.com",
        api_key_env="ANTHROPIC_API_KEY",
        tier="flagship",
        region="global",
        max_context=200_000,
        input_price_cny=22.0,
        output_price_cny=110.0,
        description="Claude Sonnet 4.6，工具调用最稳，指令遵循强。",
    ),
    "claude-haiku-4-5": Model(
        name="claude-haiku-4-5",
        provider="anthropic",
        model_id="claude-haiku-4-5-20251001",
        base_url="https://api.anthropic.com",
        api_key_env="ANTHROPIC_API_KEY",
        tier="lite",
        region="global",
        max_context=200_000,
        input_price_cny=2.0,
        output_price_cny=10.0,
        description="Claude Haiku 4.5，快且便宜。",
    ),

    # ────────────────────────── Google Gemini ──────────────────────────
    "gemini-2-5-pro": Model(
        name="gemini-2-5-pro",
        provider="gemini",
        model_id="gemini-2.5-pro",
        api_key_env="GOOGLE_API_KEY",
        tier="flagship",
        region="global",
        max_context=1_048_576,
        vision=True,
        input_price_cny=9.0,
        output_price_cny=36.0,
        description="Gemini 2.5 Pro，1M 超长上下文 + 多模态。",
    ),
    "gemini-2-0-flash": Model(
        name="gemini-2-0-flash",
        provider="gemini",
        model_id="gemini-2.0-flash",
        api_key_env="GOOGLE_API_KEY",
        tier="mainstream",
        region="global",
        max_context=1_048_576,
        vision=True,
        input_price_cny=0.7,
        output_price_cny=2.7,
        description="Gemini 2.0 Flash，便宜的长上下文选手。",
    ),
}


# ============================================================================
# 场景预设
# ============================================================================


@dataclass
class Scenario:
    """一个推荐组合（主 + fallback chain）。"""

    id: str
    name: str
    primary: str
    """主模型 name（必须在 MODELS 里）。"""

    fallback: list[str] = field(default_factory=list)
    """备用链，按顺序。"""

    description: str = ""
    tags: list[str] = field(default_factory=list)
    """标签：dev / prod / cn-compliance / long-context / cheap / m-mac / nv-gpu / cpu-only / global"""

    requires_local_runner: bool = False
    """主模型是本地推理时为 True（用于探测兜底）。"""


SCENARIOS: list[Scenario] = [
    Scenario(
        id="dev-mac",
        name="单机开发（Mac / Linux 笔记本）",
        primary="qwen3-8b-local",
        fallback=["deepseek-v3"],
        description="本地 Ollama 跑 8B 模型，云端 DeepSeek 兜底。免费 + 隐私。",
        tags=["dev", "m-mac", "cpu-only"],
        requires_local_runner=True,
    ),
    Scenario(
        id="prod-cn",
        name="国产合规 SaaS",
        primary="qwen-max",
        fallback=["glm-4-6", "doubao-pro"],
        description="阿里 Qwen-Max 主，GLM + 豆包 互备。三家国产都过等保。",
        tags=["prod", "cn-compliance"],
    ),
    Scenario(
        id="prod-global",
        name="海外 / 跨境业务",
        primary="claude-sonnet-4-6",
        fallback=["gpt-4o", "gemini-2-5-pro"],
        description="Claude 工具调用最稳，GPT-4o + Gemini 互备。",
        tags=["prod", "global"],
    ),
    Scenario(
        id="long-context",
        name="超长上下文（合同 / 报告分析）",
        primary="gemini-2-5-pro",
        fallback=["kimi-k2", "claude-sonnet-4-6"],
        description="Gemini 1M / Kimi 200K，处理大文档。",
        tags=["prod", "long-context", "global"],
    ),
    Scenario(
        id="cheapest",
        name="极致便宜（POC / 个人项目）",
        primary="deepseek-v3",
        fallback=["doubao-lite", "gpt-4o-mini"],
        description="DeepSeek-V3 价格屠夫，豆包 Lite 备用。",
        tags=["cheap", "dev"],
    ),
    Scenario(
        id="reasoning",
        name="复杂推理（数学 / 代码 / 多步规划）",
        primary="deepseek-r1",
        fallback=["claude-sonnet-4-6", "gpt-4o"],
        description="DeepSeek-R1 思维链强，Claude/GPT-4o 备份。",
        tags=["reasoning"],
    ),
    Scenario(
        id="prod-nv-gpu",
        name="自建机房 NVIDIA 24G+ GPU",
        primary="qwen3-32b-vllm",
        fallback=["deepseek-v3", "qwen-max"],
        description="本地 vLLM 跑 32B，云端兜底。",
        tags=["prod", "nv-gpu"],
        requires_local_runner=True,
    ),
    Scenario(
        id="balanced",
        name="平衡：性价比 + 稳定",
        primary="deepseek-v3",
        fallback=["qwen-plus", "doubao-pro"],
        description="DeepSeek 主力，Qwen-Plus 长上下文兜底，豆包速度。",
        tags=["prod", "cn-compliance"],
    ),
]


__all__ = ["MODELS", "Model", "Scenario", "SCENARIOS"]
