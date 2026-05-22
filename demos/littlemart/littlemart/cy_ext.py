"""装饰器：给端点加 ChuanYi 的 x-cy-* OpenAPI 扩展。

为什么要这层装饰器：
- FastAPI 不会自动把任意 dict 嵌到 path operation 里
- 我们用 endpoint 函数的 `__cy_ext__` 属性挂载，启动时由 app._customize_openapi 提取注入

用法:
    @cy_ext({
        "x-cy-mode": "inline",
        "x-cy-render": {"type": "render", "subtype": "table"},
        "x-cy-result-mapping": {"rows": "$.data"},
    })
    @router.get("/products")
    async def list_products(): ...
"""

from __future__ import annotations

from typing import Any, Callable


def cy_ext(extensions: dict[str, Any]) -> Callable:
    """挂载 x-cy-* 扩展到端点函数。"""

    def deco(fn: Callable) -> Callable:
        existing = getattr(fn, "__cy_ext__", {}) or {}
        existing.update(extensions)
        fn.__cy_ext__ = existing  # type: ignore[attr-defined]
        return fn

    return deco
