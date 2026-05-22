"""商品端点 —— 演示：

- GET /products              → render.table  (列表 → 表格)
- GET /products/{id}         → render.card   (单个 → 卡片 KV)
- GET /products/search       → render.table  (模糊搜索)
- POST /products             → interactive.form  (新建 → 弹表单)
- GET /products/categories   → render.table

每个 endpoint 上方都有 x-cy-* 扩展示例，可在 ChuanYi 文档里直接对照。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

from littlemart.cy_ext import cy_ext
from littlemart.db import get_db, now_iso

router = APIRouter(prefix="/products", tags=["products"])


# ────────────────────── Schema ──────────────────────


class ProductOut(BaseModel):
    id: int
    sku: str
    name: str
    category: str
    price_cents: int
    stock: int
    description: str | None = None
    created_at: str


class ProductListResponse(BaseModel):
    data: list[ProductOut]
    total: int
    page: int
    page_size: int


class CreateProductRequest(BaseModel):
    sku: str = Field(
        min_length=3, max_length=32,
        description=(
            "SKU 编码（如 SKU-A1234）。"
            "★ 用户没说 SKU 时，按商品类型生成：数码→SKU-D-{4位数字}、"
            "服饰→SKU-C-、食品→SKU-F-、图书→SKU-B-、家居→SKU-H-"
        ),
    )
    name: str = Field(min_length=1, max_length=128, description="商品名称")
    category: str = Field(description=(
        "分类，必须是这 5 个之一：数码 / 服饰 / 食品 / 图书 / 家居。"
        "★ 根据商品名推断：耳机/键盘/手机→数码；T恤/裤子→服饰；坚果/茶→食品；书→图书；杯子/桌椅→家居"
    ))
    price_cents: int = Field(ge=1, description=(
        "价格（**单位是分，不是元**）。"
        "★ 用户说 199 元 → 必须传 19900（元 × 100 = 分）；说 5.5 元 → 550；说 100 块 → 10000"
    ))
    stock: int = Field(ge=0, default=0, description="初始库存（用户没说就传 0）")
    description: str = Field(default="", description="商品描述（可选，用户没说就传空字符串）")


# ────────────────────── Endpoints ──────────────────────


@router.get(
    "",
    response_model=ProductListResponse,
    summary="商品列表",
    description="按 category 过滤、分页返回。前端用表格渲染。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "table",
        "title": "商品列表",
    },
    "x-cy-result-mapping": {
        "rows": "$.data",
        "total": "$.total",
        "max_preview_rows": 10,
        "columns": [
            {"key": "sku", "label": "SKU"},
            {"key": "name", "label": "商品"},
            {"key": "category", "label": "分类"},
            {"key": "price_cents", "label": "价格", "format": "currency_cny_cents"},
            {"key": "stock", "label": "库存"},
        ],
        "deep_link": {
            "url_template": "/console/products?{query}",
            "label_template": "→ 在商品页查看全部 {total} 个",
            "pass_args": ["category", "search"],
        },
    },
    # 测试提示语：开发者写、Playground 显示、LLM 当 few-shot 学习
    "x-cy-test-prompts": [
        "列出所有商品",
        "看看数码类商品有什么",
        "服饰类的商品列表",
        "我们卖什么图书？",
        "食品类商品分页查 第 2 页",
        "家居用品都有哪些",
    ],
})
async def list_products(
    category: str | None = Query(None, description="按分类过滤（如 数码 / 服饰）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    where = []
    args: list = []
    if category:
        where.append("category = ?")
        args.append(category)
    where_sql = ("WHERE " + " AND ".join(where)) if where else ""
    offset = (page - 1) * page_size

    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM products {where_sql}", args).fetchone()["n"]
        rows = conn.execute(
            f"SELECT * FROM products {where_sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            [*args, page_size, offset],
        ).fetchall()

    qs = "ai=1"
    if category:
        qs += f"&category={category}"
    return {
        "data": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "view_url": f"/console/products?{qs}",
    }


@router.get(
    "/search",
    response_model=ProductListResponse,
    summary="商品搜索",
    description="按名称/SKU 模糊搜索，给 LLM 做找东西用。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "搜索结果"},
    "x-cy-result-mapping": {
        "rows": "$.data",
        "total": "$.total",
        "max_preview_rows": 10,
        "columns": [
            {"key": "sku", "label": "SKU"},
            {"key": "name", "label": "商品"},
            {"key": "category", "label": "分类"},
            {"key": "price_cents", "label": "价格", "format": "currency_cny_cents"},
        ],
        "deep_link": {
            "url_template": "/console/products?{query}",
            "label_template": "→ 在商品页查看全部 {total} 个",
            "pass_args": ["q", "search"],
        },
    },
    "x-cy-test-prompts": [
        "搜一下蓝牙耳机",
        "找名字带 Pro 的商品",
        "SKU 包含 D 的商品",
        "查关键字 牛仔裤",
    ],
})
async def search_products(
    keyword: str = Query(min_length=1, description="搜索关键字（匹配 name 和 sku）"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    pat = f"%{keyword}%"
    offset = (page - 1) * page_size
    with get_db() as conn:
        total = conn.execute(
            "SELECT COUNT(*) AS n FROM products WHERE name LIKE ? OR sku LIKE ?",
            (pat, pat),
        ).fetchone()["n"]
        rows = conn.execute(
            "SELECT * FROM products WHERE name LIKE ? OR sku LIKE ? ORDER BY id DESC LIMIT ? OFFSET ?",
            (pat, pat, page_size, offset),
        ).fetchall()
    return {
        "data": [dict(r) for r in rows],
        "total": total,
        "page": page,
        "page_size": page_size,
        "view_url": f"/console/products?ai=1&keyword={keyword}",
    }


@router.get(
    "/{product_id}",
    response_model=ProductOut,
    summary="商品详情",
    description="单个商品 → render.card 渲染。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "card",
        "variant": "kv",
        "title_key": "name",
    },
    "x-cy-result-mapping": {
        "fields": [
            {"key": "sku", "label": "SKU"},
            {"key": "category", "label": "分类"},
            {"key": "price_cents", "label": "价格", "format": "currency_cny_cents"},
            {"key": "stock", "label": "库存"},
            {"key": "description", "label": "描述"},
        ],
    },
    "x-cy-test-prompts": [
        "商品 ID=3 的详情",
        "看下 7 号商品",
        "ID 25 的商品长啥样",
        "查商品 100",
    ],
})
async def get_product(product_id: int):
    with get_db() as conn:
        row = conn.execute("SELECT * FROM products WHERE id=?", (product_id,)).fetchone()
    if row is None:
        raise HTTPException(404, detail="product_not_found")
    return dict(row)


@router.post(
    "",
    response_model=ProductOut,
    status_code=201,
    summary="新建商品",
    description="创建商品 → 写操作，前端 form 弹窗收集字段。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-form-required": True,
    "x-cy-render": {
        "type": "receipt",
        "subtype": "success",
        "title_template": "已创建商品 {name}",
    },
    "x-cy-test-prompts": [
        "我要新增一个商品",
        "添加一款新商品",
        "录入新品",
        "把这个新品加进系统",
    ],
})
async def create_product(req: CreateProductRequest):
    with get_db() as conn:
        try:
            cur = conn.execute(
                "INSERT INTO products (sku, name, category, price_cents, stock, description, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (req.sku, req.name, req.category, req.price_cents, req.stock, req.description, now_iso()),
            )
            conn.commit()
        except Exception as e:
            raise HTTPException(400, detail=f"create_failed: {e}")
        row = conn.execute("SELECT * FROM products WHERE id=?", (cur.lastrowid,)).fetchone()
    return dict(row)
