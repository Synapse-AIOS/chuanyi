"""客户端点 —— 演示：

- GET /customers              → render.table
- GET /customers/{id}         → render.card
- GET /customers/{id}/page-url → navigation.link  (跳转 CRM 详情页)
- GET /customers/by-tier      → render.table  (LLM 用来做"列出 VIP")
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query

from littlemart.cy_ext import cy_ext
from littlemart.db import get_db

router = APIRouter(prefix="/customers", tags=["customers"])


@router.get(
    "",
    summary="客户列表",
    description="所有客户。给 LLM 做'列出客户'。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "客户列表"},
    "x-cy-result-mapping": {
        "rows": "$.data",
        "total": "$.total",
        "max_preview_rows": 10,
        "columns": [
            {"key": "id", "label": "ID"},
            {"key": "name", "label": "姓名"},
            {"key": "phone", "label": "电话"},
            {"key": "tier", "label": "等级"},
        ],
        "deep_link": {
            "view_url": "$.view_url",
            "label_template": "→ 在客户页查看全部 {total} 位",
        },
    },
    "x-cy-test-prompts": [
        "列出所有客户",
        "看下 VIP 客户",
        "黄金等级客户有谁",
        "Silver 客户列表",
        "普通会员都是谁",
        "客户名单第 2 页",
    ],
})
async def list_customers(
    tier: str | None = Query(None, description="按等级过滤：normal / silver / gold / vip"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    where = []
    args: list = []
    if tier:
        where.append("tier = ?")
        args.append(tier)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    offset = (page - 1) * page_size

    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM customers {where_sql}", args).fetchone()["n"]
        rows = conn.execute(
            f"SELECT * FROM customers {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            [*args, page_size, offset],
        ).fetchall()

    # v0.4.1：业务方自己拼跳页面 URL（带 ai=1 让助手延续）
    qs = "ai=1"
    if tier:
        qs += f"&tier={tier}"
    view_url = f"/console/customers?{qs}"

    return {
        "data": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "view_url": view_url,
    }


@router.get(
    "/{customer_id}",
    summary="客户详情",
    description="单个客户档案 → render.card。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "card", "variant": "kv", "title_key": "name"},
    "x-cy-result-mapping": {
        "fields": [
            {"key": "id", "label": "客户 ID"},
            {"key": "phone", "label": "电话"},
            {"key": "email", "label": "邮箱"},
            {"key": "tier", "label": "等级"},
            {"key": "created_at", "label": "注册时间"},
        ],
    },
    "x-cy-test-prompts": [
        "客户 ID=5 的档案",
        "看下 12 号客户",
        "查客户 100 的信息",
        "客户 88 是谁",
    ],
})
async def get_customer(customer_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if row is None:
        raise HTTPException(404, detail="customer_not_found")
    return dict(row)


@router.get(
    "/{customer_id}/page-url",
    summary="跳转客户详情页",
    description="返回 CRM 系统里该客户的详情页 URL，前端做 navigation.link 跳转。",
)
@cy_ext({
    "x-cy-mode": "link",
    "x-cy-render": {
        "type": "navigation",
        "subtype": "link",
        "title_template": "客户档案：{customer_name}",
    },
    "x-cy-result-mapping": {
        "url": "$.url",
        "title": "$.title",
        "open_target": "_blank",
    },
    "x-cy-test-prompts": [
        "打开客户 5 的档案",
        "跳转到 ID 12 的客户页面",
        "在 CRM 里看一下 88 号客户",
    ],
})
async def get_customer_page_url(customer_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM customers WHERE id=?", (customer_id,)).fetchone()
    if row is None:
        raise HTTPException(404, detail="customer_not_found")
    return {
        "customer_name": row["name"],
        "title": f"客户档案：{row['name']}",
        # 假装这是真 CRM 系统的详情页地址
        "url": f"http://crm.example.com/customers/{customer_id}",
    }
