"""OpenAPI 解析器单元测试。

按 v4/10-详细开发计划.md Sprint 1.1 验收：覆盖率 80%+。
"""

from __future__ import annotations

import textwrap

import pytest

from chuanyi.registry.openapi_parser import parse_openapi


def _spec(extra_paths: dict = None, info: dict = None) -> str:
    """构造一个 OpenAPI YAML 字符串。"""
    info_section = info or {"title": "Test API", "version": "1.0.0"}
    paths = extra_paths or {}
    import yaml as _yaml

    spec = {
        "openapi": "3.0.0",
        "info": info_section,
        "servers": [{"url": "https://api.test.com"}],
        "paths": paths,
    }
    return _yaml.safe_dump(spec)


COMMON_KWARGS = {
    "toolset_name": "test-toolset",
    "app_name": "test-app",
    "base_url": "https://api.test.com",
}


@pytest.mark.unit
class TestBasicParsing:
    def test_minimal_valid_spec(self):
        spec = _spec()
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert not result.has_errors()
        assert result.info["title"] == "Test API"
        assert result.info["version"] == "1.0.0"
        assert result.servers == ["https://api.test.com"]
        assert result.tools == []

    def test_invalid_yaml(self):
        result = parse_openapi("{{{ not valid yaml", **COMMON_KWARGS)
        assert result.has_errors()
        assert "YAML" in result.errors[0].message or "JSON" in result.errors[0].message

    def test_missing_openapi_version(self):
        result = parse_openapi('info:\n  title: x', **COMMON_KWARGS)
        assert result.has_errors()
        assert "OpenAPI" in result.errors[0].message

    def test_swagger_2_rejected(self):
        result = parse_openapi('swagger: "2.0"\ninfo:\n  title: x', **COMMON_KWARGS)
        assert result.has_errors()


@pytest.mark.unit
class TestModeAutoDetection:
    def test_get_default_link(self):
        spec = _spec({
            "/api/users": {
                "get": {"operationId": "listUsers", "summary": "list"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 1
        assert result.tools[0].semantic_mode == "link"

    def test_get_stats_path_inline(self):
        spec = _spec({
            "/api/stats/by-category": {
                "get": {"operationId": "categoryStats", "summary": "stats"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].semantic_mode == "inline"

    def test_get_aggregate_path_inline(self):
        spec = _spec({
            "/api/aggregate/users": {
                "get": {"operationId": "aggUsers", "summary": "agg"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].semantic_mode == "inline"

    def test_post_default_link(self):
        spec = _spec({
            "/api/users": {
                "post": {"operationId": "createUser", "summary": "create"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].semantic_mode == "link"

    def test_post_export_path_tool(self):
        spec = _spec({
            "/api/export/csv": {
                "post": {"operationId": "exportCsv", "summary": "export"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].semantic_mode == "tool"

    def test_delete_hidden(self):
        spec = _spec({
            "/api/users/{id}": {
                "delete": {"operationId": "deleteUser", "summary": "delete"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 0  # 默认隐藏
        assert any("DELETE" in w.message for w in result.warnings)

    def test_delete_allowed_when_explicit(self):
        spec = _spec({
            "/api/users/{id}": {
                "delete": {
                    "operationId": "deleteUser",
                    "summary": "delete",
                    "x-chuanyi-allow-delete": True,
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS, allow_delete=False)
        assert len(result.tools) == 1
        assert result.tools[0].method == "DELETE"


@pytest.mark.unit
class TestExtensionFields:
    def test_explicit_mode(self):
        spec = _spec({
            "/api/x": {
                "get": {
                    "operationId": "x",
                    "summary": "x",
                    "x-chuanyi-mode": "tool",
                    "x-chuanyi-executor": "http_proxy",
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].semantic_mode == "tool"
        assert result.tools[0].executor == "http_proxy"

    def test_invalid_mode_falls_back(self):
        spec = _spec({
            "/api/x": {
                "get": {
                    "operationId": "x",
                    "summary": "x",
                    "x-chuanyi-mode": "bogus",
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        # 回退自动判定
        assert result.tools[0].semantic_mode == "link"
        assert any("未知 x-chuanyi-mode" in w.message for w in result.warnings)

    def test_link_template(self):
        spec = _spec({
            "/api/x": {
                "get": {
                    "operationId": "x",
                    "summary": "x",
                    "x-chuanyi-link-template": "/x?{querystring}",
                    "x-chuanyi-title": "查看 x",
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].link_template == "/x?{querystring}"
        assert result.tools[0].title == "查看 x"

    def test_inline_chart_mapping(self):
        spec = _spec({
            "/api/stats": {
                "get": {
                    "operationId": "stats",
                    "summary": "stats",
                    "x-chuanyi-mode": "inline",
                    "x-chuanyi-render": "chart",
                    "x-chuanyi-chart-type": "pie",
                    "x-chuanyi-chart-mapping": {"series": "$.data"},
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        tool = result.tools[0]
        assert tool.render == "chart"
        assert tool.chart_type == "pie"
        assert tool.chart_mapping == {"series": "$.data"}

    def test_cre_enabled(self):
        spec = _spec({
            "/api/x": {
                "get": {
                    "operationId": "x",
                    "summary": "x",
                    "x-chuanyi-mode": "inline",
                    "x-chuanyi-cre": True,
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].cre_enabled is True

    def test_cre_default_from_info(self):
        spec = _spec(
            extra_paths={
                "/api/x": {"get": {"operationId": "x", "summary": "x"}}
            },
            info={
                "title": "T",
                "version": "1",
                "x-chuanyi-cre-default": True,
            },
        )
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert result.tools[0].cre_enabled is True

    def test_ignore_field(self):
        spec = _spec({
            "/api/x": {
                "get": {
                    "operationId": "x",
                    "summary": "x",
                    "x-chuanyi-ignore": True,
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 0


@pytest.mark.unit
class TestPathFiltering:
    def test_admin_path_hidden_by_default(self):
        spec = _spec({
            "/api/admin/health": {
                "get": {"operationId": "adminHealth", "summary": "admin"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 0

    def test_internal_path_hidden_by_default(self):
        spec = _spec({
            "/api/internal/debug": {
                "get": {"operationId": "internalDebug", "summary": "debug"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 0

    def test_admin_path_with_explicit_mode_kept(self):
        spec = _spec({
            "/api/admin/health": {
                "get": {
                    "operationId": "adminHealth",
                    "summary": "admin",
                    "x-chuanyi-mode": "link",
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 1


@pytest.mark.unit
class TestWarnings:
    def test_missing_operation_id_auto_generated(self):
        spec = _spec({
            "/api/users": {
                "get": {"summary": "list"}
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert len(result.tools) == 1
        assert result.tools[0].operation_id == "get_api_users"
        assert any("operationId" in w.message for w in result.warnings)

    def test_missing_description_warning(self):
        spec = _spec({
            "/api/users": {
                "get": {"operationId": "x"}  # 既无 summary 也无 description
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        assert any("description" in w.message for w in result.warnings)


@pytest.mark.unit
class TestParameters:
    def test_query_parameter_parsed(self):
        spec = _spec({
            "/api/x": {
                "get": {
                    "operationId": "x",
                    "summary": "x",
                    "parameters": [
                        {
                            "name": "db_id",
                            "in": "query",
                            "required": True,
                            "schema": {"type": "string"},
                        },
                        {
                            "name": "gender",
                            "in": "query",
                            "schema": {"type": "string", "enum": ["M", "F"]},
                        },
                    ],
                }
            }
        })
        result = parse_openapi(spec, **COMMON_KWARGS)
        tool = result.tools[0]
        assert len(tool.parameters) == 2
        assert tool.parameters[0].name == "db_id"
        assert tool.parameters[0].required is True
        assert tool.parameters[1].schema_["enum"] == ["M", "F"]


@pytest.mark.unit
class TestRealWorldFixture:
    """模拟一个真实的 OpenAPI 文档（业务系统简化版）。"""

    SPEC = textwrap.dedent("""
        openapi: 3.0.0
        info:
          title: 业务系统
          version: 1.0.0
          x-chuanyi-version: v2
          x-chuanyi-toolset-name: business-api
        servers:
          - url: https://api.company.com
        paths:
          /api/business/dbs:
            get:
              operationId: listCategories
              summary: 列出业务库
              x-chuanyi-mode: link
              x-chuanyi-link-template: "/business/dbs"
              x-chuanyi-title: "查看数据库列表"
          /api/business/search:
            get:
              operationId: searchOrders
              summary: 搜索业务记录
              parameters:
                - name: db_id
                  in: query
                  required: true
                  schema: {type: string}
                - name: gender
                  in: query
                  schema:
                    type: string
                    enum: [M, F]
              x-chuanyi-mode: link
              x-chuanyi-link-template: "/business/search?{querystring}"
          /api/business/stats/by-category:
            get:
              operationId: getCategoryStats
              summary: 性别分布
              x-chuanyi-mode: inline
              x-chuanyi-render: chart
              x-chuanyi-chart-type: pie
          /api/business/series/{id}:
            delete:
              operationId: deleteSeries
              summary: 删除序列
        """)

    def test_parses_realistic_spec(self):
        result = parse_openapi(self.SPEC, **COMMON_KWARGS)
        assert not result.has_errors()
        # 3 个工具被导入（DELETE 默认隐藏）
        assert len(result.tools) == 3
        ops = {t.operation_id for t in result.tools}
        assert ops == {"listCategories", "searchOrders", "getCategoryStats"}

        # 验证模式
        modes = {t.operation_id: t.semantic_mode for t in result.tools}
        assert modes["listCategories"] == "link"
        assert modes["searchOrders"] == "link"
        assert modes["getCategoryStats"] == "inline"

        # 验证 toolset_name 用了 info.x-chuanyi-toolset-name
        assert result.info["toolset_name"] == "business-api"
