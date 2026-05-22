"""样例 OpenAPI 解析测试 + mock_data 测试。"""

from __future__ import annotations

import pytest

from chuanyi.devtools.sample_openapi import SAMPLE_OPENAPI_YAML, mock_data
from chuanyi.registry.openapi_parser import parse_openapi


@pytest.mark.unit
class TestSampleOpenAPI:
    def test_parses_without_errors(self):
        result = parse_openapi(SAMPLE_OPENAPI_YAML)
        assert not result.has_errors()
        assert len(result.tools) >= 5

    def test_covers_main_modes(self):
        result = parse_openapi(SAMPLE_OPENAPI_YAML)
        modes = {t.semantic_mode for t in result.tools}
        # 至少包含 link / inline / tool 三种
        assert "link" in modes
        assert "inline" in modes
        assert "tool" in modes

    def test_delete_with_confirm(self):
        result = parse_openapi(SAMPLE_OPENAPI_YAML)
        delete_op = next((t for t in result.tools if t.method == "DELETE"), None)
        assert delete_op is not None
        assert delete_op.confirm_required is True


@pytest.mark.unit
class TestMockData:
    def test_customer_returns_object(self):
        status, data = mock_data("/customers/42", {}, None)
        assert status == 200
        assert data["id"] == "42"

    def test_monthly_sales(self):
        status, data = mock_data("/stats/sales/monthly", {}, None)
        assert status == 200
        assert "data" in data
        assert "summary" in data
        assert len(data["data"]) == 6

    def test_orders_pagination(self):
        status, data = mock_data("/orders", {"page": "2"}, None)
        assert status == 200
        assert data["page"] == 2

    def test_today_stats_uses_cre_envelope(self):
        status, data = mock_data("/stats/today", {}, None)
        assert status == 200
        assert "chuanyi" in data
        assert data["chuanyi"]["render"] == "card"

    def test_unknown_path_404(self):
        status, _ = mock_data("/nope", {}, None)
        assert status == 404


@pytest.mark.unit
class TestMockApp:
    def test_app_constructible(self):
        # 至少能构造出来（不实际起 server）
        app = create_mock_app()
        assert app is not None
