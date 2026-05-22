"""自定义 Python 执行器。

Phase 3.2: full_open 模式（subprocess + timeout）—— manager.py
Phase 6: light_restrict（AST + cgroup）
Phase 7+: strict_sandbox（DifySandbox）

详见 docs/v4/05-Python扩展.md
"""

from chuanyi.modes.tool.custom_python.manager import (
    CustomPythonExecutor,
    DEFAULT_SCRIPTS_DIR,
)

__all__ = ["CustomPythonExecutor", "DEFAULT_SCRIPTS_DIR"]
