"""URL 模板渲染单元测试（按 v4/03-Tool协议.md §4 验收）。

覆盖：
- {paramName} 简单替换
- {querystring} 自动展开
- {path} / {base_url}
- 未提供参数不出现在 URL 中
- URL encode
- 安全：禁止 ${ENV}
- 数组 / bool 处理
"""

from __future__ import annotations

import pytest

from chuanyi.registry.url_template import UrlTemplateError, render_url_template


@pytest.mark.unit
class TestSimpleReplacement:
    def test_single_param(self):
        url = render_url_template(
            "/users/{user_id}",
            {"user_id": "zhangsan"},
            base_url="https://api.com",
        )
        assert url == "https://api.com/users/zhangsan"

    def test_multiple_params(self):
        url = render_url_template(
            "/business/search?db={db_id}&gender={gender}",
            {"db_id": "brain", "gender": "M"},
            base_url="https://company.com",
        )
        assert url == "https://company.com/business/search?db=brain&gender=M"

    def test_url_encode(self):
        url = render_url_template(
            "/search?q={query}",
            {"query": "hello world & 你好"},
            base_url="https://api.com",
        )
        assert "hello%20world%20%26%20%E4%BD%A0%E5%A5%BD" in url

    def test_missing_param_becomes_empty(self):
        """LLM 没提供的参数不出现（v4 §4 约束）。"""
        url = render_url_template(
            "/search?gender={gender}&age={age_min}",
            {"gender": "M"},
            base_url="https://api.com",
        )
        # age_min 没提供 → 空字符串
        assert url == "https://api.com/search?gender=M&age="

    def test_none_value_becomes_empty(self):
        url = render_url_template(
            "/x?a={a}",
            {"a": None},
            base_url="https://api.com",
        )
        assert url == "https://api.com/x?a="


@pytest.mark.unit
class TestQuerystring:
    def test_querystring_auto_expansion(self):
        url = render_url_template(
            "/business/search?{querystring}",
            {"db_id": "brain", "gender": "M", "age_min": 50},
            base_url="https://api.com",
        )
        # 顺序按 dict insertion order
        assert url.startswith("https://api.com/business/search?")
        assert "db_id=brain" in url
        assert "gender=M" in url
        assert "age_min=50" in url

    def test_querystring_skips_explicit_params(self):
        """模板中显式出现的参数不会重复在 querystring 中。"""
        url = render_url_template(
            "/u/{user_id}/orders?{querystring}",
            {"user_id": "zhangsan", "status": "paid"},
            base_url="https://api.com",
        )
        assert url == "https://api.com/u/zhangsan/orders?status=paid"

    def test_querystring_array_value(self):
        url = render_url_template(
            "/x?{querystring}",
            {"tags": ["a", "b", "c"]},
            base_url="https://api.com",
        )
        # 重复 key
        assert url.count("tags=") == 3

    def test_querystring_bool(self):
        url = render_url_template(
            "/x?{querystring}",
            {"active": True, "deleted": False},
            base_url="https://api.com",
        )
        assert "active=true" in url
        assert "deleted=false" in url

    def test_querystring_skips_none(self):
        url = render_url_template(
            "/x?{querystring}",
            {"a": "1", "b": None, "c": "3"},
            base_url="https://api.com",
        )
        assert "b=" not in url
        assert "a=1" in url and "c=3" in url


@pytest.mark.unit
class TestSecurity:
    def test_env_var_reference_rejected(self):
        with pytest.raises(UrlTemplateError, match="环境变量"):
            render_url_template(
                "/x?token=${SECRET_TOKEN}",
                {},
                base_url="https://api.com",
            )

    def test_empty_template_rejected(self):
        with pytest.raises(UrlTemplateError):
            render_url_template("", {}, base_url="https://api.com")


@pytest.mark.unit
class TestBaseUrl:
    def test_absolute_url_template_no_base_concat(self):
        url = render_url_template(
            "https://other.com/api?{querystring}",
            {"x": "y"},
            base_url="https://api.com",
        )
        assert url == "https://other.com/api?x=y"

    def test_relative_template_concat_base(self):
        url = render_url_template(
            "/api/v1/users",
            {},
            base_url="https://api.com",
        )
        assert url == "https://api.com/api/v1/users"

    def test_relative_template_no_double_slash(self):
        url = render_url_template(
            "/api",
            {},
            base_url="https://api.com/",  # 末尾带 /
        )
        assert url == "https://api.com/api"


@pytest.mark.unit
class TestPlaceholders:
    def test_base_url_placeholder(self):
        url = render_url_template(
            "{base_url}/api?{querystring}",
            {"x": "1"},
            base_url="https://api.com",
        )
        assert url == "https://api.com/api?x=1"

    def test_path_placeholder(self):
        url = render_url_template(
            "{base_url}{path}",
            {},
            base_url="https://api.com",
            path="/v1/users",
        )
        assert url == "https://api.com/v1/users"
