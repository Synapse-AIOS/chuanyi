"""Tool Registry。

按 docs/v4/00-架构总览.md Layer 3 实现。

职责：
- 从 DB 加载所有 Tool 元数据到内存
- 提供按 app_name 查询接口
- 提供权限过滤（按 user_context、ignored、DELETE 等规则）
- 把内部 ToolMeta 转成给 LLM 看的 ToolPublic
- 支持 reload（启动 / OpenAPI 刷新后调用）

线程安全：用 asyncio.Lock 保护内存缓存。
"""

from __future__ import annotations

import asyncio
from collections import defaultdict
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from chuanyi.observability import get_logger
from chuanyi.schemas.tool import Parameter, ToolMeta, ToolPublic
from chuanyi.storage.models import App, Tool, Toolset

logger = get_logger(__name__)


class ToolRegistry:
    """全局 Tool 注册表（单例）。"""

    def __init__(self) -> None:
        # 按 app_name 索引：app_name -> [ToolMeta]
        self._tools_by_app: dict[str, list[ToolMeta]] = defaultdict(list)
        # 按 (app_name, operation_id) 索引：用于 mode_dispatcher 查找
        self._tool_index: dict[tuple[str, str], ToolMeta] = {}
        self._lock = asyncio.Lock()
        self._loaded = False

    # ========================================================================
    # 加载 / 刷新
    # ========================================================================

    async def load(self, session: AsyncSession) -> int:
        """从数据库全量加载所有工具到内存。

        v0.4.2：用 double-buffer 模式，避免 reload 期间并发 chat 拿到空索引。
        老实现是先 clear 再 rebuild —— clear 与 rebuild 之间的 get() 会读到空 dict，
        新一轮 LLM 调用就会"找不到工具"。新实现先 build 到本地变量，最后原子赋值。

        Returns:
            加载的工具总数。
        """
        async with self._lock:
            # 一次性查全部 toolset + tools + app
            stmt = select(Toolset).options(
                selectinload(Toolset.tools),
                selectinload(Toolset.app),
            )
            toolsets = (await session.execute(stmt)).scalars().all()

            # ★ Step 1：build 到全新的本地容器
            new_by_app: dict[str, list[ToolMeta]] = defaultdict(list)
            new_index: dict[tuple[str, str], ToolMeta] = {}
            count = 0
            for toolset in toolsets:
                # 运营停用整个 toolset → 所有工具对 LLM 不可见
                if not toolset.is_active:
                    continue
                for tool in toolset.tools:
                    # 三道过滤：开发者声明永久忽略 / 运营临时停用 / 默认状态
                    if tool.ignored or not tool.is_active:
                        continue
                    meta = self._db_to_meta(tool, toolset)
                    new_by_app[toolset.app_name].append(meta)
                    new_index[(toolset.app_name, meta.operation_id)] = meta
                    count += 1

            # ★ Step 2：原子替换。Python 单语句赋值是原子的，无锁读路径不会观察到中间态。
            self._tools_by_app = new_by_app
            self._tool_index = new_index
            self._loaded = True
            logger.info(
                "tool_registry_loaded",
                tools_count=count,
                apps_count=len(self._tools_by_app),
            )
            return count

    async def reload(self, session: AsyncSession) -> int:
        """全量重新加载（OpenAPI 刷新或配置变更后调用）。"""
        return await self.load(session)

    # ========================================================================
    # 查询
    # ========================================================================

    def get(self, app_name: str, operation_id: str) -> ToolMeta | None:
        """按 app + operation_id 查找单个工具。"""
        return self._tool_index.get((app_name, operation_id))

    def list_for_app(self, app_name: str) -> list[ToolMeta]:
        """获取某 app 的全部工具（含 ignored=true 之外的）。"""
        return list(self._tools_by_app.get(app_name, []))

    def list_for_user(
        self,
        app_name: str,
        user_context: dict[str, Any] | None = None,
    ) -> list[ToolPublic]:
        """获取暴露给 LLM 的工具列表（已脱敏 + 权限过滤）。

        过滤规则：
        1. ignored=true 的过滤掉
        2. method=DELETE 且未 allow_delete 的过滤掉（双重保险，OpenAPI 解析时也会过滤）
        3. （未来）按 user_context.roles 过滤

        Returns:
            ToolPublic 列表，仅含 name + description + parameters。
            永远不含 sql_template / auth / identity_passthrough 等敏感字段。
        """
        del user_context  # Phase 1 暂不按角色过滤，留接口
        publics: list[ToolPublic] = []
        for meta in self._tools_by_app.get(app_name, []):
            if meta.ignored:
                continue
            if meta.method == "DELETE" and not meta.allow_delete:
                continue
            publics.append(ToolPublic.from_meta(meta))
        return publics

    def stats(self) -> dict[str, Any]:
        """运行时状态（调试 / Insights 用）。"""
        return {
            "loaded": self._loaded,
            "apps_count": len(self._tools_by_app),
            "tools_count": sum(len(tools) for tools in self._tools_by_app.values()),
            "by_app": {
                app: len(tools) for app, tools in self._tools_by_app.items()
            },
        }

    # ========================================================================
    # DB ↔ Meta 转换
    # ========================================================================

    @staticmethod
    def _db_to_meta(tool: Tool, toolset: Toolset) -> ToolMeta:
        """把 DB ORM 对象转成 ToolMeta。"""
        parameters = [
            Parameter.model_validate(p) if isinstance(p, dict) else p
            for p in (tool.parameters or [])
        ]
        return ToolMeta(
            operation_id=tool.operation_id,
            method=tool.method,
            path=tool.path,
            summary=tool.summary,
            description=tool.description or "",
            parameters=parameters,
            request_body=tool.request_body,
            semantic_mode=tool.semantic_mode,  # type: ignore[arg-type]
            link_template=tool.link_template,
            title=tool.title,
            render=tool.render,
            chart_type=tool.chart_type,
            chart_mapping=tool.chart_mapping,
            summary_path=tool.summary_path,
            executor=tool.executor,
            executor_config=tool.executor_config,
            cre_enabled=tool.cre_enabled,
            external=tool.external,
            open_in=tool.open_in,
            ignored=tool.ignored,
            allow_delete=tool.allow_delete,
            inline_fallback=tool.inline_fallback,
            confirm_required=tool.confirm_required,
            form_fields=tool.form_fields,
            form_required=bool(getattr(tool, "form_required", False)),
            choice_options=tool.choice_options,
            upload_config=tool.upload_config,
            toolset_name=toolset.name,
            app_name=toolset.app_name,
            base_url=toolset.base_url,
            auth_config=toolset.auth_config or {},
            identity_passthrough=toolset.identity_passthrough or {},
            timeout_seconds=toolset.timeout_seconds,
            parse_warnings=tool.parse_warnings or [],
            test_prompts=tool.test_prompts or [],
        )


# 全局单例
_registry: ToolRegistry | None = None


def get_registry() -> ToolRegistry:
    """获取全局 ToolRegistry 单例。"""
    global _registry
    if _registry is None:
        _registry = ToolRegistry()
    return _registry


def override_registry_for_test(registry: ToolRegistry) -> None:
    """测试用：注入自定义 registry。"""
    global _registry
    _registry = registry


def reset_registry() -> None:
    """测试用：重置 registry。"""
    global _registry
    _registry = None
