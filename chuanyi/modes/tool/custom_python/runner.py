"""自定义 Python 子进程入口（Sprint 3.2.D）。

被 manager.py 通过 subprocess 调用。

约定：
- stdin 收到一行 JSON：{"script": "...", "ctx": {...}, "args": {...}}
- 调用脚本里的 chuanyi_run(ctx, args) 函数
- stdout 输出 JSON：{"ok": true, "action": {...}, "logs": [...]}
- 异常 → {"ok": false, "error_code": "...", "error_message": "..."}
"""

from __future__ import annotations

import json
import sys
import traceback
from types import SimpleNamespace
from typing import Any


def main() -> None:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError as exc:
        _emit_error("bad_input", f"stdin not valid JSON: {exc}")
        return

    script_text = payload.get("script") or ""
    ctx_data = payload.get("ctx") or {}
    args = payload.get("args") or {}

    if not script_text.strip():
        _emit_error("empty_script", "script is empty")
        return

    # 构造 ctx —— 给脚本一个 SimpleNamespace 风格对象
    logs: list[str] = []

    def _log(*parts: Any) -> None:
        logs.append(" ".join(str(p) for p in parts))

    ctx = SimpleNamespace(
        tool=ctx_data.get("tool", {}),
        args=args,
        user_context=ctx_data.get("user_context", {}),
        trace_id=ctx_data.get("trace_id"),
        session_id=ctx_data.get("session_id"),
        log=_log,
        # 简化版：脚本要 HTTP 自己写 import httpx；后续可注入受限 client
    )

    namespace: dict[str, Any] = {"__name__": "__chuanyi_script__"}
    try:
        exec(compile(script_text, "<chuanyi_script>", "exec"), namespace)
    except Exception as exc:  # noqa: BLE001
        _emit_error(
            "script_compile_failed",
            f"{type(exc).__name__}: {exc}",
            traceback.format_exc(),
            logs,
        )
        return

    func = namespace.get("chuanyi_run")
    if not callable(func):
        _emit_error(
            "missing_chuanyi_run",
            "脚本必须定义 def chuanyi_run(ctx, args): ...",
            None,
            logs,
        )
        return

    try:
        result = func(ctx, args)
    except Exception as exc:  # noqa: BLE001
        _emit_error(
            "script_runtime_error",
            f"{type(exc).__name__}: {exc}",
            traceback.format_exc(),
            logs,
        )
        return

    # 脚本可以返回 dict（直接当 Action 数据）或一个 ChuanYi Action 实例（已 .dict）
    if hasattr(result, "model_dump"):
        action_payload = result.model_dump(mode="json", exclude_none=True)
    elif isinstance(result, dict):
        action_payload = result
    else:
        action_payload = {"value": str(result)}

    _emit({
        "ok": True,
        "action": action_payload,
        "logs": logs,
    })


def _emit(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, default=str))
    sys.stdout.flush()


def _emit_error(
    code: str,
    message: str,
    tb: str | None = None,
    logs: list[str] | None = None,
) -> None:
    _emit({
        "ok": False,
        "error_code": code,
        "error_message": message,
        "traceback": tb,
        "logs": logs or [],
    })


if __name__ == "__main__":
    main()
