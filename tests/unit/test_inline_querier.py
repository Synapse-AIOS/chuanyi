"""Inline Querier 单元测试（不打真实网络，全 mock httpx）。"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import httpx
import pytest

from chuanyi.modes.inline.querier import InlineFetchError, query_inline
from chuanyi.schemas.tool import ToolMeta


def _tool(**extras) -> ToolMeta:
    base = dict(
        operation_id="getStats",
        method="GET",
        path="/stats",
        description="stats",
        semantic_mode="inline",
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
    )
    base.update(extras)
    return ToolMeta(**base)


class _FakeResponse:
    def __init__(self, json_data=None, text="", raise_status=None):
        self._json = json_data
        self.text = text
        self._raise_status = raise_status

    def raise_for_status(self):
        if self._raise_status:
            raise self._raise_status

    def json(self):
        if self._json is None:
            raise ValueError("not json")
        return self._json


class _FakeClient:
    def __init__(self, response):
        self._response = response

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def request(self, *args, **kwargs):
        return self._response


@pytest.mark.unit
class TestQueryInlineCREPath:
    async def test_cre_envelope_returns_chart(self):
        resp = _FakeResponse(
            json_data={
                "chuanyi": {"render": "chart", "chart_type": "bar"},
                "data": {"series": [{"data": [1, 2, 3]}]},
            }
        )
        with patch(
            "chuanyi.modes.inline.querier.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            action = await query_inline(
                _tool(render="chart"),
                args={},
                user_context={},
                trace_id="t1",
            )
            assert action.subtype == "chart"


@pytest.mark.unit
class TestQueryInlineMappingPath:
    async def test_chart_mapping_path(self):
        resp = _FakeResponse(
            json_data={"data": [{"month": "1月", "v": 100}]}
        )
        with patch(
            "chuanyi.modes.inline.querier.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            action = await query_inline(
                _tool(
                    render="chart",
                    chart_type="bar",
                    chart_mapping={
                        "x_axis_data": "$.data[*].month",
                        "series": [{"name": "V", "data": "$.data[*].v"}],
                    },
                ),
                args={},
                user_context={},
                trace_id=None,
            )
            assert action.subtype == "chart"
            assert action.config["x_axis"]["data"] == ["1月"]

    async def test_summary_path_attached(self):
        resp = _FakeResponse(
            json_data={"msg": "总数 5", "data": [{"a": 1}]}
        )
        with patch(
            "chuanyi.modes.inline.querier.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            action = await query_inline(
                _tool(render="table", summary_path="$.msg"),
                args={},
                user_context={},
                trace_id=None,
            )
            assert action.subtype == "table"
            assert action.summary == "总数 5"


@pytest.mark.unit
class TestQueryInlineFailure:
    async def test_http_error_raises_inline_fetch_error(self):
        with patch(
            "chuanyi.modes.inline.querier.httpx.AsyncClient",
            side_effect=httpx.ConnectError("conn refused"),
        ):
            with pytest.raises(InlineFetchError, match="conn refused"):
                await query_inline(
                    _tool(),
                    args={},
                    user_context={},
                    trace_id=None,
                )

    async def test_http_error_with_link_fallback(self):
        with patch(
            "chuanyi.modes.inline.querier.httpx.AsyncClient",
            side_effect=httpx.ConnectError("down"),
        ):
            action = await query_inline(
                _tool(inline_fallback="link", link_template="/x"),
                args={},
                user_context={},
                trace_id=None,
            )
            # 降级为 LinkAction
            assert action.subtype == "link"


@pytest.mark.unit
class TestQueryInlineNonJson:
    async def test_text_response_falls_back_to_json_action(self):
        resp = _FakeResponse(json_data=None, text="plain text")
        with patch(
            "chuanyi.modes.inline.querier.httpx.AsyncClient",
            return_value=_FakeClient(resp),
        ):
            action = await query_inline(
                _tool(render="json"),
                args={},
                user_context={},
                trace_id=None,
            )
            assert action.subtype == "json"
