"""DEPRECATED v0.3：mock_server 已废弃。

LittleMart Demo 是更完整的替代：
  cd demos/littlemart
  python -m littlemart.app

文件保留为空 stub（防止误 import 崩），下个 minor 版可彻底删。
"""

from __future__ import annotations


def run(*args, **kwargs) -> None:
    raise RuntimeError(
        "chuanyi.devtools.mock_server 已 deprecated（v0.3）。"
        "请用 LittleMart Demo：cd demos/littlemart && python -m littlemart.app"
    )


def create_mock_app(*args, **kwargs):
    raise RuntimeError(
        "create_mock_app 已 deprecated（v0.3）。"
        "测试解析请用 chuanyi.devtools.sample_openapi.SAMPLE_OPENAPI_YAML（仍保留）。"
    )
