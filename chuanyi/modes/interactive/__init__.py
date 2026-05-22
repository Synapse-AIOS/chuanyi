"""Interactive Action 生成器层。

按 docs/v4/02-Action协议.md §5 实现。

Phase 4.1: Confirm / Choice / Input（generators.py）
Phase 4.2: Form / FileUpload + LangGraph interrupt resume 流
"""

from chuanyi.modes.interactive.generators import (
    generate_choice,
    generate_confirm,
    generate_file_upload,
    generate_form,
    generate_input,
)

__all__ = [
    "generate_choice",
    "generate_confirm",
    "generate_file_upload",
    "generate_form",
    "generate_input",
]
