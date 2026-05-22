"""ChuanYi quickstart 样例 OpenAPI（pet-store 风格）。

覆盖 16 种 Action 中的代表性子集：
- link 模式：跳转客户/订单详情（Link / Embed）
- inline 模式 + chart_mapping：销售柱状图、订单表格
- inline 模式 + CRE：今日订单 metric card
- tool 模式 + http_proxy + confirm：删除订单（带 ConfirmAction）
- tool 模式 + chain：批量通知客户（ProgressAction + ReceiptAction）
"""

from __future__ import annotations

SAMPLE_OPENAPI_YAML = """\
openapi: 3.0.3
info:
  title: ChuanYi Demo Mock API
  version: "1.0.0"
  description: |
    ChuanYi 自带的演示业务 API。
    不是真实业务，所有数据都是内存里编的。

servers:
  - url: http://localhost:9100

paths:
  # ── link 模式：跳转客户档案 ────────────────────────────
  /customers/{id}:
    get:
      operationId: openCustomer
      summary: 打开客户档案
      description: 跳转到客户档案页（不调 API，直接拼 URL）。
      x-chuanyi-mode: link
      x-chuanyi-link-template: "/customers/{id}"
      x-chuanyi-open-in: new_tab
      x-chuanyi-title: "客户档案"
      parameters:
        - name: id
          in: path
          required: true
          schema: {type: string}

  # ── inline + chart：月度销售 ────────────────────────────
  /stats/sales/monthly:
    get:
      operationId: getMonthlySales
      summary: 查询月度销售柱状图
      description: 返回最近 6 个月的销售总额。
      x-chuanyi-mode: inline
      x-chuanyi-render: chart
      x-chuanyi-chart-type: bar
      x-chuanyi-title: "月度销售"
      x-chuanyi-summary-path: "$.summary"
      x-chuanyi-chart-mapping:
        x_axis_data: "$.data[*].month"
        series:
          - name: "销售额（万元）"
            data: "$.data[*].amount"

  # ── inline + table：订单列表 ────────────────────────────
  /orders:
    get:
      operationId: listOrders
      summary: 查询订单列表
      x-chuanyi-mode: inline
      x-chuanyi-render: table
      x-chuanyi-title: "订单列表"
      x-chuanyi-chart-mapping:
        rows: "$.rows"
        columns:
          - {key: id, label: 订单号}
          - {key: customer_name, label: 客户}
          - {key: amount, label: 金额, align: right}
          - {key: status, label: 状态}
          - {key: created_at, label: 创建时间}
        pagination:
          page: "$.page"
          page_size: "$.page_size"
          total: "$.total"
      parameters:
        - {name: status, in: query, schema: {type: string}}
        - {name: page, in: query, schema: {type: integer, default: 1}}

  # ── inline + card（CRE 信封）：今日订单 metric ───────────
  /stats/today:
    get:
      operationId: getTodayStats
      summary: 今日订单数 + 同比
      description: 后端用 CRE 信封自描述返回，免去 chart_mapping 配置。
      x-chuanyi-mode: inline
      x-chuanyi-cre: true

  # ── tool + http_proxy + confirm：删除订单 ────────────────
  /orders/{id}:
    delete:
      operationId: deleteOrder
      summary: 删除订单
      description: 高危操作，必须确认。
      x-chuanyi-mode: tool
      x-chuanyi-executor: http_proxy
      x-chuanyi-allow-delete: true
      x-chuanyi-confirm: required
      x-chuanyi-executor-config:
        confirm:
          body: "确认删除订单 {{id}}？此操作不可撤销。"
          variant: danger
      parameters:
        - name: id
          in: path
          required: true
          schema: {type: string}

  # ── tool + chain：批量发送通知 ───────────────────────────
  /notifications/batch:
    post:
      operationId: notifyCustomers
      summary: 批量通知客户（多步 chain 演示）
      x-chuanyi-mode: tool
      x-chuanyi-executor: chain
      x-chuanyi-title: "批量通知"
      x-chuanyi-executor-config:
        show_progress: true
        steps:
          - name: fetch_recipients
            method: GET
            url: "{base_url}/customers/segment/{segment}"
            extract:
              count: "$.count"
          - name: send_emails
            method: POST
            url: "{base_url}/email/bulk"
            body:
              segment: "{{segment}}"
              message: "{{message}}"
        on_complete:
          summary_template: "已向 {{count}} 位 {{segment}} 客户发送通知"
      requestBody:
        required: true
        content:
          application/json:
            schema:
              type: object
              required: [segment, message]
              properties:
                segment: {type: string, description: 客户分群}
                message: {type: string, description: 通知内容}
"""


# ============================================================================
# Mock server 数据生成（同源 + 同 OpenAPI）
# ============================================================================


def mock_data(path: str, query: dict, body: dict | None) -> tuple[int, dict]:
    """根据 path + query 返回 mock 响应（status, json）。"""
    import datetime
    import random

    if path.startswith("/customers/") and "/" in path[11:]:
        # /customers/{id}/...
        return _customer_subpath(path, query)
    if path.startswith("/customers/"):
        cid = path.split("/")[-1]
        return 200, {
            "id": cid,
            "name": f"客户-{cid}",
            "segment": random.choice(["VIP", "普通", "新用户"]),
            "email": f"c{cid}@example.com",
        }

    if path == "/stats/sales/monthly":
        months = ["1月", "2月", "3月", "4月", "5月", "6月"]
        data = [{"month": m, "amount": random.randint(80, 200)} for m in months]
        return 200, {
            "summary": f"近 6 个月总销售约 {sum(d['amount'] for d in data)} 万元",
            "data": data,
        }

    if path == "/orders":
        rows = [
            {
                "id": f"ORD-{1000 + i}",
                "customer_name": f"客户-{i}",
                "amount": random.randint(100, 5000),
                "status": random.choice(["paid", "pending", "shipped"]),
                "created_at": "2026-05-01",
            }
            for i in range(8)
        ]
        return 200, {
            "rows": rows,
            "page": int(query.get("page", 1)),
            "page_size": 10,
            "total": 120,
        }

    if path == "/stats/today":
        # CRE envelope demo
        prev = random.randint(80, 110)
        cur = prev + random.randint(-15, 25)
        return 200, {
            "chuanyi": {
                "render": "card",
                "variant": "metric",
                "title": "今日订单",
            },
            "data": {
                "value": cur,
                "unit": "笔",
                "trend": {
                    "direction": "up" if cur >= prev else "down",
                    "value": f"{(cur - prev) / max(prev, 1) * 100:+.1f}%",
                    "compared_to": "昨日",
                },
            },
        }

    if path.startswith("/orders/") and len(path) > len("/orders/"):
        return 200, {"message": f"订单 {path.split('/')[-1]} 已删除"}

    if path == "/notifications/batch":
        seg = (body or {}).get("segment", "?")
        return 200, {"sent": True, "segment": seg}

    return 404, {"error": f"path {path} 不存在"}


def _customer_subpath(path: str, query: dict) -> tuple[int, dict]:
    if path.startswith("/customers/segment/"):
        seg = path.split("/")[-1]
        return 200, {"segment": seg, "count": 42}
    if path == "/email/bulk":
        return 200, {"sent": True}
    return 404, {"error": f"path {path} 不存在"}
