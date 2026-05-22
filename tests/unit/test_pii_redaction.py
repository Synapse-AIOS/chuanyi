"""PII 脱敏测试。"""

from __future__ import annotations

import pytest

from chuanyi.observability.pii import redact, redact_dict


@pytest.mark.unit
class TestRedactModerate:
    def test_email(self):
        out = redact("联系 alice@example.com 即可", mode="moderate")
        assert "alice@example.com" not in out
        assert "@example.com" in out

    def test_phone_cn(self):
        out = redact("我的电话 13812345678", mode="moderate")
        assert "13812345678" not in out
        assert "138" in out and "5678" in out

    def test_id_cn(self):
        out = redact("身份证 110101199001011234", mode="moderate")
        assert "110101199001011234" not in out
        assert "110101" in out and "1234" in out

    def test_bank(self):
        out = redact("卡号 6222020200000001234", mode="moderate")
        assert "6222020200000001234" not in out

    def test_combination(self):
        out = redact(
            "Bob bob@x.io 13800001111 110101199001011234",
            mode="moderate",
        )
        assert "bob@x.io" not in out
        assert "13800001111" not in out
        assert "110101199001011234" not in out


@pytest.mark.unit
class TestRedactStrict:
    def test_email_full_mask(self):
        # 邮箱正则要求 TLD ≥ 2 字符（避免误伤普通文本中的 a.b 模式）
        assert redact("a@b.io", mode="strict") == "***@***"

    def test_phone_full_mask(self):
        out = redact("13812345678", mode="strict")
        assert "138" not in out


@pytest.mark.unit
class TestRedactNone:
    def test_no_change(self):
        s = "alice@example.com 13812345678"
        assert redact(s, mode="none") == s


@pytest.mark.unit
class TestRedactDict:
    def test_recursive(self):
        obj = {
            "user": {"email": "alice@example.io", "phone": "13812345678"},
            "items": [{"contact": "test@x.com"}, "regular text"],
        }
        out = redact_dict(obj, mode="moderate")
        assert out["user"]["email"] != "alice@example.io"
        assert "@example.io" in out["user"]["email"]
        assert out["items"][0]["contact"] != "test@x.com"
        # 非 PII 字符串保持
        assert out["items"][1] == "regular text"

    def test_non_str_passthrough(self):
        assert redact_dict(42, mode="moderate") == 42
        assert redact_dict(None, mode="moderate") is None
        assert redact_dict(True, mode="moderate") is True


@pytest.mark.unit
class TestExtraPatterns:
    def test_custom_pattern(self):
        out = redact(
            "secret abc-12345 here",
            mode="moderate",
            extra_patterns=[r"abc-\d+"],
        )
        assert "abc-12345" not in out
        assert "***" in out

    def test_invalid_pattern_skipped(self):
        # 不抛错
        out = redact(
            "test",
            mode="moderate",
            extra_patterns=[r"["],  # 不合法
        )
        assert out == "test"
