"""订单端点 —— 演示：

- GET  /orders                  → render.table        (订单列表)
- GET  /orders/{id}             → render.card         (订单详情，含明细)
- GET  /orders/{id}/items       → render.table        (订单明细)
- POST /orders/{id}/refund      → confirm + receipt   (写操作要确认)
- POST /orders/{id}/ship        → confirm + receipt   (发货)
- POST /orders/{id}/cancel      → confirm + receipt   (取消)
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from littlemart.cy_ext import cy_ext
from littlemart.db import get_db, now_iso
from littlemart.e_context import require_role

router = APIRouter(prefix="/orders", tags=["orders"])


# ────── Schemas ──────


class RefundRequest(BaseModel):
    reason: str = Field(min_length=1, max_length=200, description="退款原因")
    amount_cents: int | None = Field(None, ge=1, description="退款金额（默认全额）")


class ShipRequest(BaseModel):
    tracking_no: str = Field(description="快递单号")
    carrier: str = Field(description="承运商（如 顺丰 / 中通）")


# ────── Endpoints ──────


@router.get(
    "",
    summary="订单列表 - 多维度查询",
    description=(
        "支持以任意组合查询订单。所有参数都可选，缺省返回全部。\n\n"
        "查询维度：status / customer_id / customer_name(模糊) / order_no(模糊) / "
        "since / until / product_keyword(模糊匹配商品名或SKU) / min_amount_cents / max_amount_cents。\n\n"
        "适用场景：查具体订单 / 某客户某段时间订单 / 某客户买过某商品 / 某商品某时段销售 / 任意组合"
    ),
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "订单列表"},
    "x-cy-result-mapping": {
        "rows": "$.data",
        "total": "$.total",
        "max_preview_rows": 10,
        "columns": [
            {"key": "order_no", "label": "订单号"},
            {"key": "customer_name", "label": "客户"},
            {"key": "status", "label": "状态"},
            {"key": "total_cents", "label": "金额", "format": "currency_cny_cents"},
            {"key": "created_at", "label": "时间", "format": "datetime"},
        ],
        # v0.4：超过 10 条时显示"查看全部 N 条"按钮，跳业务页 + 回填筛选条件
        "deep_link": {
            "view_url": "$.view_url",
            "label_template": "→ 在订单页查看全部 {total} 条",
        },
    },
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    # ⭐️ 参数组合矩阵：6 个查询维度 → 必须覆盖每种典型组合
    # 维度：status / customer / 时间段 / 商品 / 订单号 / 金额
    # ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
    "x-cy-test-prompts": [
        # 0 维度（无过滤）
        "列出最近 10 个订单",
        "看下所有订单",

        # 1 维度（每个维度至少一条）
        # 1a status
        "看下 paid 状态的订单",
        "已发货的订单",
        "已退款的订单",
        # 1b customer
        "客户 ID=5 的订单",
        "查 张伟 的订单",
        "李芳买过什么",
        # 1c 时间段
        "最近 7 天的订单",
        "5 月 1 号到 5 月 3 号的订单",
        "上个月的订单",
        # 1d 商品关键字
        "包含蓝牙耳机的订单",
        "买过羊毛大衣的订单",
        # 1e 订单号
        "订单号 ORD-20260504-00012",
        "查 ORD-20260503 开头的订单",
        # 1f 金额
        "金额超过 500 元的订单",
        "金额在 100 到 300 之间的订单",

        # 2 维度组合
        "客户 王娟 已支付的订单",                       # customer + status
        "张伟最近 7 天的订单",                           # customer + 时间段
        "客户 李静 买过普洱茶吗",                        # customer + 商品
        "蓝牙耳机最近 7 天卖了哪些订单",                 # 商品 + 时间段
        "已发货且包含羊毛大衣的订单",                    # status + 商品
        "已支付且金额超 1000 的订单",                    # status + 金额

        # 3 维度组合
        "张伟 5 月份 已支付的订单",                      # customer + 时间段 + status
        "李芳上周 买过 蓝牙耳机吗",                      # customer + 时间段 + 商品
        "已发货且含羊毛大衣 且金额超 500",                # status + 商品 + 金额

        # 4+ 维度组合
        "张伟 上个月 已支付的 蓝牙耳机订单",             # 4 维度
        "李静 5 月份 已支付且金额超 800 的羊毛大衣订单", # 5 维度
    ],
})
async def list_orders(
    status: str | None = Query(None, description="状态：pending/paid/shipped/delivered/refunded/cancelled"),
    customer_id: int | None = Query(None, description="客户 ID（精确）"),
    customer_name: str | None = Query(None, description="客户姓名（模糊）"),
    order_no: str | None = Query(None, description="订单号（模糊）"),
    since: str | None = Query(None, description="下单时间起 ISO 日期（如 2026-05-01）"),
    until: str | None = Query(None, description="下单时间止 ISO 日期"),
    product_keyword: str | None = Query(None, description="包含某商品（按 name/sku 模糊匹配）"),
    min_amount_cents: int | None = Query(None, ge=0, description="最小金额（分）"),
    max_amount_cents: int | None = Query(None, ge=0, description="最大金额（分）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    where: list[str] = []
    args: list = []
    if status:
        where.append("o.status = ?")
        args.append(status)
    if customer_id:
        where.append("o.customer_id = ?")
        args.append(customer_id)
    if customer_name:
        where.append("c.name LIKE ?")
        args.append(f"%{customer_name}%")
    if order_no:
        where.append("o.order_no LIKE ?")
        args.append(f"%{order_no}%")
    if since:
        where.append("date(o.created_at) >= ?")
        args.append(since)
    if until:
        where.append("date(o.created_at) <= ?")
        args.append(until)
    if min_amount_cents is not None:
        where.append("o.total_cents >= ?")
        args.append(min_amount_cents)
    if max_amount_cents is not None:
        where.append("o.total_cents <= ?")
        args.append(max_amount_cents)
    if product_keyword:
        # EXISTS 子查询：该订单含包含此关键字的商品
        where.append(
            "EXISTS (SELECT 1 FROM order_items oi "
            "JOIN products p ON oi.product_id = p.id "
            "WHERE oi.order_id = o.id AND (p.name LIKE ? OR p.sku LIKE ?))"
        )
        args.extend([f"%{product_keyword}%", f"%{product_keyword}%"])

    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    offset = (page - 1) * page_size

    with get_db() as conn:
        total = conn.execute(
            f"""SELECT COUNT(*) AS n FROM orders o
                LEFT JOIN customers c ON o.customer_id = c.id
                {where_sql}""",
            args,
        ).fetchone()["n"]
        rows = conn.execute(
            f"""SELECT o.*, c.name AS customer_name FROM orders o
                LEFT JOIN customers c ON o.customer_id = c.id
                {where_sql}
                ORDER BY o.id DESC LIMIT ? OFFSET ?""",
            [*args, page_size, offset],
        ).fetchall()

    # v0.4.1：业务方自己拼跳页面 URL
    from urllib.parse import urlencode
    qs_dict = {"ai": "1"}
    for k, v in {
        "status": status, "customer_id": customer_id,
        "customer_name": customer_name, "order_no": order_no,
        "since": since, "until": until,
        "product_keyword": product_keyword,
        "min_amount_cents": min_amount_cents,
        "max_amount_cents": max_amount_cents,
    }.items():
        if v is not None and v != "":
            qs_dict[k] = str(v)
    view_url = f"/console/orders?{urlencode(qs_dict)}"

    return {
        "data": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "view_url": view_url,
        "applied_filters": {
            k: v for k, v in {
                "status": status, "customer_id": customer_id,
                "customer_name": customer_name, "order_no": order_no,
                "since": since, "until": until,
                "product_keyword": product_keyword,
                "min_amount_cents": min_amount_cents,
                "max_amount_cents": max_amount_cents,
            }.items() if v is not None
        },
    }


@router.get(
    "/{order_id}",
    summary="订单详情",
    description="单个订单 + 明细。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "card", "variant": "kv", "title_template": "订单 {order_no}"},
    "x-cy-result-mapping": {
        "fields": [
            {"key": "order_no", "label": "订单号"},
            {"key": "customer_name", "label": "客户"},
            {"key": "status", "label": "状态"},
            {"key": "total_cents", "label": "总金额", "format": "currency_cny_cents"},
            {"key": "created_at", "label": "下单时间"},
            {"key": "paid_at", "label": "支付时间"},
            {"key": "shipped_at", "label": "发货时间"},
        ],
    },
    "x-cy-test-prompts": [
        "订单 ID=10 的详情",
        "看下 5 号订单",
        "查订单 100",
        "订单 25 啥情况",
    ],
})
async def get_order(order_id: int):
    with get_db() as conn:
        row = conn.execute(
            """SELECT o.*, c.name AS customer_name FROM orders o
               LEFT JOIN customers c ON o.customer_id = c.id
               WHERE o.id = ?""",
            (order_id,),
        ).fetchone()
        if row is None:
            raise HTTPException(404, detail="order_not_found")
        items = conn.execute(
            """SELECT oi.*, p.name AS product_name, p.sku FROM order_items oi
               LEFT JOIN products p ON oi.product_id = p.id
               WHERE oi.order_id = ?""",
            (order_id,),
        ).fetchall()
    out = dict(row)
    out["items"] = [dict(r) for r in items]
    return out


@router.get(
    "/{order_id}/items",
    summary="订单明细",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "订单明细"},
    "x-cy-result-mapping": {
        "rows": "$.items",
        "columns": [
            {"key": "sku", "label": "SKU"},
            {"key": "product_name", "label": "商品"},
            {"key": "quantity", "label": "数量"},
            {"key": "unit_price_cents", "label": "单价", "format": "currency_cny_cents"},
        ],
    },
})
async def get_order_items(order_id: int):
    with get_db() as conn:
        items = conn.execute(
            """SELECT oi.*, p.name AS product_name, p.sku FROM order_items oi
               LEFT JOIN products p ON oi.product_id = p.id
               WHERE oi.order_id = ?""",
            (order_id,),
        ).fetchall()
    return {"items": [dict(r) for r in items]}


@router.post(
    "/{order_id}/refund",
    summary="订单退款",
    description="退款是写操作，前端会先弹 interactive.confirm 再执行。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-confirm-required": True,
    "x-cy-confirm-message-template": "确认对订单 {order_id} 退款 {amount_cents|currency_cny_cents}？原因：{reason}",
    "x-cy-render": {
        "type": "receipt",
        "subtype": "success",
        "title_template": "已退款：{refund_id}",
    },
    "x-cy-test-prompts": [
        "退款订单 3，原因：质量问题",
        "把 5 号订单退了，客户不满意",
        "订单 12 退款 100 块，发错货",
        "对 8 号订单全额退款，理由：尺寸不合",
    ],
})
async def refund_order(
    order_id: int,
    req: RefundRequest,
    user=Depends(require_role("admin")),  # v0.5：写操作硬要求 admin 角色
):
    # 业务方可以在这里再做更细粒度检查（如：限制只能退本 tenant 订单）
    _ = user  # 此处也可写访问日志：logger.info("refund_by", user=user.user_id, order=order_id)
    with get_db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise HTTPException(404, detail="order_not_found")
        if order["status"] in ("refunded", "cancelled"):
            raise HTTPException(409, detail="already_refunded_or_cancelled")
        amount = req.amount_cents or order["total_cents"]
        cur = conn.execute(
            "INSERT INTO refunds (order_id, reason, amount_cents, status, created_at) "
            "VALUES (?, ?, ?, 'success', ?)",
            (order_id, req.reason, amount, now_iso()),
        )
        conn.execute("UPDATE orders SET status='refunded' WHERE id=?", (order_id,))
        conn.commit()
        refund_id = cur.lastrowid
    return {
        "ok": True,
        "refund_id": refund_id,
        "order_id": order_id,
        "amount_cents": amount,
        "status": "success",
        "summary": f"订单 {order['order_no']} 退款 {amount} 分（¥{amount / 100:.2f}）",
    }


@router.post(
    "/{order_id}/ship",
    summary="订单发货",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-confirm-required": True,
    "x-cy-confirm-message-template": "确认发货订单 {order_id}（运单 {tracking_no} / {carrier}）？",
    "x-cy-render": {
        "type": "receipt",
        "subtype": "success",
        "title_template": "已发货：{tracking_no}",
    },
    "x-cy-test-prompts": [
        "订单 5 发货，运单 SF1234567，承运 顺丰",
        "把 12 号订单发出去，中通 ZTO9876543",
        "10 号订单顺丰发货，单号 SF555888",
    ],
})
async def ship_order(order_id: int, req: ShipRequest):
    with get_db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise HTTPException(404, detail="order_not_found")
        if order["status"] != "paid":
            raise HTTPException(409, detail=f"cannot_ship_status_{order['status']}")
        conn.execute(
            "UPDATE orders SET status='shipped', shipped_at=? WHERE id=?",
            (now_iso(), order_id),
        )
        conn.commit()
    return {
        "ok": True,
        "order_id": order_id,
        "tracking_no": req.tracking_no,
        "carrier": req.carrier,
        "status": "shipped",
        "summary": f"订单 {order['order_no']} 已发货：{req.carrier} {req.tracking_no}",
    }


@router.post(
    "/{order_id}/cancel",
    summary="取消订单",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-confirm-required": True,
    "x-cy-confirm-message-template": "确认取消订单 {order_id}？此操作不可逆。",
    "x-cy-render": {
        "type": "receipt",
        "subtype": "success",
        "title_template": "订单已取消",
    },
})
async def cancel_order(order_id: int):
    with get_db() as conn:
        order = conn.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
        if order is None:
            raise HTTPException(404, detail="order_not_found")
        if order["status"] not in ("pending", "paid"):
            raise HTTPException(409, detail=f"cannot_cancel_status_{order['status']}")
        conn.execute("UPDATE orders SET status='cancelled' WHERE id=?", (order_id,))
        conn.commit()
    return {
        "ok": True,
        "order_id": order_id,
        "status": "cancelled",
        "summary": f"订单 {order['order_no']} 已取消",
    }
