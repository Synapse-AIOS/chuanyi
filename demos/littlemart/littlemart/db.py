"""SQLite schema + seed。

SQLite 选型理由：
- 单文件零依赖，pip install 后直接跑
- 演示足够：商品/客户/订单/退款/库存
- 真实生产可平滑替换为 PostgreSQL

设计原则：
- 金额用 cents（整数）避免浮点
- 时间统一 UTC ISO-8601 字符串
- 状态字段用枚举字符串（不用 INT enum，便于 LLM 阅读）
"""

from __future__ import annotations

import random
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path

DB_PATH = Path(__file__).resolve().parent.parent / "data.db"


@contextmanager
def get_db():
    """以 contextmanager 形式拿 sqlite 连接。"""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row  # dict-like rows
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
    finally:
        conn.close()


SCHEMA = """
CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    sku TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    category TEXT NOT NULL,
    price_cents INTEGER NOT NULL,
    stock INTEGER NOT NULL DEFAULT 0,
    description TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    phone TEXT,
    email TEXT,
    tier TEXT NOT NULL DEFAULT 'normal',  -- normal / silver / gold / vip
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_no TEXT UNIQUE NOT NULL,
    customer_id INTEGER NOT NULL REFERENCES customers(id),
    status TEXT NOT NULL DEFAULT 'pending',  -- pending/paid/shipped/delivered/refunded/cancelled
    total_cents INTEGER NOT NULL,
    created_at TEXT NOT NULL,
    paid_at TEXT,
    shipped_at TEXT,
    delivered_at TEXT
);

CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id) ON DELETE CASCADE,
    product_id INTEGER NOT NULL REFERENCES products(id),
    quantity INTEGER NOT NULL,
    unit_price_cents INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS refunds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    order_id INTEGER NOT NULL REFERENCES orders(id),
    reason TEXT,
    amount_cents INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS inventory_movements (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    product_id INTEGER NOT NULL REFERENCES products(id),
    delta INTEGER NOT NULL,             -- +N 入库；-N 出库
    reason TEXT,                        -- restock / order_paid / refund / manual
    related_order_id INTEGER,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(status);
CREATE INDEX IF NOT EXISTS idx_orders_customer ON orders(customer_id);
CREATE INDEX IF NOT EXISTS idx_orders_created ON orders(created_at);
CREATE INDEX IF NOT EXISTS idx_products_category ON products(category);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_schema():
    with get_db() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def is_empty() -> bool:
    with get_db() as conn:
        n = conn.execute("SELECT COUNT(*) AS n FROM products").fetchone()["n"]
        return n == 0


def seed():
    """填充演示数据：2000 商品 + 2000 客户 + 2000 订单（约 6000 明细）+ 库存流水。

    设计：
    - 商品名 + 分类 + 描述都贴近真实电商，便于 LLM 看着像
    - 客户姓名用 30 个姓氏 + 30 个名字组合
    - 订单时间分布在过去 30 天，便于报表演示
    - 状态分布合理（pending/paid 少，delivered 多）

    幂等：DB 非空时直接返回（删 data.db 即可重新初始化）。
    """
    if not is_empty():
        return

    N_PRODUCTS = 2000
    N_CUSTOMERS = 2000
    N_ORDERS = 2000

    rng = random.Random(42)  # 确定性
    now = datetime.now(timezone.utc)

    # ─── 真实化的演示数据 ───
    PRODUCT_TEMPLATES = {
        "数码": [
            "蓝牙耳机", "无线鼠标", "机械键盘", "充电宝", "USB-C 数据线",
            "折叠键盘", "降噪耳机", "智能手表", "蓝牙音箱", "投影仪",
            "VR 头显", "电竞鼠标垫", "笔记本支架", "数字时钟", "摄像头",
        ],
        "服饰": [
            "纯棉 T 恤", "羊毛大衣", "牛仔裤", "运动卫衣", "羽绒服",
            "皮带", "丝质围巾", "针织毛衣", "休闲皮鞋", "棒球帽",
            "工装裤", "亚麻衬衫", "高领毛衣", "雪地靴", "厚袜子",
        ],
        "食品": [
            "云南普洱茶", "进口牛奶", "意大利面", "黑巧克力", "冷压橄榄油",
            "藏式酥油", "低糖燕麦片", "蓝莓果酱", "新疆核桃", "土耳其蜂蜜",
            "墨西哥辣酱", "法式饼干", "日本酱油", "韩国泡菜", "希腊酸奶",
        ],
        "图书": [
            "原则", "非暴力沟通", "人类简史", "深度工作", "刻意练习",
            "原生家庭", "稀缺", "认知觉醒", "毛选第一卷", "世界尽头与冷酷仙境",
            "活法", "费曼物理学讲义", "宇宙尽头的餐馆", "三体", "失明症漫记",
        ],
        "家居": [
            "记忆棉枕头", "亚麻床品", "竹炭收纳盒", "陶瓷花瓶", "实木餐桌",
            "羊毛地毯", "玻璃水壶", "空气净化器", "加湿器", "无线扫地机",
            "香薰蜡烛", "羽绒被", "硅藻泥脚垫", "藤编椅", "落地灯",
        ],
    }

    SURNAMES = ["王", "李", "张", "刘", "陈", "杨", "黄", "赵", "吴", "周",
                "徐", "孙", "马", "朱", "胡", "郭", "何", "高", "林", "罗",
                "郑", "梁", "谢", "宋", "唐", "韩", "冯", "邓", "曹", "彭"]
    GIVEN_NAMES = ["伟", "芳", "娜", "敏", "静", "丽", "强", "磊", "军", "洋",
                   "勇", "艳", "杰", "娟", "涛", "明", "超", "秀英", "霞", "平",
                   "刚", "桂英", "晨", "瑶", "梓涵", "子轩", "宇航", "诗涵", "语桐", "若曦"]

    EMAIL_DOMAINS = ["qq.com", "163.com", "gmail.com", "outlook.com", "126.com"]

    # 状态权重分布（更真实）
    STATUS_WEIGHTS = [
        ("pending", 5),       # 5%
        ("paid", 10),         # 10%
        ("shipped", 15),      # 15%
        ("delivered", 50),    # 50% 大部分已送达
        ("refunded", 8),      # 8%
        ("cancelled", 12),    # 12%
    ]

    def weighted_pick(weights):
        total = sum(w for _, w in weights)
        r = rng.uniform(0, total)
        upto = 0
        for k, w in weights:
            upto += w
            if upto >= r:
                return k
        return weights[-1][0]

    with get_db() as conn:
        # ─── products ───
        for i in range(1, N_PRODUCTS + 1):
            cat = rng.choice(list(PRODUCT_TEMPLATES.keys()))
            base_name = rng.choice(PRODUCT_TEMPLATES[cat])
            # 加变体让名字不重
            variant = rng.choice(["旗舰版", "经典款", "限量版", "Pro", "Lite", "迷你款", "豪华礼盒", "家庭装", "新品", ""])
            name = f"{base_name}-{variant}-{i:04d}".rstrip("-").replace("--", "-")
            sku = f"SKU-{cat[0]}{i:05d}"
            # 价格按品类有合理区间
            price_range = {
                "数码": (4900, 39900), "服饰": (2900, 19900),
                "食品": (1900, 12900), "图书": (1900, 9900),
                "家居": (3900, 49900),
            }[cat]
            price = rng.randint(*price_range)
            stock = rng.choice([0, 0, 5, 12] + list(range(20, 300, 17)))  # 部分低库存
            desc = f"{name}，{cat}类目精选商品。"
            created = (now - timedelta(days=rng.randint(30, 365))).replace(microsecond=0).isoformat()
            conn.execute(
                "INSERT INTO products (sku, name, category, price_cents, stock, description, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?)",
                (sku, name, cat, price, stock, desc, created),
            )

        # ─── customers ───
        # 等级分布：normal 70% / silver 15% / gold 10% / vip 5%
        tier_weights = [("normal", 70), ("silver", 15), ("gold", 10), ("vip", 5)]
        for i in range(1, N_CUSTOMERS + 1):
            sn = rng.choice(SURNAMES)
            gn = rng.choice(GIVEN_NAMES)
            full = f"{sn}{gn}"
            tier = weighted_pick(tier_weights)
            phone = f"1{rng.choice([3, 5, 7, 8, 9])}{rng.randint(100000000, 999999999)}"
            email_user = f"{sn.lower()}{i:04d}"
            email = f"{email_user}@{rng.choice(EMAIL_DOMAINS)}"
            created = (now - timedelta(days=rng.randint(0, 730))).replace(microsecond=0).isoformat()
            conn.execute(
                "INSERT INTO customers (name, phone, email, tier, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (full, phone, email, tier, created),
            )

        # ─── orders ───
        for i in range(1, N_ORDERS + 1):
            cust = rng.randint(1, N_CUSTOMERS)
            n_items = rng.randint(1, 5)
            total = 0
            days_ago = rng.randint(0, 29)  # 近 30 天
            ts = now - timedelta(days=days_ago, hours=rng.randint(0, 23), minutes=rng.randint(0, 59))
            order_no = f"ORD-{ts.strftime('%Y%m%d')}-{i:05d}"
            created = ts.replace(microsecond=0).isoformat()
            stat = weighted_pick(STATUS_WEIGHTS)

            paid_at = None
            shipped_at = None
            delivered_at = None
            if stat in ("paid", "shipped", "delivered", "refunded"):
                paid_at = (ts + timedelta(minutes=rng.randint(1, 30))).replace(microsecond=0).isoformat()
            if stat in ("shipped", "delivered", "refunded"):
                shipped_at = (ts + timedelta(hours=rng.randint(2, 24))).replace(microsecond=0).isoformat()
            if stat in ("delivered", "refunded"):
                delivered_at = (ts + timedelta(days=rng.randint(2, 7))).replace(microsecond=0).isoformat()

            cur = conn.execute(
                "INSERT INTO orders (order_no, customer_id, status, total_cents, created_at, paid_at, shipped_at, delivered_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (order_no, cust, stat, 0, created, paid_at, shipped_at, delivered_at),
            )
            order_id = cur.lastrowid

            for _ in range(n_items):
                pid = rng.randint(1, N_PRODUCTS)
                qty = rng.randint(1, 4)
                unit = conn.execute(
                    "SELECT price_cents FROM products WHERE id=?", (pid,)
                ).fetchone()["price_cents"]
                total += qty * unit
                conn.execute(
                    "INSERT INTO order_items (order_id, product_id, quantity, unit_price_cents) "
                    "VALUES (?, ?, ?, ?)",
                    (order_id, pid, qty, unit),
                )

            conn.execute("UPDATE orders SET total_cents=? WHERE id=?", (total, order_id))

            # 已支付的订单产生库存出库流水
            if stat in ("paid", "shipped", "delivered"):
                items = conn.execute(
                    "SELECT product_id, quantity FROM order_items WHERE order_id=?",
                    (order_id,),
                ).fetchall()
                for it in items:
                    conn.execute(
                        "INSERT INTO inventory_movements (product_id, delta, reason, related_order_id, created_at) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (it["product_id"], -it["quantity"], "order_paid", order_id, created),
                    )

        # ─── 一些手动入库流水（让 movements 数据丰富）───
        for _ in range(600):
            pid = rng.randint(1, N_PRODUCTS)
            qty = rng.randint(10, 100)
            t = (now - timedelta(days=rng.randint(0, 60))).replace(microsecond=0).isoformat()
            conn.execute(
                "INSERT INTO inventory_movements (product_id, delta, reason, created_at) "
                "VALUES (?, ?, ?, ?)",
                (pid, qty, "restock: 例行补货", t),
            )

        # ─── refunds: 给状态=refunded 的订单建退款单 ───
        refunded_orders = conn.execute(
            "SELECT id, total_cents, created_at FROM orders WHERE status='refunded'"
        ).fetchall()
        for o in refunded_orders:
            reasons = ["客户不满意", "商品质量问题", "发错货", "客户投诉服务", "尺寸不合适"]
            t = (datetime.fromisoformat(o["created_at"]) + timedelta(days=rng.randint(3, 10))).replace(microsecond=0).isoformat()
            conn.execute(
                "INSERT INTO refunds (order_id, reason, amount_cents, status, created_at) "
                "VALUES (?, ?, ?, 'success', ?)",
                (o["id"], rng.choice(reasons), o["total_cents"], t),
            )

        conn.commit()
