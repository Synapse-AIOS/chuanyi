"""chain 执行器 —— 多 API 串联 + 变量传递。

按 docs/v4/05-Python扩展.md §3.2 实现。

executor_config 形态（OpenAPI 中 x-chuanyi-executor-config）：
    {
      "steps": [
        {
          "name": "fetch_user",
          "method": "GET",
          "url": "{base_url}/users/{user_id}",
          "extract": {"user_email": "$.email"}
        },
        {
          "name": "send_notification",
          "method": "POST",
          "url": "{base_url}/notify",
          "body": {"to": "{{user_email}}", "msg": "{{message}}"}
        }
      ],
      "show_plan": true,
      "show_progress": true,
      "on_complete": {
        "summary_template": "已通知 {{user_email}}"
      }
    }

Sprint 3.1: 实现核心串联 + extract + 简单插值。show_plan/progress/on_complete 字段先识别但渲染留到 Phase 4 接 Plan/Progress/Receipt 真实组件后再补。
"""

from __future__ import annotations

import re
from typing import Any

import httpx
from jsonpath_ng.ext import parse as _parse_jsonpath

from chuanyi.modes.tool.base import (
    ExecutionContext,
    Executor,
    ToolExecutionError,
)
from chuanyi.modes.workflow.generators import build_progress
from chuanyi.observability import get_logger
from chuanyi.registry.auth import build_auth_headers
from chuanyi.registry.identity import inject_identity
from chuanyi.schemas.action import Action, ReceiptAction, ReceiptDetail

logger = get_logger(__name__)


# 占位符两套（v0.4.2 修复，之前只支持双花括号导致 {base_url} 永远不被替换）：
#   {{var_name}}  ← "运行时"插值，跨 step 用上一步 extract 出来的变量
#   {var_name}    ← "编译期"插值，从 args + base_url 等"开始就有"的 scope 替换
# 处理顺序：先编译期 {var}，再运行时 {{var}}（避免 {{}} 被当成 {} 误伤）
# ★ 重要：_COMPILE_RE 用 negative lookbehind/lookahead 跳过 {{...}} 里的内层 {var}，
#   否则 "/orders/{{order_id}}" 会被先匹配成 "/orders/{order_id_value}" 然后剩 {value}。
_INTERP_RE = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*\}\}")
_COMPILE_RE = re.compile(r"(?<!\{)\{([a-zA-Z_][a-zA-Z0-9_]*)\}(?!\})")


def _interp(value: Any, scope: dict[str, Any]) -> Any:
    """递归插值，支持 {{var}}（运行时）和 {var}（编译期），str / dict / list。

    缺变量时：
      - {{var}}：保留原样（可能是字面 mustache，或下一步会填）
      - {var}：保留原样并 logger.warning（编译期 scope 应该是齐的）
    """
    if isinstance(value, str):
        # 1) 编译期 {var}
        def _sub_compile(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in scope:
                logger.warning(
                    "chain_compile_var_missing",
                    var=key, template=value,
                )
                return match.group(0)
            v = scope[key]
            return str(v) if v is not None else ""

        out = _COMPILE_RE.sub(_sub_compile, value)

        # 2) 运行时 {{var}}
        def _sub_runtime(match: re.Match[str]) -> str:
            key = match.group(1)
            if key not in scope:
                logger.warning(
                    "chain_runtime_var_missing",
                    var=key, template=value,
                    hint="此变量应在前序 step 的 extract 里产生",
                )
                return match.group(0)
            v = scope[key]
            return str(v) if v is not None else ""

        return _INTERP_RE.sub(_sub_runtime, out)
    if isinstance(value, dict):
        return {k: _interp(v, scope) for k, v in value.items()}
    if isinstance(value, list):
        return [_interp(v, scope) for v in value]
    return value


def _extract(raw: Any, path: str) -> Any:
    """JSONPath 抽取（同 chart_mapping）。"""
    if not path:
        return None
    try:
        expr = _parse_jsonpath(path)
        matches = [m.value for m in expr.find(raw)]
    except Exception as exc:  # noqa: BLE001
        logger.warning("chain_extract_path_error", path=path, error=str(exc))
        return None
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]
    return matches


class ChainExecutor(Executor):
    """多步串联执行器。"""

    name = "chain"

    async def run(self, ctx: ExecutionContext) -> Action:
        cfg = (ctx.tool.executor_config or {})
        steps = cfg.get("steps") or []
        if not steps:
            raise ToolExecutionError(
                "chain 执行器需要 executor_config.steps", code="chain_no_steps"
            )

        # 初始 scope = LLM 给的 args + base_url
        scope: dict[str, Any] = {
            **ctx.args,
            "base_url": ctx.tool.base_url,
        }

        # auth headers 一次构造，所有 step 共用
        base_headers = build_auth_headers(ctx.tool.auth_config or {})
        inject_identity(base_headers, ctx.user_context, ctx.tool.identity_passthrough or {})

        details: list[ReceiptDetail] = []
        timeout = ctx.tool.timeout_seconds or 10
        # show_progress：用一个固定 action_id 让前端原地更新
        show_progress = bool(cfg.get("show_progress"))
        progress_action_id = f"progress_{ctx.tool.operation_id}_{int(__import__('time').time() * 1000)}" if show_progress else None

        client = ctx.http_client
        owns_client = client is None
        if owns_client:
            client = httpx.AsyncClient(timeout=timeout)
        try:
            for i, step in enumerate(steps):
                name = step.get("name") or f"step_{i + 1}"
                method = (step.get("method") or "GET").upper()
                url_tpl = step.get("url") or ""
                body_tpl = step.get("body")
                extract_map = step.get("extract") or {}

                url = _interp(url_tpl, scope)
                body = _interp(body_tpl, scope) if body_tpl else None

                # 进度回调（v4 §6：show_progress=True 时构造 ProgressAction）
                if ctx.emit_progress is not None:
                    try:
                        if show_progress and progress_action_id:
                            progress_action = build_progress(
                                current=i,
                                total=len(steps),
                                label=name,
                                message=f"步骤 {i + 1}/{len(steps)}：{name}",
                                status="running",
                                action_id=progress_action_id,
                                title=ctx.tool.title or ctx.tool.summary,
                                trace_id=ctx.trace_id,
                            )
                            await ctx.emit_progress(
                                progress_action.model_dump(mode="json", exclude_none=True),
                            )
                        else:
                            await ctx.emit_progress({
                                "step": name,
                                "index": i,
                                "total": len(steps),
                                "status": "running",
                            })
                    except Exception:  # noqa: BLE001
                        pass

                logger.info(
                    "chain_step_start",
                    chain=ctx.tool.operation_id,
                    step=name,
                    url=url,
                    trace_id=ctx.trace_id,
                )

                try:
                    resp = await client.request(  # type: ignore[union-attr]
                        method=method,
                        url=url,
                        headers=base_headers,
                        json=body,
                    )
                    resp.raise_for_status()
                    try:
                        raw = resp.json()
                    except ValueError:
                        raw = resp.text
                except httpx.HTTPError as exc:
                    details.append(
                        ReceiptDetail(step=name, status="error", message=str(exc))
                    )
                    raise ToolExecutionError(
                        f"chain step '{name}' 失败：{exc}", code="chain_step_failed"
                    ) from exc

                # 抽取变量
                for var_name, jsonpath in extract_map.items():
                    scope[var_name] = _extract(raw, jsonpath)

                details.append(
                    ReceiptDetail(step=name, status="ok", message=f"{method} {url} OK")
                )

                if ctx.emit_progress is not None:
                    try:
                        if show_progress and progress_action_id:
                            done_progress = build_progress(
                                current=i + 1,
                                total=len(steps),
                                label=name,
                                message=f"步骤 {i + 1}/{len(steps)} 完成",
                                status="running" if i + 1 < len(steps) else "completed",
                                action_id=progress_action_id,
                                title=ctx.tool.title or ctx.tool.summary,
                                trace_id=ctx.trace_id,
                            )
                            await ctx.emit_progress(
                                done_progress.model_dump(mode="json", exclude_none=True),
                            )
                        else:
                            await ctx.emit_progress({
                                "step": name,
                                "index": i,
                                "total": len(steps),
                                "status": "ok",
                            })
                    except Exception:  # noqa: BLE001
                        pass
        finally:
            if owns_client and client is not None:
                await client.aclose()

        # 构造 Receipt
        on_complete = cfg.get("on_complete") or {}
        summary_tpl = on_complete.get("summary_template") or f"完成 {len(steps)} 步"
        summary = _interp(summary_tpl, scope)

        return ReceiptAction(
            id=ExecutionContext.gen_action_id(),
            title=ctx.tool.title or ctx.tool.summary,
            status="success",
            summary=str(summary),
            details=details or None,
            trace_id=ctx.trace_id,
        )


__all__ = ["ChainExecutor"]
