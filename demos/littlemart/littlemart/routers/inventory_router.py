"""库存端点 —— 演示：

- GET /inventory/low-stock     → render.table (alert)  低库存预警
- POST /inventory/restock       → interactive.form     入库（form 录入）
- GET /inventory/movements      → render.table          流水
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from littlemart.cy_ext import cy_ext
from littlemart.db import get_db, now_iso

router = APIRouter(prefix="/inventory", tags=["inventory"])


class RestockRequest(BaseModel):
    product_id: int = Field(description="商品 ID")
    quantity: int = Field(ge=1, description="入库数量")
    note: str = Field(default="", description="备注（如批次号）")


@router.get(
    "/low-stock",
    summary="低库存预警",
    description=(
        "返回库存低于等于 threshold 的商品 → render.table。\n\n"
        "**threshold 参数提示（重要）**：\n"
        "- 用户说'库存少于 N 的商品' / '库存低于 N' / '不足 N 件' 时，threshold = N\n"
        "- 用户说'低库存预警' / '快没货了' 等模糊词时，threshold 用默认 10\n"
        "- 用户说'缺货商品' / '断货' 时，threshold = 0\n"
        "示例：'库存少于 100 的商品' → 必须传 threshold=100，不要用默认值。"
    ),
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "table",
        "title": "⚠ 低库存商品",
        "variant": "warning",
    },
    "x-cy-result-mapping": {
        "rows": "$.data",
        "total": "$.total",
        "max_preview_rows": 10,
        "columns": [
            {"key": "sku", "label": "SKU"},
            {"key": "name", "label": "商品"},
            {"key": "stock", "label": "当前库存"},
            {"key": "category", "label": "分类"},
        ],
        # v0.4.1：URL 由业务方在响应里直接返回（更精准、更灵活）
        "deep_link": {
            "view_url": "$.view_url",
            "label_template": "→ 在商品页查看全部 {total} 个低库存",
        },
    },
    "x-cy-test-prompts": [
        "哪些商品快没货了",
        "低库存预警",
        "库存少于 5 的商品",
        "缺货商品列表",
    ],
})
async def low_stock(
    threshold: int = Query(
        10,
        ge=0,
        le=1000,
        description=(
            "库存阈值（含），返回 stock <= threshold 的商品。"
            "★ 重要：用户说'库存少于/低于/不足 N'时必须传 N，不要用默认值。"
            "示例：'库存少于 100' → threshold=100；'库存少于 5' → threshold=5；"
            "'缺货' → threshold=0；只有'低库存预警'这种没说数字时才用默认 10。"
        ),
    ),
):
    with get_db() as conn:
        rows = conn.execute(
            "SELECT * FROM products WHERE stock <= ? ORDER BY stock ASC",
            (threshold,),
        ).fetchall()
    return {
        "data": [dict(r) for r in rows],
        "total": len(rows),
        "threshold": threshold,
        # v0.4.1：业务方自己拼"对应的业务页面"链接，AI 助手原样转给用户
        # 关键：URL 带 ?ai=1，让 AI 助手在新页面继续可用
        "view_url": f"/console/products?ai=1&low_stock=1&threshold={threshold}",
    }


@router.post(
    "/restock",
    summary="商品入库",
    description="入库写操作 → form 录入 + receipt。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-form-required": True,
    "x-cy-render": {
        "type": "receipt",
        "subtype": "success",
        "title_template": "已入库 {quantity} 件",
    },
    "x-cy-test-prompts": [
        "给商品 8 入库 50 件",
        "给 SKU 25 加 100 件库存",
        "12 号商品入库 200",
        "我要补货",
    ],
})
async def restock(req: RestockRequest):
    with get_db() as conn:
        prod = conn.execute(
            "SELECT * FROM products WHERE id=?", (req.product_id,)
        ).fetchone()
        if prod is None:
            raise HTTPException(404, detail="product_not_found")
        new_stock = prod["stock"] + req.quantity
        conn.execute(
            "UPDATE products SET stock=? WHERE id=?", (new_stock, req.product_id)
        )
        conn.execute(
            "INSERT INTO inventory_movements (product_id, delta, reason, created_at) "
            "VALUES (?, ?, ?, ?)",
            (req.product_id, req.quantity, f"restock: {req.note}", now_iso()),
        )
        conn.commit()
    return {
        "ok": True,
        "product_id": req.product_id,
        "quantity": req.quantity,
        "new_stock": new_stock,
        "summary": f"商品 [{prod['name']}] 入库 {req.quantity} 件，库存 {new_stock}",
    }


@router.get(
    "/movements",
    summary="库存流水",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "库存流水"},
    "x-cy-result-mapping": {
        "rows": "$.data",
        "columns": [
            {"key": "id", "label": "ID"},
            {"key": "product_name", "label": "商品"},
            {"key": "delta", "label": "变动"},
            {"key": "reason", "label": "原因"},
            {"key": "created_at", "label": "时间"},
        ],
    },
})
async def movements(limit: int = Query(50, ge=1, le=500)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT m.*, p.name AS product_name FROM inventory_movements m
               JOIN products p ON m.product_id = p.id
               ORDER BY m.id DESC LIMIT ?""",
            (limit,),
        ).fetchall()
    return {"data": [dict(r) for r in rows]}
