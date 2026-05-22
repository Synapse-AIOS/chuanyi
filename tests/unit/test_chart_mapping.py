"""chart_mapping 单元测试。"""

from __future__ import annotations

import pytest

from chuanyi.modes.inline.chart_mapping import apply_mapping, extract_summary


@pytest.mark.unit
class TestApplyMappingChart:
    def test_bar_chart_with_x_axis_and_series(self):
        raw = {
            "data": [
                {"month": "1月", "sales": 100},
                {"month": "2月", "sales": 200},
                {"month": "3月", "sales": 150},
            ]
        }
        action = apply_mapping(
            raw,
            render="chart",
            chart_type="bar",
            mapping={
                "x_axis_data": "$.data[*].month",
                "series": [{"name": "销售额", "data": "$.data[*].sales"}],
            },
            title="月度销售",
            action_id="act_test",
            trace_id="t1",
        )
        assert action.type == "render"
        assert action.subtype == "chart"
        assert action.chart_type == "bar"
        assert action.config["x_axis"]["data"] == ["1月", "2月", "3月"]
        assert action.config["series"][0]["name"] == "销售额"
        assert action.config["series"][0]["data"] == [100, 200, 150]
        assert action.trace_id == "t1"

    def test_pie_chart_with_paired_name_value(self):
        raw = {
            "data": [
                {"category": "A", "ratio": 0.4},
                {"category": "B", "ratio": 0.6},
            ]
        }
        action = apply_mapping(
            raw,
            render="chart",
            chart_type="pie",
            mapping={
                "series": [
                    {"name": "$.data[*].category", "value": "$.data[*].ratio"}
                ]
            },
            title="占比",
            action_id="act_pie",
            trace_id=None,
        )
        assert action.subtype == "chart"
        s = action.config["series"][0]
        assert {"name": "A", "value": 0.4} in s["data"]
        assert {"name": "B", "value": 0.6} in s["data"]

    def test_title_template_with_total(self):
        raw = {"total": 42, "items": []}
        action = apply_mapping(
            raw,
            render="chart",
            chart_type="bar",
            mapping={
                "title_template": "总计 {total} 条",
                "total_path": "$.total",
            },
            title=None,
            action_id="act_tt",
            trace_id=None,
        )
        assert action.config["title"] == "总计 42 条"


@pytest.mark.unit
class TestApplyMappingTable:
    def test_table_with_explicit_columns(self):
        raw = {
            "rows": [
                {"id": 1, "name": "X"},
                {"id": 2, "name": "Y"},
            ]
        }
        action = apply_mapping(
            raw,
            render="table",
            chart_type=None,
            mapping={
                "rows": "$.rows",
                "columns": [
                    {"key": "id", "label": "ID"},
                    {"key": "name", "label": "名称"},
                ],
            },
            title="列表",
            action_id="act_t",
            trace_id="t2",
        )
        assert action.subtype == "table"
        assert len(action.config.rows) == 2
        assert action.config.columns[0].label == "ID"

    def test_table_columns_inferred_from_first_row(self):
        raw = {"rows": [{"a": 1, "b": 2}]}
        action = apply_mapping(
            raw,
            render="table",
            chart_type=None,
            mapping={"rows": "$.rows"},
            title=None,
            action_id="act_t2",
            trace_id=None,
        )
        keys = [c.key for c in action.config.columns]
        assert "a" in keys and "b" in keys

    def test_table_pagination(self):
        raw = {
            "rows": [{"x": 1}],
            "page": 1,
            "page_size": 10,
            "total": 100,
        }
        action = apply_mapping(
            raw,
            render="table",
            chart_type=None,
            mapping={
                "rows": "$.rows",
                "pagination": {
                    "page": "$.page",
                    "page_size": "$.page_size",
                    "total": "$.total",
                },
            },
            title=None,
            action_id="act_pag",
            trace_id=None,
        )
        assert action.config.pagination.total == 100
        assert action.config.pagination.page == 1


@pytest.mark.unit
class TestApplyMappingCard:
    def test_metric_card(self):
        raw = {"value": 42, "previous": 40}
        action = apply_mapping(
            raw,
            render="card",
            chart_type=None,
            mapping={
                "variant": "metric",
                "value_path": "$.value",
                "unit": "件",
                "trend_compare_path": "$.previous",
            },
            title="销量",
            action_id="act_card",
            trace_id=None,
        )
        assert action.subtype == "card"
        assert action.variant == "metric"
        assert action.config["value"] == 42
        assert action.config["unit"] == "件"
        assert action.config["trend"]["direction"] == "up"

    def test_kv_card_from_dict(self):
        raw = {"k1": "v1", "k2": "v2"}
        action = apply_mapping(
            raw,
            render="card",
            chart_type=None,
            mapping={"variant": "kv", "items_path": "$"},
            title="信息",
            action_id="act_kv",
            trace_id=None,
        )
        assert action.variant == "kv"
        assert any(it["key"] == "k1" for it in action.config["items"])


@pytest.mark.unit
class TestApplyMappingText:
    def test_text_extracts_content(self):
        raw = {"message": "hello"}
        action = apply_mapping(
            raw,
            render="text",
            chart_type=None,
            mapping={"content_path": "$.message", "format": "plain"},
            title=None,
            action_id="act_text",
            trace_id=None,
        )
        assert action.subtype == "text"
        assert action.content == "hello"
        assert action.format == "plain"


@pytest.mark.unit
class TestApplyMappingCode:
    def test_code_with_language(self):
        raw = {"code": "print(1)"}
        action = apply_mapping(
            raw,
            render="code",
            chart_type=None,
            mapping={"content_path": "$.code", "language": "python"},
            title=None,
            action_id="act_code",
            trace_id=None,
        )
        assert action.subtype == "code"
        assert action.content == "print(1)"
        assert action.language == "python"


@pytest.mark.unit
class TestApplyMappingFallback:
    def test_render_json_falls_back_to_json_action(self):
        raw = {"any": "thing"}
        action = apply_mapping(
            raw,
            render="json",
            chart_type=None,
            mapping=None,
            title="Raw",
            action_id="act_j",
            trace_id=None,
        )
        assert action.subtype == "json"
        assert action.content == raw

    def test_unknown_render_falls_back_to_json(self):
        raw = {"foo": 1}
        action = apply_mapping(
            raw,
            render="unknown_xx",
            chart_type=None,
            mapping=None,
            title=None,
            action_id="act_u",
            trace_id=None,
        )
        assert action.subtype == "json"


@pytest.mark.unit
class TestExtractSummary:
    def test_extract_summary_string(self):
        raw = {"msg": "总销售额 100 万"}
        assert extract_summary(raw, "$.msg") == "总销售额 100 万"

    def test_extract_summary_number_to_string(self):
        raw = {"n": 42}
        assert extract_summary(raw, "$.n") == "42"

    def test_extract_summary_truncates_long(self):
        raw = {"msg": "x" * 1000}
        out = extract_summary(raw, "$.msg")
        assert out is not None
        assert len(out) == 500

    def test_extract_summary_none_when_path_empty(self):
        assert extract_summary({"a": 1}, None) is None
        assert extract_summary({"a": 1}, "") is None

    def test_extract_summary_returns_none_on_miss(self):
        assert extract_summary({"a": 1}, "$.missing") is None
