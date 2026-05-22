"""CRE Envelope 单元测试。"""

from __future__ import annotations

import pytest

from chuanyi.modes.inline.cre_envelope import has_envelope, parse_envelope


@pytest.mark.unit
class TestHasEnvelope:
    def test_with_envelope(self):
        assert has_envelope({"chuanyi": {"render": "chart"}, "data": {}}) is True

    def test_no_envelope(self):
        assert has_envelope({"data": {}}) is False

    def test_envelope_not_dict(self):
        assert has_envelope({"chuanyi": "string"}) is False

    def test_non_dict_input(self):
        assert has_envelope([{"chuanyi": {}}]) is False
        assert has_envelope("text") is False

    def test_custom_field_name(self):
        assert has_envelope({"x": {"render": "chart"}}, field_name="x") is True
        assert has_envelope({"chuanyi": {"render": "chart"}}, field_name="x") is False


@pytest.mark.unit
class TestParseEnvelopeChart:
    def test_chart_with_dict_data(self):
        raw = {
            "chuanyi": {
                "render": "chart",
                "chart_type": "line",
                "title": "趋势",
                "summary": "最近 7 天",
            },
            "data": {
                "x_axis": ["1", "2", "3"],
                "series": [{"name": "PV", "data": [10, 20, 30]}],
            },
        }
        action = parse_envelope(raw, action_id="act1", trace_id="t1")
        assert action.subtype == "chart"
        assert action.chart_type == "line"
        assert action.config["x_axis"] == ["1", "2", "3"]
        assert action.summary == "最近 7 天"

    def test_chart_with_list_data(self):
        raw = {
            "chuanyi": {"render": "chart", "chart_type": "bar"},
            "data": [1, 2, 3],
        }
        action = parse_envelope(raw, action_id="actx", trace_id=None)
        assert action.subtype == "chart"
        assert action.config["series"][0]["data"] == [1, 2, 3]


@pytest.mark.unit
class TestParseEnvelopeTable:
    def test_table_with_explicit_columns(self):
        raw = {
            "chuanyi": {
                "render": "table",
                "title": "订单",
                "schema": {
                    "columns": [
                        {"key": "id", "label": "ID"},
                        {"key": "name", "label": "名称"},
                    ],
                    "pagination": {"page": 1, "page_size": 10, "total": 100},
                },
                "summary": "共 100 条",
            },
            "data": [{"id": 1, "name": "X"}],
        }
        action = parse_envelope(raw, action_id="actt", trace_id=None)
        assert action.subtype == "table"
        assert action.config.columns[0].label == "ID"
        assert action.config.pagination.total == 100
        assert action.summary == "共 100 条"

    def test_table_columns_inferred(self):
        raw = {
            "chuanyi": {"render": "table"},
            "data": [{"a": 1, "b": 2}],
        }
        action = parse_envelope(raw, action_id="actt2", trace_id=None)
        assert action.subtype == "table"
        keys = [c.key for c in action.config.columns]
        assert "a" in keys and "b" in keys

    def test_table_data_dict_with_rows(self):
        raw = {
            "chuanyi": {"render": "table"},
            "data": {"rows": [{"x": 1}]},
        }
        action = parse_envelope(raw, action_id="actt3", trace_id=None)
        assert action.subtype == "table"
        assert len(action.config.rows) == 1


@pytest.mark.unit
class TestParseEnvelopeCard:
    def test_metric_card(self):
        raw = {
            "chuanyi": {
                "render": "card",
                "variant": "metric",
                "title": "今日订单",
            },
            "data": {"value": 42, "unit": "笔"},
        }
        action = parse_envelope(raw, action_id="actc", trace_id=None)
        assert action.subtype == "card"
        assert action.variant == "metric"
        assert action.config["value"] == 42

    def test_card_with_scalar_data(self):
        raw = {
            "chuanyi": {"render": "card", "variant": "metric"},
            "data": 42,
        }
        action = parse_envelope(raw, action_id="actc2", trace_id=None)
        assert action.subtype == "card"
        assert action.config["value"] == 42


@pytest.mark.unit
class TestParseEnvelopeText:
    def test_text(self):
        raw = {
            "chuanyi": {"render": "text", "format": "plain", "title": "结果"},
            "data": "你好",
        }
        action = parse_envelope(raw, action_id="actx", trace_id=None)
        assert action.subtype == "text"
        assert action.content == "你好"
        assert action.format == "plain"


@pytest.mark.unit
class TestParseEnvelopeCode:
    def test_code(self):
        raw = {
            "chuanyi": {"render": "code", "language": "sql", "filename": "q.sql"},
            "data": "SELECT 1",
        }
        action = parse_envelope(raw, action_id="ac", trace_id=None)
        assert action.subtype == "code"
        assert action.language == "sql"
        assert action.content == "SELECT 1"
        assert action.filename == "q.sql"


@pytest.mark.unit
class TestParseEnvelopeReceipt:
    def test_receipt_with_artifacts(self):
        raw = {
            "chuanyi": {"render": "receipt", "title": "导出完成"},
            "data": {
                "status": "success",
                "summary": "导出 100 条记录",
                "duration_ms": 1234,
                "artifacts": [
                    {"type": "download", "title": "CSV 文件", "url": "https://files.example/x.csv"}
                ],
                "details": [
                    {"step": "export", "status": "ok", "message": "导出 100 条"}
                ],
            },
        }
        action = parse_envelope(raw, action_id="acr", trace_id=None)
        assert action is not None, "receipt 未被解析为 Action"
        assert action.subtype == "receipt"
        assert action.status == "success"
        assert action.duration_ms == 1234
        assert len(action.artifacts) == 1
        assert action.artifacts[0].type == "download"
        assert len(action.details) == 1


@pytest.mark.unit
class TestParseEnvelopeJson:
    def test_json_render(self):
        raw = {
            "chuanyi": {"render": "json"},
            "data": {"any": "thing"},
        }
        action = parse_envelope(raw, action_id="aj", trace_id=None)
        assert action.subtype == "json"
        assert action.content == {"any": "thing"}


@pytest.mark.unit
class TestParseEnvelopeNegative:
    def test_no_envelope_returns_none(self):
        assert parse_envelope({"foo": "bar"}, action_id="x", trace_id=None) is None

    def test_missing_render_returns_none(self):
        assert (
            parse_envelope(
                {"chuanyi": {"title": "X"}, "data": {}},
                action_id="x",
                trace_id=None,
            )
            is None
        )

    def test_unknown_render_returns_none(self):
        assert (
            parse_envelope(
                {"chuanyi": {"render": "exotic"}, "data": {}},
                action_id="x",
                trace_id=None,
            )
            is None
        )
