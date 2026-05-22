"""chart_mapping 引擎 —— 把外部 API 响应按 JSONPath 转换成 Render Action 数据。

按 docs/v4/03-Tool协议.md §5 实现。

设计要点：
- 基于 jsonpath_ng（语法稳定 + 支持 [*] / .. 通配）
- 支持 5 种渲染：chart / table / card / text / code
- 不动响应原文，只抽取 + 重组
- 找不到字段时返回空（不抛错），让 LLM 看到"数据为空"的语义
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote, urlencode

from jsonpath_ng.ext import parse as _parse_jsonpath

from chuanyi.observability import get_logger
from chuanyi.schemas.action import (
    CardAction,
    ChartAction,
    CodeAction,
    JsonAction,
    TableAction,
    TableColumn,
    TableConfig,
    TablePagination,
    TextAction,
    ViewMoreLink,
)

logger = get_logger(__name__)

# v0.4：列表预览的全局默认上限。比这多的数据让用户去业务页查看（带 deep-link）
DEFAULT_MAX_PREVIEW_ROWS = 10


class ChartMappingError(ValueError):
    """chart_mapping 配置或数据出错。"""


def _jsonpath(data: Any, path: str) -> Any:
    """JSONPath 抽取，单值返回值，多值返回列表。"""
    if not path:
        return None
    try:
        expr = _parse_jsonpath(path)
        matches = [m.value for m in expr.find(data)]
    except Exception as exc:  # noqa: BLE001
        logger.warning("jsonpath_parse_error", path=path, error=str(exc))
        return None
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    return matches


# ============================================================================
# Chart 映射
# ============================================================================


def _map_chart(
    raw: Any,
    mapping: dict[str, Any],
    *,
    chart_type: str,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> ChartAction:
    """把响应按 mapping 抽取成 ChartAction。"""
    config: dict[str, Any] = {}
    if title:
        config["title"] = title

    # title_template + total_path
    if "title_template" in mapping:
        total = _jsonpath(raw, mapping.get("total_path", ""))
        config["title"] = str(mapping["title_template"]).replace(
            "{total}", str(total or "?")
        )

    # x_axis
    if "x_axis_data" in mapping:
        x_data = _jsonpath(raw, mapping["x_axis_data"])
        config["x_axis"] = {
            "type": "category",
            "data": x_data if isinstance(x_data, list) else [x_data] if x_data else [],
        }
        config["y_axis"] = {"type": "value"}

    # series
    series_def = mapping.get("series", [])
    if isinstance(series_def, list):
        config["series"] = [_build_series(raw, s) for s in series_def]

    # options 直接透传
    if "options" in mapping:
        config["options"] = mapping["options"]

    return ChartAction(
        id=action_id,
        title=title,
        chart_type=chart_type,  # type: ignore[arg-type]
        config=config,
        trace_id=trace_id,
    )


def _build_series(raw: Any, series_def: dict[str, Any]) -> dict[str, Any]:
    """处理单个 series 定义。

    支持两种形态：
    - 饼图：{name: "$.data[*].x", value: "$.data[*].y"}（聚合成 [{name, value}]）
    - 柱/折线：{name: "字面值", data: "$.x[*].y"}
    """
    item: dict[str, Any] = {}

    name_def = series_def.get("name")
    value_def = series_def.get("value")
    data_def = series_def.get("data")

    # 饼图 / 散点：name 与 value 都是 JSONPath，配对成 [{name, value}]
    if name_def and value_def and _is_jsonpath(name_def) and _is_jsonpath(value_def):
        names = _jsonpath(raw, name_def)
        values = _jsonpath(raw, value_def)
        if not isinstance(names, list):
            names = [names]
        if not isinstance(values, list):
            values = [values]
        return {
            "type": "pie",  # 默认类型，外层 chart_type 决定真实类型
            "data": [
                {"name": str(n), "value": v}
                for n, v in zip(names, values, strict=False)
                if v is not None
            ],
        }

    # 柱状/折线：name 字面值 + data JSONPath
    if name_def is not None and not _is_jsonpath(name_def):
        item["name"] = name_def
    if data_def:
        data = _jsonpath(raw, data_def) if _is_jsonpath(data_def) else data_def
        item["data"] = data if isinstance(data, list) else [data] if data else []

    return item


def _is_jsonpath(value: Any) -> bool:
    return isinstance(value, str) and value.startswith("$")


# ============================================================================
# Table 映射
# ============================================================================


def _map_table(
    raw: Any,
    mapping: dict[str, Any],
    *,
    title: str | None,
    action_id: str,
    trace_id: str | None,
    args: dict[str, Any] | None = None,
    base_url: str | None = None,
) -> TableAction:
    # v0.4.2：rows path fallback —— 老代码硬写 $.rows，业务多用 $.data / $.list / $.items；
    # 找不到时按常见命名穷举一次（warning 提示开发者补 mapping），不再静默空表。
    rows_path = mapping.get("rows")
    if rows_path and _is_jsonpath(rows_path):
        rows = _jsonpath(raw, rows_path)
    else:
        rows = raw

    if not isinstance(rows, list):
        # 自动尝试：若 raw 顶层是 dict，看常见列表字段
        if isinstance(raw, dict):
            for guess in ("data", "rows", "items", "list", "results"):
                v = raw.get(guess)
                if isinstance(v, list):
                    logger.warning(
                        "table_rows_path_inferred",
                        configured=rows_path,
                        inferred=f"$.{guess}",
                        hint="建议在 x-cy-result-mapping 显式写 rows: $." + guess,
                    )
                    rows = v
                    break
        if not isinstance(rows, list):
            rows = [rows] if rows is not None else []

    columns_def = mapping.get("columns", [])
    columns = [TableColumn(**c) for c in columns_def] if columns_def else _infer_columns(rows)

    # 预读 total（pagination 配置或 mapping.total 路径）
    total: int | None = None
    if "total" in mapping and _is_jsonpath(mapping["total"]):
        total_val = _jsonpath(raw, mapping["total"])
        if isinstance(total_val, (int, float)):
            total = int(total_val)

    # ① 预览截断：超过 max_preview_rows 只保留前 N 条，供 chat 里展示
    max_preview = int(mapping.get("max_preview_rows", DEFAULT_MAX_PREVIEW_ROWS))
    full_count = len(rows)
    if full_count > max_preview:
        rows = rows[:max_preview]

    pagination = None
    pag_cfg = mapping.get("pagination")
    if pag_cfg:
        pagination = TablePagination(
            page=int(_jsonpath(raw, pag_cfg.get("page", "")) or 1),
            page_size=int(_jsonpath(raw, pag_cfg.get("page_size", "")) or len(rows)),
            total=int(_jsonpath(raw, pag_cfg.get("total", "")) or total or full_count),
        )
    elif total is not None:
        pagination = TablePagination(page=1, page_size=len(rows), total=total)

    # ② Deep-link：如果总数超过预览数，给一个跳业务页的链接（带回填条件）
    view_more = _build_view_more(
        mapping.get("deep_link"),
        args=args or {},
        total=total if total is not None else full_count,
        rendered=len(rows),
        base_url=base_url,
        raw=raw,
    )

    return TableAction(
        id=action_id,
        title=title,
        config=TableConfig(columns=columns, rows=rows, pagination=pagination),
        trace_id=trace_id,
        view_more=view_more,
    )


def _build_view_more(
    deep_link: dict[str, Any] | None,
    *,
    args: dict[str, Any],
    total: int | None,
    rendered: int,
    base_url: str | None,
    raw: Any = None,
) -> ViewMoreLink | None:
    """根据 mapping.deep_link 配置生成 ViewMoreLink。

    URL 来源优先级（v0.4.1）：
      ① **业务响应自带 view_url**（推荐）—— deep_link.view_url 是 JSONPath，
         指向响应里的字段；业务方完全自主决定 URL 怎么拼。
      ② **url_template 拼接**（兜底）—— 当业务响应没自带时，按 pass_args
         从 LLM 给的 args 拼 query string。

    示例 deep_link 配置：
        # 推荐：业务方在 API 响应里返回 view_url 字段
        {
          "view_url": "$.view_url",                       # JSONPath
          "label_template": "查看全部 {total} 条",
        }

        # 兜底：ChuanYi 自己拼
        {
          "url_template": "/console/orders?{query}",
          "pass_args": ["status", "since", "until"],
          "label_template": "查看全部 {total} 条",
          "target": "_blank",
        }
    """
    if not isinstance(deep_link, dict):
        return None
    # 总数 ≤ 已展示数 → 不需要"查看更多"
    if total is not None and total <= rendered:
        return None

    url: str | None = None

    # ① 业务响应自带 view_url（最权威）
    view_url_path = deep_link.get("view_url")
    if isinstance(view_url_path, str) and view_url_path.startswith("$") and raw is not None:
        v = _jsonpath(raw, view_url_path)
        if isinstance(v, str) and v:
            url = v

    # ② 兜底：url_template + pass_args 拼接
    if not url:
        url_template = deep_link.get("url_template")
        if not url_template:
            return None
        pass_args = deep_link.get("pass_args") or []
        # v0.4.2：urlencode 替代手拼，正确处理 = / & / 中文 key / 列表值
        kv_pairs = [(k, args[k]) for k in pass_args if k in args and args[k] not in (None, "")]
        query = urlencode(kv_pairs, doseq=True)
        url = url_template.replace("{query}", query).replace("{total}", str(total or ""))

    # 相对路径补 base_url
    if base_url and url.startswith("/"):
        url = base_url.rstrip("/") + url

    label = (deep_link.get("label_template") or "查看全部 {total} 条").replace(
        "{total}", str(total) if total is not None else "更多",
    )
    target = deep_link.get("target") or "_blank"
    if target not in ("_blank", "_self"):
        target = "_blank"

    return ViewMoreLink(label=label, url=url, target=target)


def _infer_columns(rows: list[dict]) -> list[TableColumn]:
    """从首行推断 columns。"""
    if not rows or not isinstance(rows[0], dict):
        return []
    return [TableColumn(key=k, label=k) for k in rows[0]]


# ============================================================================
# Card 映射
# ============================================================================


def _map_card(
    raw: Any,
    mapping: dict[str, Any],
    *,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> CardAction:
    variant = mapping.get("variant", "metric")

    if variant == "metric":
        value = _jsonpath(raw, mapping.get("value_path", ""))
        cfg: dict[str, Any] = {"value": value}
        if "unit" in mapping:
            cfg["unit"] = mapping["unit"]
        compare = _jsonpath(raw, mapping.get("trend_compare_path", ""))
        if compare is not None and isinstance(value, (int, float)):
            try:
                pct = (value - compare) / max(abs(compare), 1) * 100
                cfg["trend"] = {
                    "direction": "up" if pct > 0 else ("down" if pct < 0 else "flat"),
                    "value": f"{pct:+.1f}%",
                    "compared_to": mapping.get("trend_compared_to", "上期"),
                }
            except (TypeError, ZeroDivisionError):
                pass
        return CardAction(
            id=action_id,
            title=title,
            variant="metric",
            config=cfg,
            trace_id=trace_id,
        )

    if variant == "kv":
        items_path = mapping.get("items_path", "$")
        items = _jsonpath(raw, items_path) if _is_jsonpath(items_path) else raw

        # v0.4.4：优先使用 fields 配置（{key, label}）—— LittleMart 风格，给中文 label + 选字段
        fields_cfg = mapping.get("fields")
        kv_items: list[dict[str, Any]] = []
        if isinstance(fields_cfg, list) and isinstance(items, dict):
            for fld in fields_cfg:
                if not isinstance(fld, dict):
                    continue
                key = fld.get("key")
                if not key:
                    continue
                val = items.get(key)
                kv_items.append({
                    "key": key,
                    "label": fld.get("label", key),
                    "value": val,
                })
        elif isinstance(items, dict):
            kv_items = [{"key": k, "label": k, "value": v} for k, v in items.items()]
        else:
            kv_items = items if isinstance(items, list) else []

        # title_key：从 raw 里拿一个字段当卡片主标题，例如客户姓名
        title_key = mapping.get("title_key")
        actual_title = title
        if title_key and isinstance(raw, dict) and raw.get(title_key):
            actual_title = f"{title} · {raw[title_key]}" if title else str(raw[title_key])

        return CardAction(
            id=action_id,
            title=actual_title,
            variant="kv",
            config={"items": kv_items},
            trace_id=trace_id,
        )

    # gauge / 兜底
    return CardAction(
        id=action_id,
        title=title,
        variant="metric",
        config={"value": str(raw)[:200]},
        trace_id=trace_id,
    )


# ============================================================================
# Text / Code 映射
# ============================================================================


def _map_text(
    raw: Any,
    mapping: dict[str, Any],
    *,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> TextAction:
    content_path = mapping.get("content_path")
    content = _jsonpath(raw, content_path) if content_path else raw
    return TextAction(
        id=action_id,
        title=title,
        format=mapping.get("format", "markdown"),  # type: ignore[arg-type]
        content=str(content) if content is not None else "",
        variant=mapping.get("variant", "default"),  # type: ignore[arg-type]
        trace_id=trace_id,
    )


def _map_code(
    raw: Any,
    mapping: dict[str, Any],
    *,
    title: str | None,
    action_id: str,
    trace_id: str | None,
) -> CodeAction:
    content_path = mapping.get("content_path")
    content = _jsonpath(raw, content_path) if content_path else raw
    return CodeAction(
        id=action_id,
        title=title,
        language=mapping.get("language", "text"),
        content=str(content) if content is not None else "",
        filename=mapping.get("filename"),
        copyable=mapping.get("copyable", True),
        trace_id=trace_id,
    )


# ============================================================================
# 主入口
# ============================================================================


def apply_mapping(
    raw: Any,
    *,
    render: str,
    chart_type: str | None,
    mapping: dict[str, Any] | None,
    title: str | None,
    action_id: str,
    trace_id: str | None,
    args: dict[str, Any] | None = None,
    base_url: str | None = None,
) -> ChartAction | TableAction | CardAction | TextAction | CodeAction | JsonAction:
    """把响应原文按 mapping 转成具体 Action。

    Args:
        raw: 外部 API 响应（已 json.parse）
        render: chart / table / card / text / code / json
        chart_type: 仅 render=chart 时用
        mapping: x-chuanyi-chart-mapping 配置；可为 None（render=json 兜底）
        title: 卡片标题
        action_id: 预生成的 action id
        trace_id: 关联到 trace
        args: LLM 提供的工具调用参数；构造 deep-link 时回填到 URL
        base_url: 工具的 base_url；deep-link 里 url_template 是相对路径时用来拼绝对地址
    """
    mapping = mapping or {}

    try:
        if render == "chart":
            return _map_chart(
                raw, mapping,
                chart_type=chart_type or "bar",
                title=title, action_id=action_id, trace_id=trace_id,
            )
        if render == "table":
            return _map_table(
                raw, mapping,
                title=title, action_id=action_id, trace_id=trace_id,
                args=args, base_url=base_url,
            )
        if render == "card":
            return _map_card(raw, mapping, title=title, action_id=action_id, trace_id=trace_id)
        if render == "text":
            return _map_text(raw, mapping, title=title, action_id=action_id, trace_id=trace_id)
        if render == "code":
            return _map_code(raw, mapping, title=title, action_id=action_id, trace_id=trace_id)
    except Exception as exc:  # noqa: BLE001
        logger.warning(
            "chart_mapping_apply_failed",
            render=render,
            error=str(exc),
            trace_id=trace_id,
        )
        # 失败 → 退回 JSON 兜底

    # render=json 或上面失败 → JSON 兜底
    return JsonAction(
        id=action_id,
        title=title,
        content=raw,
        collapsible=True,
        trace_id=trace_id,
    )


def extract_summary(raw: Any, summary_path: str | None) -> str | None:
    """按 summary_path 抽取给 LLM 的摘要。"""
    if not summary_path:
        return None
    val = _jsonpath(raw, summary_path)
    if val is None:
        return None
    if isinstance(val, str):
        return val[:500]
    return str(val)[:500]
