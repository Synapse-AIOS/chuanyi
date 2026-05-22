"""统一错误码表 + next_step 文案。

按 docs/v4/02-Action协议.md §8 实现。

设计要点：
- 每个错都有 code / message / next_step / docs_url
- LLM 看 next_step 自纠；前端展示 message + next_step；运维看 docs_url
- 把所有 raise 都聚合到这里，避免散点 message
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ErrorEntry:
    code: str
    message: str
    """给前端 / LLM 看的简短描述（中文）。"""
    next_step: str
    """给开发者的下一步行动建议。"""
    docs_url: str = ""
    """如果有，指向 docs/ 里的具体章节。"""

    def to_dict(self, *, detail: str = "") -> dict[str, str]:
        msg = self.message if not detail else f"{self.message}：{detail}"
        return {
            "code": self.code,
            "message": msg,
            "next_step": self.next_step,
            "docs_url": self.docs_url,
        }


# ============================================================================
# 错误码注册（按错误大类排）
# ============================================================================

# ── Tool / Action ────────────────────────────────────────────────────────────
TOOL_NOT_FOUND = ErrorEntry(
    code="tool_not_found",
    message="工具不存在",
    next_step=(
        "请在 LLM 可见工具列表中选择有效的 operation_id。"
        "用 `chuanyi tool list --app <app>` 查看已注册工具。"
    ),
    docs_url="docs/v4/03-Tool协议.md",
)

MISSING_REQUIRED_ARGS = ErrorEntry(
    code="missing_required_args",
    message="缺少必填参数",
    next_step="请检查工具的 parameters 定义，补全所有 required=true 的参数。",
    docs_url="docs/v4/03-Tool协议.md",
)

INLINE_FETCH_ERROR = ErrorEntry(
    code="inline_fetch_error",
    message="调用外部 API 失败",
    next_step=(
        "1) 检查工具的 base_url 是否可达：curl -I <base_url>。"
        "2) 检查 auth_config / API Key 环境变量。"
        "3) 在 toolset 配置 inline_fallback=link 启用降级。"
    ),
    docs_url="docs/v4/03-Tool协议.md",
)

TOOL_EXECUTION_ERROR = ErrorEntry(
    code="tool_execution_error",
    message="工具执行器内部错误",
    next_step="检查 executor / executor_config 配置；查 tool_calls 表看具体错误。",
)

CHAIN_NO_STEPS = ErrorEntry(
    code="chain_no_steps",
    message="chain 执行器需要 executor_config.steps",
    next_step="在 OpenAPI x-chuanyi-executor-config 里配 steps 数组（至少一步）。",
)

CHAIN_STEP_FAILED = ErrorEntry(
    code="chain_step_failed",
    message="chain 中某一步 HTTP 调用失败",
    next_step="看 ReceiptAction.details 里 error 步骤的 message；确认该步 URL / body 模板正确。",
)

HTTP_PROXY_FAILED = ErrorEntry(
    code="http_proxy_failed",
    message="http_proxy 调外部 API 失败",
    next_step="同 inline_fetch_error。",
)

CUSTOM_PYTHON_NO_SCRIPT = ErrorEntry(
    code="custom_python_no_script",
    message="自定义 Python 没有脚本可执行",
    next_step="在 executor_config 中提供 script_path 或 script_inline。",
    docs_url="docs/v4/05-Python扩展.md",
)

CUSTOM_PYTHON_TIMEOUT = ErrorEntry(
    code="custom_python_timeout",
    message="自定义 Python 脚本超时",
    next_step="增加 timeout 或优化脚本性能。当前默认 30s。",
)

CUSTOM_PYTHON_ERROR = ErrorEntry(
    code="custom_python_error",
    message="自定义 Python 脚本运行错误",
    next_step="查 traceback；用 `chuanyi tool test` 离线调试。",
)

MISSING_CHUANYI_RUN = ErrorEntry(
    code="missing_chuanyi_run",
    message="自定义脚本未定义 chuanyi_run 函数",
    next_step="脚本必须定义 def chuanyi_run(ctx, args): ...",
    docs_url="docs/v4/05-Python扩展.md",
)

SCRIPT_RUNTIME_ERROR = ErrorEntry(
    code="script_runtime_error",
    message="自定义脚本运行时异常",
    next_step="查日志 traceback；本地用 python runner.py 直接复现。",
)

# ── Mode / Dispatcher ────────────────────────────────────────────────────────
MODE_NOT_IMPLEMENTED = ErrorEntry(
    code="mode_not_implemented",
    message="该 semantic_mode 暂未实现",
    next_step="检查 tool.semantic_mode 是否合法（link / inline / tool）。",
)

UNKNOWN_MODE = ErrorEntry(
    code="unknown_mode",
    message="未知的 semantic_mode 取值",
    next_step="必须是 link / inline / tool 之一。检查 OpenAPI x-chuanyi-mode。",
    docs_url="docs/v4/03-Tool协议.md",
)

# ── API ──────────────────────────────────────────────────────────────────────
UNAUTHORIZED = ErrorEntry(
    code="unauthorized",
    message="缺少或无效的 Authorization 头",
    next_step="请求头加 'Authorization: Bearer <api_key>'。`chuanyi bootstrap` 拿到 dev key。",
)

INVALID_API_KEY = ErrorEntry(
    code="invalid_api_key",
    message="API Key 无效或已撤销",
    next_step="检查 Bearer token 是否拼写正确；用 `chuanyi bootstrap` 重新生成 dev key。",
)

APP_FORBIDDEN = ErrorEntry(
    code="app_forbidden",
    message="该 API Key 不允许访问目标 app",
    next_step="在 ApiKey.apps 里加上目标 app 名（控制台 App 详情或编辑 chuanyi.yaml）。",
)

INVALID_APP = ErrorEntry(
    code="invalid_app",
    message="App 不存在",
    next_step="先 `chuanyi app list` 看可用列表，或在控制台创建。",
)

MODEL_UNAVAILABLE = ErrorEntry(
    code="model_unavailable",
    message="模型未配置或不可达",
    next_step=(
        "1) 用 `chuanyi recommend-models` 探测推荐组合。"
        "2) 检查 chuanyi.yaml 的 models: 段。"
        "3) 模型 endpoint 是否能 ping 通（curl base_url/v1/models）。"
    ),
    docs_url="docs/v4/09-模型网关与多模型支持.md",
)

LLM_UNAVAILABLE = ErrorEntry(
    code="llm_unavailable",
    message="所有候选 LLM 都不可用",
    next_step=(
        "fallback_chain 也全挂了。检查网络 / API Key / 模型是否被供应商限流。"
        "用 `chuanyi doctor` 自诊断。"
    ),
)

# ── OpenAPI 导入 ──────────────────────────────────────────────────────────────
OPENAPI_FETCH_FAILED = ErrorEntry(
    code="openapi_fetch_failed",
    message="OpenAPI 文档拉取失败",
    next_step="检查 source_url 是否可达；本地文件确认路径与权限。",
)

OPENAPI_PARSE_FAILED = ErrorEntry(
    code="openapi_parse_failed",
    message="OpenAPI 文档解析失败",
    next_step="先用 swagger-editor 打开看是否合法；ChuanYi 不支持 OpenAPI 2.0 / Swagger，要先转 3.0。",
)

OPENAPI_IMPORT_FAILED = ErrorEntry(
    code="openapi_import_failed",
    message="OpenAPI 导入到 DB 失败",
    next_step="查后端日志 'openapi_import_failed'；常见为 base_url 重复 / app_name 不存在。",
)

# ── Prompt / Resume ──────────────────────────────────────────────────────────
PROMPT_NOT_FOUND = ErrorEntry(
    code="prompt_not_found",
    message="prompt_id 不存在或已超时",
    next_step="用户响应必须在 timeout_seconds 内（默认 5 分钟）。超时后请用户重新发起请求。",
)

PROMPT_SESSION_MISMATCH = ErrorEntry(
    code="prompt_session_mismatch",
    message="prompt 与 session 不匹配",
    next_step="resume 请求的 session_id 必须与原对话相同。",
)

# ── Generic / Internal ───────────────────────────────────────────────────────
INTERNAL_ERROR = ErrorEntry(
    code="internal_error",
    message="内部错误",
    next_step="查后端 structlog 日志（搜 trace_id）；如能复现，请提 issue。",
)


# ============================================================================
# 索引（code → ErrorEntry）
# ============================================================================

ALL_ERRORS: dict[str, ErrorEntry] = {
    e.code: e
    for e in [
        TOOL_NOT_FOUND,
        MISSING_REQUIRED_ARGS,
        INLINE_FETCH_ERROR,
        TOOL_EXECUTION_ERROR,
        CHAIN_NO_STEPS,
        CHAIN_STEP_FAILED,
        HTTP_PROXY_FAILED,
        CUSTOM_PYTHON_NO_SCRIPT,
        CUSTOM_PYTHON_TIMEOUT,
        CUSTOM_PYTHON_ERROR,
        MISSING_CHUANYI_RUN,
        SCRIPT_RUNTIME_ERROR,
        MODE_NOT_IMPLEMENTED,
        UNKNOWN_MODE,
        UNAUTHORIZED,
        INVALID_API_KEY,
        APP_FORBIDDEN,
        INVALID_APP,
        MODEL_UNAVAILABLE,
        LLM_UNAVAILABLE,
        OPENAPI_FETCH_FAILED,
        OPENAPI_PARSE_FAILED,
        OPENAPI_IMPORT_FAILED,
        PROMPT_NOT_FOUND,
        PROMPT_SESSION_MISMATCH,
        INTERNAL_ERROR,
    ]
}


def get(code: str) -> ErrorEntry:
    """按 code 查（不存在返回 INTERNAL_ERROR 兜底）。"""
    return ALL_ERRORS.get(code, INTERNAL_ERROR)


def explain(code: str, *, detail: str = "") -> dict[str, str]:
    """便捷封装：直接给 FastAPI HTTPException.detail 用。"""
    return get(code).to_dict(detail=detail)


__all__ = [
    "ALL_ERRORS",
    "ErrorEntry",
    "explain",
    "get",
    # 常用导出
    "INLINE_FETCH_ERROR",
    "INVALID_APP",
    "MODEL_UNAVAILABLE",
    "TOOL_NOT_FOUND",
]
