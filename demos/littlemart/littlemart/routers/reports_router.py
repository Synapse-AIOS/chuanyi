"""报表端点 —— 演示 chart 类各 subtype：

- GET /reports/today              → render.card    (metric variant：今日销售额，大数字+单位)
- GET /reports/daily-revenue      → render.chart   (line：近 14 天日销售)
- GET /reports/top-products       → render.chart   (bar：销量 Top 10)
- GET /reports/customer-tier      → render.chart   (pie：客户分层占比)
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Query

from littlemart.cy_ext import cy_ext
from littlemart.db import get_db

router = APIRouter(prefix="/reports", tags=["reports"])


@router.get(
    "/today",
    summary="今日销售额",
    description="一个数字 + 趋势 → render.card metric variant。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "card",
        "variant": "metric",
        "title": "今日销售额",
    },
    "x-cy-result-mapping": {
        "value": "$.revenue_cents",
        "format": "currency_cny_cents",
        "trend": "$.trend_pct",
        "subtitle": "$.subtitle",
    },
    "x-cy-test-prompts": [
        "今天卖了多少",
        "今日销售额",
        "今天营收怎么样",
        "今日成交多少",
    ],
})
async def today_revenue():
    today = datetime.now(timezone.utc).date()
    yesterday = today - timedelta(days=1)
    with get_db() as conn:
        today_total = conn.execute(
            "SELECT COALESCE(SUM(total_cents), 0) AS v FROM orders "
            "WHERE date(created_at) = ? AND status NOT IN ('cancelled', 'refunded')",
            (today.isoformat(),),
        ).fetchone()["v"]
        yest_total = conn.execute(
            "SELECT COALESCE(SUM(total_cents), 0) AS v FROM orders "
            "WHERE date(created_at) = ? AND status NOT IN ('cancelled', 'refunded')",
            (yesterday.isoformat(),),
        ).fetchone()["v"]
    trend = 0.0 if yest_total == 0 else (today_total - yest_total) / yest_total * 100
    return {
        "revenue_cents": today_total,
        "trend_pct": round(trend, 1),
        "subtitle": f"昨天 ¥{yest_total / 100:.2f}",
    }


@router.get(
    "/daily-revenue",
    summary="日销售曲线",
    description="近 N 天的日销售额 → 折线图。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "chart",
        "chart_type": "line",
        "title": "近 14 天日销售",
    },
    "x-cy-result-mapping": {
        "x_axis": "$.x_axis",
        "series": [
            {"name": "销售额（元）", "data_key": "$.values"},
        ],
    },
    "x-cy-test-prompts": [
        "看一下最近 14 天销售曲线",
        "近 30 天的销售趋势",
        "画个销售折线图",
        "最近一周日销额",
    ],
})
async def daily_revenue(days: int = Query(14, ge=1, le=90)):
    today = datetime.now(timezone.utc).date()
    since = today - timedelta(days=days - 1)
    with get_db() as conn:
        rows = conn.execute(
            """SELECT date(created_at) AS d, COALESCE(SUM(total_cents), 0) AS v
               FROM orders
               WHERE date(created_at) >= ? AND status NOT IN ('cancelled', 'refunded')
               GROUP BY date(created_at)
               ORDER BY d""",
            (since.isoformat(),),
        ).fetchall()
    bucket = {(since + timedelta(days=i)).isoformat(): 0 for i in range(days)}
    for r in rows:
        bucket[r["d"]] = r["v"]
    return {
        "x_axis": list(bucket.keys()),
        "values": [v / 100 for v in bucket.values()],
    }


@router.get(
    "/top-products",
    summary="销量 Top 商品",
    description="按销量排名前 10 → 柱图。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "chart",
        "chart_type": "bar",
        "title": "销量 Top 10 商品",
    },
    "x-cy-result-mapping": {
        "x_axis": "$.names",
        "series": [{"name": "销量", "data_key": "$.quantities"}],
    },
    "x-cy-test-prompts": [
        "销量 Top 10 商品",
        "卖最好的商品",
        "哪些商品最畅销",
        "热销 Top 20",
    ],
})
async def top_products(limit: int = Query(10, ge=1, le=50)):
    with get_db() as conn:
        rows = conn.execute(
            """SELECT p.name, SUM(oi.quantity) AS qty
               FROM order_items oi
               JOIN products p ON oi.product_id = p.id
               JOIN orders o ON oi.order_id = o.id
               WHERE o.status NOT IN ('cancelled', 'refunded')
               GROUP BY p.id
               ORDER BY qty DESC
               LIMIT ?""",
            (limit,),
        ).fetchall()
    return {
        "names": [r["name"] for r in rows],
        "quantities": [r["qty"] for r in rows],
    }


@router.get(
    "/customer-tier",
    summary="客户分层占比",
    description="客户按等级分布 → 饼图。",
)
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "chart",
        "chart_type": "pie",
        "title": "客户分层",
    },
    "x-cy-result-mapping": {
        "labels": "$.labels",
        "values": "$.values",
    },
    "x-cy-test-prompts": [
        "客户等级分布",
        "VIP 占多少",
        "客户都是什么等级的",
        "画个客户分层饼图",
    ],
})
async def customer_tier():
    with get_db() as conn:
        rows = conn.execute(
            "SELECT tier, COUNT(*) AS n FROM customers GROUP BY tier"
        ).fetchall()
    return {
        "labels": [r["tier"] for r in rows],
        "values": [r["n"] for r in rows],
    }
