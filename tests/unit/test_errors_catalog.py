"""错误码表测试。"""

from __future__ import annotations

import pytest

from chuanyi.errors import (
    ALL_ERRORS,
    INTERNAL_ERROR,
    explain,
    get,
)


@pytest.mark.unit
class TestCatalog:
    def test_all_codes_unique(self):
        codes = [e.code for e in ALL_ERRORS.values()]
        assert len(codes) == len(set(codes))

    def test_every_entry_has_next_step(self):
        for entry in ALL_ERRORS.values():
            assert entry.next_step.strip(), f"{entry.code} 缺 next_step"

    def test_every_entry_has_message(self):
        for entry in ALL_ERRORS.values():
            assert entry.message.strip(), f"{entry.code} 缺 message"


@pytest.mark.unit
class TestGet:
    def test_known_code(self):
        e = get("tool_not_found")
        assert e.code == "tool_not_found"

    def test_unknown_code_returns_internal(self):
        assert get("nope_xxx") is INTERNAL_ERROR


@pytest.mark.unit
class TestExplain:
    def test_basic(self):
        d = explain("inline_fetch_error")
        assert d["code"] == "inline_fetch_error"
        assert "外部 API" in d["message"]
        assert d["next_step"]

    def test_with_detail(self):
        d = explain("tool_not_found", detail="searchOrders")
        assert "searchOrders" in d["message"]

    def test_unknown_falls_back_to_internal(self):
        d = explain("nonexistent_code")
        assert d["code"] == "internal_error"
