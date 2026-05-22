"""Tool Registry & Protocol（Layer 3）。

按 docs/v4/03-Tool协议.md 实现：
- openapi_parser: OpenAPI 3.0 解析（含容错 + x-chuanyi-* 扩展）
- openapi_importer: 把解析结果写入 DB
- tool_store: 内存 Tool Registry（按 app 索引、权限过滤）
- url_template: URL 模板渲染
- auth: 调外部 API 时的认证 Header 构造
- identity: user_context → HTTP Header 透传
- chart_mapping: JSONPath → 标准化图表数据（Phase 2）
- cre: ChuanYi Response Envelope 解析（Phase 2）
"""

from chuanyi.registry.auth import build_auth_headers
from chuanyi.registry.identity import inject_identity
from chuanyi.registry.openapi_importer import ImportSummary, import_openapi
from chuanyi.registry.openapi_parser import (
    ParseResult,
    ParseWarning,
    fetch_openapi,
    parse_openapi,
)
from chuanyi.registry.tool_store import ToolRegistry, get_registry, reset_registry
from chuanyi.registry.url_template import UrlTemplateError, render_url_template

__all__ = [
    "ImportSummary",
    "ParseResult",
    "ParseWarning",
    "ToolRegistry",
    "UrlTemplateError",
    "build_auth_headers",
    "fetch_openapi",
    "get_registry",
    "import_openapi",
    "inject_identity",
    "parse_openapi",
    "render_url_template",
    "reset_registry",
]
