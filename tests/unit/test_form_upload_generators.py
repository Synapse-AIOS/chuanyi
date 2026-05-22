"""Form / FileUpload 生成器测试。"""

from __future__ import annotations

import pytest

from chuanyi.modes.interactive.generators import (
    generate_file_upload,
    generate_form,
)
from chuanyi.schemas.tool import ToolMeta


def _tool(**overrides) -> ToolMeta:
    base = dict(
        operation_id="createCustomer",
        method="POST",
        path="/customers",
        description="创建客户",
        semantic_mode="tool",
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
    )
    base.update(overrides)
    return ToolMeta(**base)


@pytest.mark.unit
class TestGenerateForm:
    def test_no_fields_raises(self):
        with pytest.raises(ValueError, match="form-fields"):
            generate_form(_tool(), {})

    def test_basic(self):
        tool = _tool(
            form_fields=[
                {"name": "name", "label": "姓名", "type": "text", "required": True},
                {
                    "name": "level",
                    "label": "等级",
                    "type": "select",
                    "options": [{"value": "vip", "label": "VIP"}, {"value": "normal", "label": "普通"}],
                },
                {
                    "name": "age",
                    "label": "年龄",
                    "type": "number",
                    "validation": {"min": 0, "max": 150},
                },
            ],
        )
        action = generate_form(tool, {})
        assert action.subtype == "form"
        assert len(action.fields) == 3
        assert action.fields[0].required is True
        assert action.fields[1].options[0].value == "vip"
        assert action.fields[2].validation.max == 150

    def test_layout_default_vertical(self):
        action = generate_form(
            _tool(form_fields=[{"name": "x", "label": "X", "type": "text"}]),
            {},
        )
        assert action.layout == "vertical"

    def test_custom_submit_label(self):
        tool = _tool(
            form_fields=[{"name": "x", "label": "X", "type": "text"}],
            executor_config={"form": {"submit_label": "保存", "layout": "horizontal"}},
        )
        action = generate_form(tool, {})
        assert action.submit_label == "保存"
        assert action.layout == "horizontal"


@pytest.mark.unit
class TestGenerateFileUpload:
    def test_default_url_from_base_path(self):
        action = generate_file_upload(_tool(path="/upload"), {})
        assert action.subtype == "file_upload"
        assert action.upload_url == "https://api.test/upload"

    def test_explicit_upload_url(self):
        tool = _tool(
            upload_config={
                "upload_url": "https://files.x/upload",
                "accept": ".csv,.xlsx",
                "multiple": True,
                "max_size_bytes": 5 * 1024 * 1024,
                "max_files": 3,
            },
        )
        action = generate_file_upload(tool, {})
        assert action.upload_url == "https://files.x/upload"
        assert action.accept == ".csv,.xlsx"
        assert action.multiple is True
        assert action.max_size_bytes == 5 * 1024 * 1024
        assert action.max_files == 3

    def test_url_interpolation(self):
        tool = _tool(
            upload_config={"upload_url": "https://api.test/users/{{user_id}}/files"},
        )
        action = generate_file_upload(tool, {"user_id": "42"})
        assert action.upload_url == "https://api.test/users/42/files"

    def test_method_default_post(self):
        action = generate_file_upload(_tool(), {})
        assert action.upload_method == "POST"
