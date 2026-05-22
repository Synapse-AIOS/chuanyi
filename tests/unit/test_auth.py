"""认证 Header 构造测试。"""

from __future__ import annotations

import os

import pytest

from chuanyi.registry.auth import build_auth_headers


@pytest.mark.unit
class TestBearer:
    def test_bearer_from_env(self, monkeypatch):
        monkeypatch.setenv("MY_TOKEN", "secret-123")
        headers = build_auth_headers({"type": "bearer", "token_env": "MY_TOKEN"})
        assert headers == {"Authorization": "Bearer secret-123"}

    def test_bearer_env_missing(self, monkeypatch):
        monkeypatch.delenv("MISSING_TOKEN", raising=False)
        headers = build_auth_headers({"type": "bearer", "token_env": "MISSING_TOKEN"})
        assert headers == {}

    def test_bearer_dollar_brace_reference(self, monkeypatch):
        monkeypatch.setenv("MY_TOKEN", "abc")
        headers = build_auth_headers({"type": "bearer", "token": "${MY_TOKEN}"})
        assert headers == {"Authorization": "Bearer abc"}


@pytest.mark.unit
class TestApiKey:
    def test_api_key_in_header(self, monkeypatch):
        monkeypatch.setenv("API_KEY", "sk-xxx")
        headers = build_auth_headers({
            "type": "api_key",
            "in": "header",
            "name": "X-Custom-Key",
            "value_env": "API_KEY",
        })
        assert headers == {"X-Custom-Key": "sk-xxx"}

    def test_api_key_in_query_returns_empty(self, monkeypatch):
        """query 类型由 url_template 处理，auth 不返回 header。"""
        monkeypatch.setenv("API_KEY", "sk-xxx")
        headers = build_auth_headers({
            "type": "api_key",
            "in": "query",
            "name": "api_key",
            "value_env": "API_KEY",
        })
        assert headers == {}


@pytest.mark.unit
class TestBasic:
    def test_basic_auth(self, monkeypatch):
        monkeypatch.setenv("PWD", "secret")
        headers = build_auth_headers({
            "type": "basic",
            "username": "admin",
            "password_env": "PWD",
        })
        assert "Authorization" in headers
        assert headers["Authorization"].startswith("Basic ")


@pytest.mark.unit
class TestEdgeCases:
    def test_empty_config(self):
        assert build_auth_headers({}) == {}

    def test_none_type(self):
        assert build_auth_headers({"type": "none"}) == {}

    def test_unknown_type(self):
        assert build_auth_headers({"type": "weird-auth"}) == {}
