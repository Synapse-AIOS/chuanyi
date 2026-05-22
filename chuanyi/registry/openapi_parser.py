"""OpenAPI 3.0+ 解析器。

按 docs/v4/03-Tool协议.md 实现。

设计要点：
- 容错优先：真实世界 OpenAPI 文档质量参差不齐，必须给"哪一行哪个字段"的明确错误
- 不丢工具：解析失败的单个工具产生 warning 而不是整体 fail
- 自动模式判定：未声明 x-chuanyi-mode 时按 §4 规则自动判定
- DELETE 默认隐藏（除非 allow-delete）
- 不解析 OpenAPI 2.0（Swagger）—— 让客户先转 3.0
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Literal

import httpx
import yaml

from chuanyi.observability import get_logger
from chuanyi.schemas.tool import Parameter, ToolMeta

logger = get_logger(__name__)


# ============================================================================
# 数据结构
# ============================================================================


@dataclass
class ParseWarning:
    level: Literal["info", "warning", "error"]
    message: str
    operation_id: str | None = None
    field_path: str | None = None


@dataclass
class ParseResult:
    info: dict[str, Any] = field(default_factory=dict)
    """OpenAPI info 字段（title / version / x-chuanyi-* 元信息）。"""

    servers: list[str] = field(default_factory=list)
    """server URLs。"""

    tools: list[ToolMeta] = field(default_factory=list)
    warnings: list[ParseWarning] = field(default_factory=list)
    errors: list[ParseWarning] = field(default_factory=list)
    """致命错误（解析失败时）。"""

    def has_errors(self) -> bool:
        return bool(self.errors)


# ============================================================================
# 加载（HTTP / 文件 / inline）
# ============================================================================


async def fetch_openapi(
    *,
    source_type: Literal["openapi_url", "openapi_file", "openapi_inline"],
    source_url: str | None = None,
    source_path: str | None = None,
    content: str | None = None,
    timeout: int = 10,
) -> str:
    """加载 OpenAPI 原始文本。"""
    if source_type == "openapi_url":
        if not source_url:
            raise ValueError("openapi_url 需要 source_url")
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as client:
            resp = await client.get(source_url)
            resp.raise_for_status()
            return resp.text

    if source_type == "openapi_file":
        if not source_path:
            raise ValueError("openapi_file 需要 source_path")
        with open(source_path, encoding="utf-8") as f:
            return f.read()

    if source_type == "openapi_inline":
        if not content:
            raise ValueError("openapi_inline 需要 content")
        return content

    raise ValueError(f"未知 source_type: {source_type}")


# ============================================================================
# 解析主入口
# ============================================================================

# 模式自动判定：路径关键词 → mode
_INLINE_PATH_HINTS = ("/stats/", "/aggregate/", "/count/", "/summary/", "/distribution/")


def parse_openapi(
    raw: str,
    *,
    toolset_name: str,
    app_name: str,
    base_url: str,
    auth_config: dict[str, Any] | None = None,
    identity_passthrough: dict[str, str] | None = None,
    timeout_seconds: int = 10,
    allow_delete: bool = False,
) -> ParseResult:
    """解析 OpenAPI 文本为 ToolMeta 列表。"""
    result = ParseResult()

    # 1. 解析 YAML / JSON
    try:
        spec = yaml.safe_load(raw)
    except yaml.YAMLError as exc:
        result.errors.append(
            ParseWarning(level="error", message=f"YAML/JSON 解析错误：{exc}")
        )
        return result

    if not isinstance(spec, dict):
        result.errors.append(
            ParseWarning(level="error", message="OpenAPI 根必须是 mapping")
        )
        return result

    # 2. 校验 OpenAPI 版本
    openapi_version = str(spec.get("openapi", ""))
    if not openapi_version.startswith("3."):
        result.errors.append(
            ParseWarning(
                level="error",
                message=f"不支持的 OpenAPI 版本：{openapi_version or '未指定'}。"
                f"请用 OpenAPI 3.0+。",
            )
        )
        return result

    # 3. info 段
    info = spec.get("info", {}) or {}
    result.info = {
        "title": info.get("title", "Untitled"),
        "version": info.get("version", "0.0.0"),
        "openapi_version": openapi_version,
        "description": info.get("description"),
        # x-chuanyi-* 元信息
        "chuanyi_version": info.get("x-chuanyi-version"),
        "toolset_name": info.get("x-chuanyi-toolset-name") or toolset_name,
        "cre_default": bool(info.get("x-chuanyi-cre-default", False)),
    }

    # 4. servers
    servers = spec.get("servers", []) or []
    result.servers = [s["url"] for s in servers if isinstance(s, dict) and "url" in s]

    # 5. paths
    paths = spec.get("paths", {}) or {}
    if not isinstance(paths, dict):
        result.errors.append(
            ParseWarning(level="error", message="paths 必须是 mapping")
        )
        return result

    cre_default = result.info["cre_default"]

    for path, path_item in paths.items():
        if not isinstance(path_item, dict):
            continue
        for method in ("get", "post", "put", "patch", "delete", "head", "options"):
            operation = path_item.get(method)
            if not isinstance(operation, dict):
                continue
            try:
                tool = _parse_operation(
                    path=path,
                    method=method.upper(),
                    operation=operation,
                    toolset_name=result.info["toolset_name"],
                    app_name=app_name,
                    base_url=base_url,
                    auth_config=auth_config or {},
                    identity_passthrough=identity_passthrough or {},
                    timeout_seconds=timeout_seconds,
                    cre_default=cre_default,
                    allow_delete=allow_delete,
                    warnings=result.warnings,
                )
                if tool is None:
                    continue  # 隐藏的工具（DELETE / ignore）
                result.tools.append(tool)
            except Exception as exc:  # noqa: BLE001
                logger.warning(
                    "openapi_parse_op_failed",
                    path=path,
                    method=method,
                    error=str(exc),
                )
                result.warnings.append(
                    ParseWarning(
                        level="warning",
                        message=f"跳过 {method.upper()} {path}: {exc}",
                        field_path=f"paths.{path}.{method}",
                    )
                )

    return result


# ============================================================================
# Operation 解析
# ============================================================================


def _parse_operation(
    *,
    path: str,
    method: str,
    operation: dict[str, Any],
    toolset_name: str,
    app_name: str,
    base_url: str,
    auth_config: dict[str, Any],
    identity_passthrough: dict[str, str],
    timeout_seconds: int,
    cre_default: bool,
    allow_delete: bool,
    warnings: list[ParseWarning],
) -> ToolMeta | None:
    """解析单个 operation 为 ToolMeta。返回 None 表示该工具被隐藏。"""

    # ───────────────────────────────────────────────────────────────────
    # x-cy-* / x-chuanyi-* 前缀 + 字段格式 兼容层
    # ───────────────────────────────────────────────────────────────────
    # ChuanYi 老格式（v0.1）：扁平 string 字段
    #     x-chuanyi-render: "card"
    #     x-chuanyi-chart-mapping: {value_path: "$.x", x_axis_data: "...", series: [{name, data}]}
    # LittleMart 新格式（v0.2 docs）：dict + 不同字段名
    #     x-cy-render: {type, subtype, chart_type, variant, title}
    #     x-cy-result-mapping: {value, x_axis, series: [{name, data_key}], labels, values, fields, ...}
    # 这层做：① 前缀别名 ② render dict 拆字段 ③ result-mapping 内字段翻译
    # ───────────────────────────────────────────────────────────────────
    operation = dict(operation)

    # ① 通用前缀别名（不处理 render / result-mapping，下面单独搞）
    SPECIAL = {"render", "result-mapping"}
    for k in list(operation.keys()):
        if not (isinstance(k, str) and k.startswith("x-cy-")):
            continue
        suffix = k[len("x-cy-") :]
        if suffix in SPECIAL:
            continue
        alias = "x-chuanyi-" + suffix
        if alias not in operation:
            operation[alias] = operation[k]

    # ② render：dict → 拆 subtype/title/chart_type 到顶层
    cy_render = operation.get("x-cy-render")
    if isinstance(cy_render, dict):
        if "x-chuanyi-render" not in operation:
            rstr = cy_render.get("subtype") or cy_render.get("type")
            if isinstance(rstr, str):
                operation["x-chuanyi-render"] = rstr
        if "x-chuanyi-title" not in operation and isinstance(cy_render.get("title"), str):
            operation["x-chuanyi-title"] = cy_render["title"]
        if "x-chuanyi-chart-type" not in operation and isinstance(cy_render.get("chart_type"), str):
            operation["x-chuanyi-chart-type"] = cy_render["chart_type"]
    elif isinstance(cy_render, str) and "x-chuanyi-render" not in operation:
        operation["x-chuanyi-render"] = cy_render

    # ③ result-mapping：翻译 LittleMart 风格 → ChuanYi 风格，落到 x-chuanyi-chart-mapping
    if "x-chuanyi-chart-mapping" not in operation:
        cy_mapping = operation.get("x-cy-result-mapping")
        if isinstance(cy_mapping, dict):
            render_kind = operation.get("x-chuanyi-render")
            translated = _translate_lm_mapping(render_kind, cy_mapping)
            # v0.4.4 关键修复：把 x-cy-render dict 里的 variant / title_key 也合并进 mapping。
            # 之前漏掉这俩，导致 LittleMart 配 variant="kv" + title_key="name" 时下游 _map_card
            # 拿默认 "metric" 渲染 → variant=metric value=null → LLM 没数据可总结 → 编造客户姓名。
            if isinstance(cy_render, dict):
                for k in ("variant", "title_key", "subtitle_key", "unit"):
                    if k in cy_render and k not in translated:
                        translated[k] = cy_render[k]
            operation["x-chuanyi-chart-mapping"] = translated

    # operation_id：缺失时自动生成
    operation_id = operation.get("operationId")
    if not operation_id:
        operation_id = f"{method.lower()}_{path.replace('/', '_').strip('_')}"
        warnings.append(
            ParseWarning(
                level="warning",
                message=f"缺失 operationId，自动生成 {operation_id}",
                operation_id=operation_id,
                field_path=f"paths.{path}.{method.lower()}",
            )
        )

    # description / summary
    description = operation.get("description") or operation.get("summary")
    if not description:
        warnings.append(
            ParseWarning(
                level="warning",
                message=f"{operation_id}: 缺失 description 与 summary",
                operation_id=operation_id,
            )
        )

    # ignore 检查
    if operation.get("x-chuanyi-ignore", False):
        return None

    # DELETE 默认隐藏
    explicit_allow_delete = operation.get("x-chuanyi-allow-delete", False)
    if method == "DELETE" and not (allow_delete or explicit_allow_delete):
        warnings.append(
            ParseWarning(
                level="info",
                message=f"{operation_id}: DELETE 操作默认隐藏（不暴露给 LLM）",
                operation_id=operation_id,
            )
        )
        return None

    # 路径含 /admin/ 或 /internal/ 默认隐藏
    if "/admin/" in path or "/internal/" in path:
        if not operation.get("x-chuanyi-mode"):
            warnings.append(
                ParseWarning(
                    level="info",
                    message=f"{operation_id}: 路径含 /admin/ 或 /internal/，默认隐藏",
                    operation_id=operation_id,
                )
            )
            return None

    # parameters
    parameters: list[Parameter] = []
    for param_def in operation.get("parameters", []) or []:
        if not isinstance(param_def, dict):
            continue
        try:
            param = Parameter.model_validate(param_def)
            parameters.append(param)
        except Exception as exc:  # noqa: BLE001
            warnings.append(
                ParseWarning(
                    level="warning",
                    message=f"{operation_id}: 参数 {param_def.get('name')} 解析失败：{exc}",
                    operation_id=operation_id,
                )
            )

    # 模式判定
    semantic_mode = operation.get("x-chuanyi-mode")
    if semantic_mode and semantic_mode not in ("link", "inline", "tool"):
        warnings.append(
            ParseWarning(
                level="warning",
                message=f"{operation_id}: 未知 x-chuanyi-mode='{semantic_mode}'，回退自动判定",
                operation_id=operation_id,
            )
        )
        semantic_mode = None

    if not semantic_mode:
        semantic_mode = _auto_detect_mode(method, path)

    # 提取所有 x-chuanyi-* 字段
    return ToolMeta(
        operation_id=operation_id,
        method=method,
        path=path,
        summary=operation.get("summary"),
        description=description or "",
        parameters=parameters,
        request_body=operation.get("requestBody"),
        # x-chuanyi-* 扩展
        semantic_mode=semantic_mode,
        link_template=operation.get("x-chuanyi-link-template"),
        title=operation.get("x-chuanyi-title"),
        render=operation.get("x-chuanyi-render"),
        chart_type=operation.get("x-chuanyi-chart-type"),
        chart_mapping=operation.get("x-chuanyi-chart-mapping"),
        summary_path=operation.get("x-chuanyi-summary-path"),
        executor=operation.get("x-chuanyi-executor"),
        executor_config=operation.get("x-chuanyi-executor-config"),
        cre_enabled=bool(operation.get("x-chuanyi-cre", cre_default)),
        external=bool(operation.get("x-chuanyi-external", False)),
        open_in=operation.get("x-chuanyi-open-in"),
        ignored=False,
        allow_delete=explicit_allow_delete,
        inline_fallback=operation.get("x-chuanyi-inline-fallback"),
        # Phase 4 字段（先解析存好）
        confirm_required=operation.get("x-chuanyi-confirm") == "required"
            or bool(operation.get("x-cy-confirm-required", False)),
        form_fields=operation.get("x-chuanyi-form-fields"),
        # v0.4.3：读 form-required 让 dispatcher 知道要弹 form（缺 form_fields 时自动派生）
        form_required=bool(
            operation.get("x-chuanyi-form-required")
            or operation.get("x-cy-form-required", False)
        ),
        choice_options=operation.get("x-chuanyi-choice-options"),
        upload_config=operation.get("x-chuanyi-upload-config"),
        # v0.2.1：测试提示语（开发者写、Playground 显示、LLM 注入做 few-shot）
        # 兼容两种 key：x-chuanyi-test-prompts（旧）和 x-cy-test-prompts（新）
        test_prompts=_parse_test_prompts(operation),
        # 关联
        toolset_name=toolset_name,
        app_name=app_name,
        base_url=base_url,
        auth_config=auth_config,
        identity_passthrough=identity_passthrough,
        timeout_seconds=timeout_seconds,
        parse_warnings=[],
    )


def _translate_lm_mapping(render: str | None, mapping: dict) -> dict:
    """LittleMart 的 x-cy-result-mapping → ChuanYi 的 x-chuanyi-chart-mapping。

    字段名在两套规范里不一样（见 _parse_operation 兼容层注释）。
    这里按 render 类型分情况翻译；不认识的字段透传，未来 ChuanYi 升级 schema 即可读到。
    """
    if not isinstance(mapping, dict):
        return mapping
    out = dict(mapping)

    if render == "card":
        # metric 变体
        if "value" in out and "value_path" not in out:
            out["value_path"] = out.pop("value")
        # `trend` 在 LittleMart 是趋势百分比的路径；ChuanYi 的 trend_compare_path 是
        # "上期值"路径让它内部算 pct。语义不一样，但保留 trend 字段不丢，前端可读。
        # KV 变体：fields → items 风格不同，前端 _renderCard 已经能处理 fields，原样透传。

    elif render == "chart":
        # x_axis → x_axis_data
        if "x_axis" in out and "x_axis_data" not in out:
            out["x_axis_data"] = out.pop("x_axis")
        # series[].data_key → series[].data
        if isinstance(out.get("series"), list):
            new_series = []
            for s in out["series"]:
                if isinstance(s, dict):
                    s2 = dict(s)
                    if "data_key" in s2 and "data" not in s2:
                        s2["data"] = s2.pop("data_key")
                    new_series.append(s2)
                else:
                    new_series.append(s)
            out["series"] = new_series
        # 饼图：labels + values → series: [{name: labelsPath, value: valuesPath}]
        if "labels" in out and "values" in out and "series" not in out:
            out["series"] = [{"name": out.pop("labels"), "value": out.pop("values")}]

    # render == "table"：rows / columns / total / pagination 字段名两边一致，不用翻译

    return out


def _auto_detect_mode(method: str, path: str) -> Literal["link", "inline", "tool"]:
    """按 docs/v4/03-Tool协议.md §4 自动判定。"""
    method = method.upper()

    if method == "GET":
        if any(hint in path for hint in _INLINE_PATH_HINTS):
            return "inline"
        return "link"

    if method in ("POST", "PUT", "PATCH"):
        # /export/ 默认走 tool（http_proxy）
        if "/export/" in path:
            return "tool"
        return "link"

    # DELETE 在前面已被隐藏过滤；HEAD / OPTIONS 也不会到这里
    return "link"


def _parse_test_prompts(operation: dict) -> list[dict]:
    """提取 OpenAPI x-cy-test-prompts 数组并标准化为带 source 标签的 list[dict]。

    向后兼容：
      - list[str]  → 视为 source='human_authored'（OpenAPI 里写字符串数组的）
      - list[dict] → 直接接受，{text, source?, ...}（带元数据的）

    每条 dict 最少有 text 字段，可选 source / created_at / edited_by。
    最多保留 30 条（防止滥用）。

    source 取值：
      - human_authored          : 开发者从 0 写
      - ai_generated            : AI 草稿，未审核
      - ai_generated_then_edited: AI 草稿被改过
      - from_logs               : 从日志反向生成
    """
    raw = (
        operation.get("x-cy-test-prompts")
        or operation.get("x-chuanyi-test-prompts")
        or []
    )
    if not isinstance(raw, list):
        return []

    valid_sources = {
        "human_authored", "ai_generated",
        "ai_generated_then_edited", "from_logs",
    }
    out: list[dict] = []
    seen: set[str] = set()
    for item in raw:
        if isinstance(item, str):
            text = item.strip()
            source = "human_authored"  # OpenAPI 里写字符串默认是开发者写的
        elif isinstance(item, dict):
            text = str(item.get("text", "")).strip()
            source = item.get("source", "human_authored")
            if source not in valid_sources:
                source = "human_authored"
        else:
            continue
        if not text or text in seen:
            continue
        seen.add(text)
        entry: dict = {"text": text[:200], "source": source}
        # 透传元数据（如有）
        for k in ("created_at", "edited_by", "edit_count"):
            if isinstance(item, dict) and k in item:
                entry[k] = item[k]
        out.append(entry)
        if len(out) >= 30:
            break
    return out
