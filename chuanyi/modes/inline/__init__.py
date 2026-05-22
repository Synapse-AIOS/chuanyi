"""RenderAction：Chart / Table / Card / Text / Code / Json。

按 docs/v4/02-Action协议.md §4 实现。

模块构成：
- chart_mapping.py：JSONPath → 标准化 Action（路径 A）
- cre_envelope.py：CRE 响应信封解析（路径 B）
- querier.py：inline 模式主入口（双轨决策 + 失败降级）
"""

from chuanyi.modes.inline.chart_mapping import (
    ChartMappingError,
    apply_mapping,
    extract_summary,
)
from chuanyi.modes.inline.cre_envelope import (
    CRE_FIELD,
    has_envelope,
    parse_envelope,
)
from chuanyi.modes.inline.querier import InlineFetchError, query_inline

__all__ = [
    "CRE_FIELD",
    "ChartMappingError",
    "InlineFetchError",
    "apply_mapping",
    "extract_summary",
    "has_envelope",
    "parse_envelope",
    "query_inline",
]
