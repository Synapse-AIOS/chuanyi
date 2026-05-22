"""模型推荐器（chuanyi recommend-models）。

按 docs/v4/09-模型网关与多模型支持.md §2 的支持矩阵实现。

模块构成：
- catalog.py     —— 模型目录 + 场景预设
- detector.py    —— 硬件 / 网络 / Ollama 探测
- recommender.py —— 推荐引擎（探测 + 评分 + Top5）
- yaml_writer.py —— 把推荐结果写入 chuanyi.yaml
"""

from chuanyi.recommendations.catalog import (
    MODELS,
    SCENARIOS,
    Model,
    Scenario,
)
from chuanyi.recommendations.detector import (
    HardwareInfo,
    detect,
)
from chuanyi.recommendations.recommender import (
    Recommendation,
    recommend,
)

__all__ = [
    "HardwareInfo",
    "MODELS",
    "Model",
    "Recommendation",
    "SCENARIOS",
    "Scenario",
    "detect",
    "recommend",
]
