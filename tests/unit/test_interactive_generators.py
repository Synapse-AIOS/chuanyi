"""Interactive Action 生成器单元测试。"""

from __future__ import annotations

import pytest

from chuanyi.modes.interactive.generators import (
    _interp,
    generate_choice,
    generate_confirm,
    generate_input,
)
from chuanyi.schemas.tool import ToolMeta


def _tool(**overrides) -> ToolMeta:
    base = dict(
        operation_id="deleteOrder",
        method="DELETE",
        path="/orders/{id}",
        description="delete",
        semantic_mode="tool",
        toolset_name="ts",
        app_name="app",
        base_url="https://api.test",
        confirm_required=True,
    )
    base.update(overrides)
    return ToolMeta(**base)


@pytest.mark.unit
class TestInterp:
    def test_basic(self):
        assert _interp("hi {{name}}", {"name": "Bob"}) == "hi Bob"

    def test_missing_key_empty(self):
        assert _interp("a={{x}}", {}) == "a="

    def test_dot_path(self):
        assert _interp("{{user.email}}", {"user": {"email": "a@b"}}) == "a@b"


@pytest.mark.unit
class TestGenerateConfirm:
    def test_default_body(self):
        action = generate_confirm(_tool(title="删除订单"), {"id": "42"})
        assert action.subtype == "confirm"
        assert action.title == "删除订单"
        assert "删除订单" in action.body
        assert action.prompt_id.startswith("conf_")

    def test_custom_body_template(self):
        tool = _tool(
            executor_config={"confirm": {"body": "删除订单 {{id}} 吗？", "variant": "danger"}}
        )
        action = generate_confirm(tool, {"id": "42"})
        assert action.body == "删除订单 42 吗？"
        assert action.variant == "danger"

    def test_timeout_passed_through(self):
        tool = _tool(executor_config={"confirm": {"timeout_seconds": 60}})
        action = generate_confirm(tool, {})
        assert action.timeout_seconds == 60


@pytest.mark.unit
class TestGenerateChoice:
    def test_options_required(self):
        with pytest.raises(ValueError, match="choice-options"):
            generate_choice(_tool(choice_options=[]), {})

    def test_basic(self):
        tool = _tool(
            choice_options=[
                {"value": "move", "label": "移动"},
                {"value": "copy", "label": "复制"},
            ],
        )
        action = generate_choice(tool, {})
        assert action.subtype == "choice"
        assert len(action.options) == 2
        assert action.options[0].value == "move"


@pytest.mark.unit
class TestGenerateInput:
    def test_default(self):
        action = generate_input(_tool(title="备注"), {})
        assert action.subtype == "input"
        assert "备注" in action.body

    def test_with_validation(self):
        tool = _tool(
            executor_config={
                "input": {
                    "input_type": "number",
                    "required": True,
                    "validation": {"min": 1, "max": 100},
                }
            }
        )
        action = generate_input(tool, {})
        assert action.input_type == "number"
        assert action.required is True
        assert action.validation.min == 1
