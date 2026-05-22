"""LittleMart 业务前端 —— 给运营/客服直接用的 UI。

一套路由 + ?ai=1 query param 切聊天 widget：
- /console               → 普通版（无 AI）
- /console?ai=1          → 带 AI 助手浮动聊天框（同样的页面）
- /console/orders?ai=1   → 同上

模板里 ai_mode = (request.query_params.get('ai') == '1')。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from littlemart.db import get_db

ROOT = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(ROOT / "templates"))

router = APIRouter(tags=["frontend"], include_in_schema=False)


# ─── 模板过滤器 ───
def _yuan(cents):
    if cents is None:
        return "—"
    return f"¥{cents / 100:.2f}"


def _dt(iso):
    if not iso:
        return "—"
    try:
        return datetime.fromisoformat(iso).strftime("%Y-%m-%d %H:%M")
    except Exception:
        return iso


templates.env.filters["yuan"] = _yuan
templates.env.filters["dt"] = _dt


def _is_ai(request: Request) -> bool:
    """从 query string 读 ?ai=1 决定是否启用聊天抽屉。"""
    return request.query_params.get("ai") == "1"


# ============================================================================
# 页面感知提示语（v0.3）
# ============================================================================
# 每个业务页面对应一组该域最常用的提问。AI 助手抽屉顶部展示成可点击的 chips，
# 点击 = 塞到输入框（不直接发送，用户可以改参数）。提示语跟 OpenAPI 端点的
# x-cy-test-prompts 同源 —— 这样"页面提示"和"LLM 学过的提示"风格一致。
#
# 设计要点：
#   - 每页 5-6 条最常用即可，多的去 Playground 看全集
#   - 至少覆盖该域的 0-2 维度组合，开箱即用
PAGE_PROMPTS: dict[str, dict[str, list[str]]] = {
    "dashboard": {
        "title": "仪表盘 · 试试问 AI",
        "items": [
            "今天卖了多少？",
            "看一下最近 14 天销售曲线",
            "客户分层占比",
            "库存少于 10 的商品",
            "VIP 客户都谁",
        ],
    },
    "products": {
        "title": "商品页 · 试试问 AI",
        "items": [
            "新增一个商品 蓝牙耳机 199 元",
            "包含蓝牙耳机的商品",
            "类别是 数码 的商品",
            "库存少于 10 的商品",
            "把商品 5 入库 50",
        ],
    },
    "customers": {
        "title": "客户页 · 试试问 AI",
        "items": [
            "客户 ID=5 的档案",
            "VIP 客户都谁",
            "最近 30 天新注册的客户",
            "客户分层占比",
            "查 张伟 的信息",
        ],
    },
    "orders": {
        "title": "订单页 · 试试问 AI",
        "items": [
            "列出最近 10 个订单",
            "看下 paid 状态的订单",
            "客户 ID=5 的订单",
            "金额超过 500 元的订单",
            "退款订单 3，原因 质量问题",
            "订单 5 已发货 顺丰 SF1234",
        ],
    },
    "reports": {
        "title": "报表页 · 试试问 AI",
        "items": [
            "今日销售额",
            "近 30 天销售趋势",
            "销量榜前 10",
            "客户分层占比",
        ],
    },
}


def _layout_ctx(request: Request, page: str):
    """所有页面共享的上下文。ai_mode 由 query param 决定，菜单链接自动带上。

    v0.5：业务方 server-side 签 e-context 注入页面，widget 嵌入时透传给 ChuanYi。
      - 生产环境：从 SSO/session 拿当前登录用户后再 sign_e_context()
      - 演示环境：用 make_demo_e_context() 签固定 admin 用户
    """
    from littlemart.e_context import make_demo_e_context

    return {
        "request": request,
        "ai_mode": _is_ai(request),
        "current_page": page,
        "page_prompts": PAGE_PROMPTS.get(page),
        # v0.5：业务方后端签的 e-context，注入到 _layout.html 的 data-e-context 属性
        "e_context": make_demo_e_context() if _is_ai(request) else None,
    }


# ──────────────── 普通版（无 AI 助手）────────────────

@router.get("/", response_class=RedirectResponse, include_in_schema=False)
async def root_redirect():
    return RedirectResponse(url="/console")


@router.get("/console", response_class=HTMLResponse)
async def console_home(request: Request):
    with get_db() as conn:
        n_products = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
        n_customers = conn.execute("SELECT COUNT(*) AS n FROM customers").fetchone()["n"]
        n_orders = conn.execute("SELECT COUNT(*) AS n FROM orders").fetchone()["n"]
        today = datetime.now(timezone.utc).date().isoformat()
        today_rev = conn.execute(
            "SELECT COALESCE(SUM(total_cents), 0) AS v FROM orders "
            "WHERE date(created_at)=? AND status NOT IN ('cancelled','refunded')",
            (today,),
        ).fetchone()["v"]
        low_stock = conn.execute(
            "SELECT COUNT(*) AS n FROM products WHERE stock < 10"
        ).fetchone()["n"]
        recent = conn.execute(
            "SELECT o.*, c.name AS customer_name FROM orders o "
            "LEFT JOIN customers c ON o.customer_id=c.id ORDER BY o.id DESC LIMIT 8"
        ).fetchall()
    ctx = _layout_ctx(request, page="dashboard")
    ctx.update({
        "n_products": n_products, "n_customers": n_customers,
        "n_orders": n_orders, "today_rev": today_rev,
        "low_stock": low_stock, "recent_orders": recent,
    })
    return templates.TemplateResponse(request, "dashboard.html", ctx)


@router.get("/console/products", response_class=HTMLResponse)
async def console_products(
    request: Request,
    category: str | None = Query(None),
    keyword: str | None = Query(None),
    page: int = Query(1, ge=1),
    low_stock: int | None = Query(None, description="=1 时只显示库存 ≤ threshold"),
    threshold: int = Query(10, ge=0, description="低库存阈值"),
):
    page_size = 20
    where, args = [], []
    if category:
        where.append("category=?")
        args.append(category)
    if keyword:
        where.append("(name LIKE ? OR sku LIKE ?)")
        args.extend([f"%{keyword}%", f"%{keyword}%"])
    # v0.4.1：AI 助手 deep-link 跳过来时通常带 ?low_stock=1&threshold=N
    if low_stock == 1:
        where.append("stock <= ?")
        args.append(threshold)
    sql = "WHERE " + " AND ".join(where) if where else ""
    # 低库存场景：库存升序更直观
    order_by = "ORDER BY stock ASC" if low_stock == 1 else "ORDER BY id DESC"
    offset = (page - 1) * page_size
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM products {sql}", args).fetchone()["n"]
        rows = conn.execute(
            f"SELECT * FROM products {sql} {order_by} LIMIT ? OFFSET ?",
            [*args, page_size, offset],
        ).fetchall()
        cats = [r["category"] for r in conn.execute("SELECT DISTINCT category FROM products ORDER BY category").fetchall()]
    ctx = _layout_ctx(request, page="products")
    ctx.update({
        "products": rows, "total": total, "page": page,
        "page_size": page_size, "category": category, "keyword": keyword,
        "low_stock": low_stock, "threshold": threshold,
        "categories": cats,
        "max_page": (total + page_size - 1) // page_size,
    })
    return templates.TemplateResponse(request, "products.html", ctx)


@router.get("/console/customers", response_class=HTMLResponse)
async def console_customers(
    request: Request,
    tier: str | None = Query(None),
    page: int = Query(1, ge=1),
):
    page_size = 20
    where, args = [], []
    if tier:
        where.append("tier=?")
        args.append(tier)
    sql = "WHERE " + " AND ".join(where) if where else ""
    offset = (page - 1) * page_size
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM customers {sql}", args).fetchone()["n"]
        rows = conn.execute(
            f"SELECT * FROM customers {sql} ORDER BY id DESC LIMIT ? OFFSET ?",
            [*args, page_size, offset],
        ).fetchall()
    ctx = _layout_ctx(request, page="customers")
    ctx.update({
        "customers": rows, "total": total, "page": page,
        "page_size": page_size, "tier": tier,
        "max_page": (total + page_size - 1) // page_size,
    })
    return templates.TemplateResponse(request, "customers.html", ctx)


@router.get("/console/orders", response_class=HTMLResponse)
async def console_orders(
    request: Request,
    status: str | None = Query(None),
    page: int = Query(1, ge=1),
):
    page_size = 20
    where, args = [], []
    if status:
        where.append("o.status=?")
        args.append(status)
    sql = "WHERE " + " AND ".join(where) if where else ""
    offset = (page - 1) * page_size
    with get_db() as conn:
        total = conn.execute(f"SELECT COUNT(*) AS n FROM orders o {sql}", args).fetchone()["n"]
        rows = conn.execute(
            f"""SELECT o.*, c.name AS customer_name FROM orders o
                LEFT JOIN customers c ON o.customer_id=c.id {sql}
                ORDER BY o.id DESC LIMIT ? OFFSET ?""",
            [*args, page_size, offset],
        ).fetchall()
    ctx = _layout_ctx(request, page="orders")
    ctx.update({
        "orders": rows, "total": total, "page": page,
        "page_size": page_size, "status": status,
        "max_page": (total + page_size - 1) // page_size,
    })
    return templates.TemplateResponse(request, "orders.html", ctx)


@router.get("/console/reports", response_class=HTMLResponse)
async def console_reports(request: Request):
    today = datetime.now(timezone.utc).date()
    since = today - timedelta(days=13)
    with get_db() as conn:
        rev_rows = conn.execute(
            """SELECT date(created_at) AS d, COALESCE(SUM(total_cents),0) AS v
               FROM orders WHERE date(created_at) >= ?
               AND status NOT IN ('cancelled','refunded')
               GROUP BY date(created_at) ORDER BY d""",
            (since.isoformat(),),
        ).fetchall()
        bucket = {(since + timedelta(days=i)).isoformat(): 0 for i in range(14)}
        for r in rev_rows:
            bucket[r["d"]] = r["v"]

        top_prods = conn.execute(
            """SELECT p.name, SUM(oi.quantity) AS qty
               FROM order_items oi JOIN products p ON oi.product_id=p.id
               JOIN orders o ON oi.order_id=o.id
               WHERE o.status NOT IN ('cancelled','refunded')
               GROUP BY p.id ORDER BY qty DESC LIMIT 10""",
        ).fetchall()

        tier_dist = conn.execute(
            "SELECT tier, COUNT(*) AS n FROM customers GROUP BY tier"
        ).fetchall()

    ctx = _layout_ctx(request, page="reports")
    ctx.update({
        "daily_revenue": [{"date": k, "value": v / 100} for k, v in bucket.items()],
        "top_products": top_prods,
        "tier_dist": tier_dist,
    })
    return templates.TemplateResponse(request, "reports.html", ctx)


# v0.3：删掉了 /console-ai/... 路由群（那是字符串替换 hack）
# 现在用 ?ai=1 query param 切：
#   /console            → 普通版
#   /console?ai=1       → 带 AI 助手浮动聊天框
# 模板里 ai_mode = _is_ai(request)，菜单链接自动带上 ?ai=1 参数
