"""自定义 Python 执行器 manager（Sprint 3.2.D）。

按 docs/v4/05-Python扩展.md §3.3 / §4 实现。

full_open 模式：
- 通过 asyncio.create_subprocess_exec 起 runner.py
- stdin 喂 {script, ctx, args} JSON
- 等待 timeout 内退出
- 解析 stdout 拿 Action / error
- 超时 → kill 进程 → ToolExecutionError

⚠️ full_open 不沙箱 —— 依赖客户脚本受信。生产应：
- 限制能上传脚本的权限（只在 admin console）
- 配合 Linux user 隔离 / cgroup（Phase 6）
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

from chuanyi.modes.tool.base import (
    ExecutionContext,
    Executor,
    ToolExecutionError,
)
from chuanyi.observability import get_logger
from chuanyi.schemas.action import (
    Action,
    JsonAction,
    ReceiptAction,
)

logger = get_logger(__name__)


# 默认脚本目录（可通过 settings 覆盖）
DEFAULT_SCRIPTS_DIR = Path("/var/lib/chuanyi/scripts")


class CustomPythonExecutor(Executor):
    """自定义 Python 执行器（full_open 模式）。

    tool.executor_config:
        {
          "script_path": "/path/to/script.py"  # 绝对路径，或相对 scripts_dir
          "script_inline": "..."               # 直接内联脚本（调试用）
          "timeout": 30                        # 秒，覆盖 tool.timeout_seconds
        }
    """

    name = "custom_python"

    def __init__(self, *, scripts_dir: Path | None = None) -> None:
        self._scripts_dir = scripts_dir or DEFAULT_SCRIPTS_DIR

    async def run(self, ctx: ExecutionContext) -> Action:
        cfg = ctx.tool.executor_config or {}
        script_text = await self._load_script(cfg)
        timeout = int(cfg.get("timeout") or ctx.tool.timeout_seconds or 30)

        payload = {
            "script": script_text,
            "args": ctx.args,
            "ctx": {
                "tool": {
                    "operation_id": ctx.tool.operation_id,
                    "title": ctx.tool.title,
                    "app_name": ctx.tool.app_name,
                    "base_url": ctx.tool.base_url,
                },
                "user_context": ctx.user_context,
                "trace_id": ctx.trace_id,
                "session_id": ctx.session_id,
            },
        }

        try:
            result = await self._run_subprocess(payload, timeout=timeout)
        except asyncio.TimeoutError as exc:
            raise ToolExecutionError(
                f"自定义脚本超时（{timeout}s）：{ctx.tool.operation_id}",
                code="custom_python_timeout",
            ) from exc
        except Exception as exc:  # noqa: BLE001
            raise ToolExecutionError(
                f"自定义脚本执行失败：{exc}",
                code="custom_python_failed",
            ) from exc

        if not result.get("ok"):
            raise ToolExecutionError(
                str(result.get("error_message") or "脚本错误"),
                code=str(result.get("error_code") or "custom_python_error"),
            )

        action_data = result.get("action") or {}
        return self._coerce_action(action_data, ctx)

    # ------------------------------------------------------------------------

    async def _load_script(self, cfg: dict[str, Any]) -> str:
        if cfg.get("script_inline"):
            return str(cfg["script_inline"])
        path = cfg.get("script_path")
        if not path:
            raise ToolExecutionError(
                "executor_config.script_path 或 script_inline 必填",
                code="custom_python_no_script",
            )
        p = Path(path)
        if not p.is_absolute():
            p = self._scripts_dir / p
        try:
            return p.read_text(encoding="utf-8")
        except FileNotFoundError as exc:
            raise ToolExecutionError(
                f"脚本不存在：{p}", code="custom_python_no_script"
            ) from exc

    async def _run_subprocess(
        self, payload: dict[str, Any], *, timeout: int
    ) -> dict[str, Any]:
        runner = Path(__file__).parent / "runner.py"
        env = os.environ.copy()
        # 不带敏感凭据进子进程（业务凭据走 ctx.user_context）
        for k in list(env.keys()):
            if k.startswith("CHUANYI_") and "SECRET" in k:
                env.pop(k, None)

        proc = await asyncio.create_subprocess_exec(
            sys.executable,
            str(runner),
            stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=env,
        )
        try:
            stdout, stderr = await asyncio.wait_for(
                proc.communicate(input=json.dumps(payload).encode("utf-8")),
                timeout=timeout,
            )
        except asyncio.TimeoutError:
            proc.kill()
            await proc.wait()
            raise

        if not stdout:
            stderr_text = stderr.decode("utf-8", "replace") if stderr else ""
            raise RuntimeError(f"runner 无 stdout（returncode={proc.returncode}）: {stderr_text[:500]}")

        try:
            return json.loads(stdout.decode("utf-8", "replace"))
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"runner stdout 不是 JSON: {stdout[:300]!r}") from exc

    @staticmethod
    def _coerce_action(action_data: dict[str, Any], ctx: ExecutionContext) -> Action:
        """脚本返回的 dict → 标准 Action（按 type/subtype 分发）。"""
        if not isinstance(action_data, dict):
            return JsonAction(
                id=ExecutionContext.gen_action_id(),
                title=None,
                content=action_data,
                trace_id=ctx.trace_id,
            )

        # 已经是 Pydantic dump 的 Action
        atype = action_data.get("type")
        if atype:
            from chuanyi.schemas.action import (
                CardAction,
                ChartAction,
                CodeAction,
                JsonAction as _Json,
                LinkAction,
                ReceiptAction as _Receipt,
                TableAction,
                TextAction,
            )

            sub = action_data.get("subtype")
            type_map = {
                ("render", "chart"): ChartAction,
                ("render", "table"): TableAction,
                ("render", "card"): CardAction,
                ("render", "text"): TextAction,
                ("render", "code"): CodeAction,
                ("render", "json"): _Json,
                ("workflow", "receipt"): _Receipt,
                ("navigation", "link"): LinkAction,
            }
            cls = type_map.get((atype, sub))
            if cls is not None:
                try:
                    return cls.model_validate(action_data)  # type: ignore[no-any-return]
                except Exception as exc:  # noqa: BLE001
                    logger.warning(
                        "custom_python_action_validation_failed",
                        error=str(exc),
                    )

        # 兜底：脚本只返回了业务字段 → 包成 ReceiptAction（写类）或 JsonAction（读类）
        if action_data.get("status") in ("success", "partial_success", "failed"):
            return ReceiptAction(
                id=ExecutionContext.gen_action_id(),
                title=action_data.get("title"),
                status=action_data["status"],
                summary=str(action_data.get("summary") or "脚本执行完成"),
                trace_id=ctx.trace_id,
            )
        return JsonAction(
            id=ExecutionContext.gen_action_id(),
            title=action_data.get("title"),
            content=action_data,
            collapsible=True,
            trace_id=ctx.trace_id,
        )


__all__ = ["CustomPythonExecutor", "DEFAULT_SCRIPTS_DIR"]
