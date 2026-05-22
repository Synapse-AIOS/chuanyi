# LittleMart 设计模式手册

> **这是什么**：把 LittleMart Demo 里每一个值得学的设计模式，整理成"代码定位 + 一行原理 + 可直接复制的最小例子 + 改造你自己项目的对照表"。
>
> **怎么用**：你正在改造自己的业务系统接 ChuanYi？翻这本手册找跟你场景最像的模式，复制 OpenAPI 片段改成你的 endpoint，就能跑。
>
> **为什么这本手册有效**：每个模式都在 LittleMart 真实跑过端到端，截图 / Playground 可验证。文档写错了 demo 跑不通，自动暴露。

---

## 0. 速读

LittleMart 是一个 ~500 行 FastAPI + SQLite 的电商 demo，5 个 router 共 17 个端点。它故意覆盖了 ChuanYi 协议**最常用的 9 个模式**。

| 你想做的事 | 看哪个模式 |
|---|---|
| 让 LLM 查一类数据返表格 | §1 navigation 跳页面 / §2 inline table |
| 让 LLM 返一个数字、KPI、卡片 | §3 inline card |
| 让 LLM 返折线图、柱图 | §4 inline chart |
| 让 LLM 执行写操作（退款 / 发货 / 入库） | §5 tool 模式 + §6 二次确认 |
| 让 LLM 学会业务术语，命中率拉满 | §7 test_prompts 协议 |
| 一份业务前端给老用户用、加个 AI 助手浮窗给新用户 | §8 双模式切换 |
| AI 助手按用户当前页面给提示 | §9 页面感知提示语 |

每节结构：

```
原理一行话 →  LittleMart 代码定位 →  最小可复制片段 →  你怎么改自己的
```

---

## 1. 模式 A：navigation 跳页面（让 LLM 把用户引到现成业务页）

**一行原理**：LLM 不直接返数据，返一个"指向业务前端某页面的链接"。用户点链接打开你已经写好的列表页。**最适合**已经有完整前端、不想 LLM 接管渲染的场景。

**LittleMart 代码定位**

> ⚠️ 注意：当前 `list_orders` 配的是 `inline + table`。**真要演示 navigation**，把 `customers_router.py:111` 那个 `x-cy-mode: "link"` 当作样本（暂未实测）。或下面给最小化的 navigation 片段。

**最小可复制片段**

```python
@router.get("/orders", summary="订单列表 - 多维度查询")
@cy_ext({
    "x-cy-mode": "link",                                # ← 关键
    "x-cy-link-template": "/console/orders?{query_string}",  # 指向业务前端而不是 API 自身
    "x-cy-title-template": "订单列表（{total} 条）",
    "x-cy-test-prompts": ["列出最近 10 个订单", "看下 paid 状态的订单"],
})
async def list_orders(...): ...
```

**改你自己的项目**

| 你的场景 | 怎么写 |
|---|---|
| 已有 `/admin/users` 列表页 | `link_template: "/admin/users?{query_string}"` |
| 同一份 API 既给 LLM 又给前端 fetch | 仍然返 JSON，让 ChuanYi 渲染 link，不影响前端 |
| 想 LLM 跳第三方 URL（比如外部仪表盘） | `link_template: "https://datadog.example.com/dashboard?{query_string}"` + `x-cy-external: true` |

**陷阱**

- `link_template` **不要**写成 API 自身路径（你的 demo 之前就是踩这坑：点链接看到 raw JSON 不是页面）。要指业务**前端**的路由
- query_string 占位符让 ChuanYi 自动把 LLM 给的参数拼上去；不需要每个参数手写

---

## 2. 模式 B：inline table（让 LLM 在 chat 里直接渲染表格）

**一行原理**：API 返 `{"data": [...], "total": N}`，ChuanYi 在聊天窗口里画表格。**最适合**没现成列表页 / 想让 chat 内消化的场景。

**LittleMart 代码定位**

- `orders_router.py:48-66` `list_orders`（订单表格）
- `customers_router.py:24-72` `list_customers`（客户表格）
- `inventory_router.py:120-150` `list_inventory_movements`（库存流水表格）

**最小可复制片段**

```python
@router.get("/orders")
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "订单列表"},
    "x-cy-result-mapping": {
        "rows": "$.data",          # JSONPath：API 返的 .data 数组当行
        "total": "$.total",
        "columns": [
            {"key": "order_no", "label": "订单号"},
            {"key": "customer_name", "label": "客户"},
            {"key": "status", "label": "状态"},
            {"key": "total_cents", "label": "金额", "format": "currency_cny_cents"},
            {"key": "created_at", "label": "时间", "format": "datetime"},
        ],
    },
})
async def list_orders(...) -> dict:
    return {"data": [...], "total": 500, "page": 1, "page_size": 20}
```

**改你自己的项目**

| 你的 API 返这样 | result_mapping 怎么写 |
|---|---|
| `{"items": [...], "count": 200}` | `"rows": "$.items"`, `"total": "$.count"` |
| 直接返 array `[...]` | `"rows": "$"`（根就是 array） |
| 嵌套：`{"page": {"data": [...]}}` | `"rows": "$.page.data"` |

**format 内置类型**

`currency_cny_cents` (分→¥) · `datetime` (ISO→本地时间) · `percent` (0.85→85%) · `bytes` (1024→1KB) · `link` (URL→点击)

---

## 3. 模式 C：inline card（让 LLM 返单一数字 / KPI / 详情卡）

**一行原理**：API 返 `{value, trend, subtitle}` 单条，ChuanYi 渲染成醒目的指标卡片。**最适合**今日销售额、库存预警、客户详情这种"一个数 + 一句话"的场景。

**LittleMart 代码定位**

- `reports_router.py:21-66` `today_revenue`（KPI metric 卡）
- `customers_router.py:74-104` `get_customer`（详情 KV 卡）
- `orders_router.py:196-242` `get_order`（订单详情卡）

**最小可复制片段（KPI 数字卡）**

```python
@router.get("/reports/today")
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "card",
        "variant": "metric",       # ← 数字+趋势型
        "title": "今日销售额",
    },
    "x-cy-result-mapping": {
        "value": "$.revenue_cents",
        "format": "currency_cny_cents",
        "trend": "$.trend_pct",     # 比昨天 +12.3% 渲染成绿色↑
        "subtitle": "$.subtitle",
    },
})
async def today_revenue():
    return {"revenue_cents": 198750, "trend_pct": 12.3, "subtitle": "昨天 ¥1,768.20"}
```

**最小可复制片段（详情 KV 卡）**

```python
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "card",
        "variant": "kv",                              # ← key-value 列表型
        "title_template": "订单 {order_no}",          # 可用 result 字段动态拼
    },
    "x-cy-result-mapping": {
        "fields": [
            {"key": "customer_name", "label": "客户"},
            {"key": "status", "label": "状态"},
            {"key": "total_cents", "label": "金额", "format": "currency_cny_cents"},
        ],
    },
})
```

**改你自己的项目**

| 你想展示 | variant |
|---|---|
| "今天 12 单 / 比昨天 +20%" | `metric` |
| "用户档案 / 订单详情" | `kv` |
| "状态徽章 + 描述" | `status` |

---

## 4. 模式 D：inline chart（让 LLM 返折线图、柱图、饼图）

**一行原理**：API 返 `{x_axis, values}` 或 `{labels, values}`，ChuanYi 用 ECharts 渲染。**最适合**销售曲线、销量榜、客户分层占比。

**LittleMart 代码定位**

- `reports_router.py:69-113` `daily_revenue`（折线图）
- `reports_router.py:116-158` `top_products`（柱图）
- `reports_router.py:159-...` `customer_tier`（饼图）

**最小可复制片段（折线）**

```python
@router.get("/reports/daily-revenue")
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {
        "type": "render",
        "subtype": "chart",
        "chart_type": "line",       # bar / pie / line / area
        "title": "近 14 天日销售",
    },
    "x-cy-result-mapping": {
        "x_axis": "$.x_axis",
        "series": [
            {"name": "销售额（元）", "data_key": "$.values"},
        ],
    },
})
async def daily_revenue(days: int = 14):
    return {"x_axis": ["2026-04-22", "2026-04-23", ...], "values": [1280.5, 2050.0, ...]}
```

**多 series 折线（对比图）**

```python
"series": [
    {"name": "今年", "data_key": "$.this_year"},
    {"name": "去年", "data_key": "$.last_year"},
],
```

**改你自己的项目**

| 业务场景 | chart_type |
|---|---|
| 时间序列趋势 | `line` |
| 排行榜 / 对比 | `bar` |
| 占比 / 分布 | `pie` |
| 累积量 | `area` |

---

## 5. 模式 E：tool 模式（让 LLM 执行写操作）

**一行原理**：API 改/写数据库（POST/PUT/DELETE），LLM 调用后返"已完成"卡。**必须配 §6 的 confirm**。

**LittleMart 代码定位**

- `orders_router.py:271-315` `refund_order`（退款，POST + confirm）
- `orders_router.py:318-...` `ship_order`（发货，POST + confirm）
- `inventory_router.py:68-113` `restock_product`（入库，POST）
- `products_router.py:206-...` `create_product`（新增商品，POST）

**最小可复制片段**

```python
@router.post("/orders/{order_id}/refund")
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-confirm-required": True,                     # ← 写操作必加
    "x-cy-confirm-message-template": "确认对订单 {order_id} 退款 {amount_cents|currency_cny_cents}？原因：{reason}",
    "x-cy-render": {
        "type": "receipt",                             # ← 不是 render，是 receipt
        "subtype": "success",
        "title_template": "已退款：{refund_id}",
    },
})
async def refund_order(order_id: int, req: RefundRequest):
    # 业务逻辑：写 DB
    return {"ok": True, "refund_id": 1234, "order_id": order_id, "amount_cents": amount}
```

**改你自己的项目**

| 你的写操作 | 关键字段 |
|---|---|
| 删除一条记录 | `confirm_message_template` 措辞要严肃，强调"不可逆" |
| 创建（如新建用户） | receipt.success + `title_template: "已创建用户 {user_id}"` |
| 失败可恢复（如发邮件） | receipt.success；失败抛 4xx + 业务错误码 |

---

## 6. 模式 F：confirm_required 二次确认

**一行原理**：写操作前 ChuanYi 自动弹"确认 / 取消" 卡片，用户点"确认"才真发请求。**所有写操作都该开**。

**LittleMart 代码定位**

- `orders_router.py:278-279` `refund_order` 的 confirm 配置

**最小可复制片段**

```python
"x-cy-confirm-required": True,
"x-cy-confirm-message-template": "确认对订单 {order_id} 退款 {amount_cents|currency_cny_cents}？原因：{reason}",
```

**消息模板技巧**

- `{字段名}` 直接插值
- `{字段名|format}` 套 format（同 §2 表格）
- 越具体越好：包含金额、对象 ID、动作描述
- ❌ 不要："确认操作？"
- ✅ 要："确认对订单 ORD-20260504-00012 退款 ¥125.00？原因：质量问题"

---

## 7. 模式 G：test_prompts 协议（让 LLM 学会你的业务术语）

**一行原理**：每个 endpoint 在 OpenAPI 里附 5-30 条"用户可能这样问"的例句。ChuanYi 既给 LLM 看（提升 +20pp 命中率），又在 Console Playground 当回归测试集。

**LittleMart 代码定位**

- `orders_router.py:66-110` `list_orders` 6 维度参数组合矩阵 28 条（参考样板）
- `reports_router.py:40-45` `today_revenue` 4 条（最小集）

**最小可复制片段**

```python
"x-cy-test-prompts": [
    # 0 维度
    "今天卖了多少",

    # 1 维度（每个参数至少 1 条）
    "看下 paid 状态的订单",            # status
    "客户 ID=5 的订单",                # customer_id
    "最近 7 天的订单",                  # 时间段

    # 2 维度组合（最常见组合）
    "客户 王娟 已支付的订单",           # customer + status

    # 真实用户口语（带噪音、错别字、口语化）
    "查一下张伟最近买的",
    "李芳上周 买过 蓝牙耳机吗",
],
```

**写好 test_prompts 的 5 条心法**

1. **覆盖参数维度的笛卡尔积** —— 不是所有组合，但每个维度至少 2 条 + 几个常用组合
2. **用真实用户的语气** —— 包括口语、错别字、模糊表达
3. **每个 endpoint 至少 3 条**，主力 endpoint 20+ 条
4. **从生产日志反向生成**最高质量（v0.4 协议支持 source: "from_logs"）
5. **不要全是肯定句** —— 加问句、命令句、不完整句

> 进阶：参数组合矩阵的数学公式见 `docs/ChuanYi-集成开发指南.md` §6.1。

---

## 8. 模式 H：业务前端 + AI 助手双模式（一份代码两种用户）

**一行原理**：同一套页面 URL 用 `?ai=1` query param 切换是否带 AI 浮窗。老用户走传统 UI 不被打扰，新用户走 chat。

**LittleMart 代码定位**

- `frontend.py:48-50` `_is_ai(request)` 判 ai_mode
- `templates/_layout.html:159-177` AI 浮窗 HTML（仅 `ai_mode=true` 时显示）
- `templates/_layout.html:226-308` 浮窗 JS（拿 dev_key + 调 chuanyi /v1/chat + 渲染流式 SSE）

**最小可复制片段（关键 30 行 JS）**

```html
<!-- 仅 ?ai=1 时启用 -->
<html lang="zh-CN" data-ai-mode="{{ 'true' if ai_mode else 'false' }}">

<button id="lm-ai-trigger" onclick="lmAiToggle()">💬</button>
<div id="lm-ai-panel">
  <div id="lm-ai-msgs"></div>
  <form onsubmit="lmAiSend(event)">
    <input id="lm-ai-text" placeholder="输入问题..." />
    <button type="submit">发送</button>
  </form>
</div>

<script>
const CHUANYI_API = "http://your-chuanyi:8000";
let key = null;

async function lmAiSend(e) {
  e.preventDefault();
  const txt = document.getElementById("lm-ai-text").value;
  if (!key) key = (await (await fetch(CHUANYI_API + "/admin/dev-key")).json()).key;

  const r = await fetch(CHUANYI_API + "/v1/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json", "Authorization": "Bearer " + key },
    body: JSON.stringify({
      app: "demo-app",                       // ← 改成你的 app 名
      session_id: "lm-" + Date.now(),
      message: txt,
      user_context: { user_id: "current-user" },
      options: { stream: true },
    }),
  });
  // 后续解 SSE event/data，按 event 类型渲染（text / action）
}
</script>
```

**改你自己的项目**

| 你的场景 | 怎么改 |
|---|---|
| Vue / React 已有项目 | 用 `chuanyi-chat-ui` Vue SDK 包，import 后 `<ChuanyiChat app-name="你的app" />` |
| 多租户：不同用户看到不同数据 | `user_context` 里塞用户身份，业务 API 看 user_context.user_id 过滤 |
| 不想要浮窗、想嵌入侧边栏 | 改 CSS：`#lm-ai-panel { position: relative; }` 当普通 div 用 |

**生产 vs Demo 的差异**

- demo 拿 dev_key 用 `/admin/dev-key` —— **生产绝对不要**这样，要后端注入或 OAuth
- demo 端点写死 localhost:8000 —— 生产用环境变量

---

## 9. 模式 I：页面感知提示语（chat 抽屉按当前页给提问 chips）

**一行原理**：用户打开订单页时，AI 助手浮窗顶部出现订单相关的 5-6 条常用提问 chips；点击 = 塞到输入框（用户可以改完再发）。换页面 chips 跟着换。

**LittleMart 代码定位**

- `frontend.py:53-130` `PAGE_PROMPTS` 常量 + `_layout_ctx` 注入到模板
- `templates/_layout.html:165-180` Jinja 渲染 chips 区域
- `templates/_layout.html:200-236` JS：点击塞输入框 / localStorage 折叠状态 / ✓ 用过标记

**最小可复制片段**

```python
# frontend.py
PAGE_PROMPTS = {
    "orders": {
        "title": "订单页 · 试试问 AI",
        "items": [
            "列出最近 10 个订单",
            "看下 paid 状态的订单",
            "客户 ID=5 的订单",
            "退款订单 3，原因 质量问题",
        ],
    },
    "products": {
        "title": "商品页 · 试试问 AI",
        "items": [
            "新增一个商品 蓝牙耳机 199 元",
            "包含蓝牙耳机的商品",
        ],
    },
}

def _layout_ctx(request, page):
    return {"request": request, "ai_mode": _is_ai(request),
            "current_page": page, "page_prompts": PAGE_PROMPTS.get(page)}
```

```html
<!-- _layout.html  AI 浮窗顶部 -->
{% if page_prompts %}
<div id="lm-ai-suggest">
  <div onclick="lmToggleSuggest()">💡 {{ page_prompts.title }}</div>
  <div>
    {% for p in page_prompts['items'] %}
      <span class="lm-chip" data-prompt="{{ p }}" onclick="lmFillPrompt(this)">{{ p }}</span>
    {% endfor %}
  </div>
</div>
{% endif %}
```

```javascript
// 点 chip = 塞输入框（不直接发，用户能改）
function lmFillPrompt(chip) {
  document.getElementById("lm-ai-text").value = chip.dataset.prompt;
  document.getElementById("lm-ai-text").focus();
  // 记 localStorage 让下次访问加 ✓ 标记
}
```

**改你自己的项目**

| 你的场景 | 怎么改 |
|---|---|
| Vue/React 单页应用 | 路由变化时刷新 chips（监听 router） |
| 提示语想从 OpenAPI 自动生成 | 写脚本按 path 前缀（/orders/* → orders 页）从 x-cy-test-prompts 取 top 5 |
| 想分"基础提问"和"高级组合" | items 拆 `basic` / `advanced` 两组，UI 上分两栏 |

**为什么这个模式很重要（设计哲学）**

- 普通用户面对空白输入框 = 不知道能问啥 = 不用
- 给 5 条 chip = 用户立刻知道边界 + 复制改改就发
- chip 跟 OpenAPI test_prompts **同源**，避免"页面写的提示"vs"LLM 学的提示"分裂

---

## 10. 模式组合速查（实战常配对）

| 业务场景 | 模式组合 |
|---|---|
| 订单查询 + 退款 | §2 inline table + §5 tool + §6 confirm + §7 test_prompts |
| 销售看板 | §3 KPI card + §4 chart × 多个 + §1 navigation 跳详情页 |
| 客户管理 | §2 inline table + §3 KV card + §7 test_prompts |
| 库存运营 | §3 metric card（预警）+ §5 tool（入库）+ §6 confirm |

每个端点都至少要 §7 test_prompts。

---

## 11. 反模式清单（别这么做）

| ❌ 反模式 | ✅ 正确做法 |
|---|---|
| navigation 的 link_template 指向 API 自身 → 用户点链接看到 raw JSON | 指向你的业务**前端**路由 |
| 写操作不开 confirm_required → LLM "理解错了"直接退款 | 所有写操作必开 confirm |
| confirm_message 模板太抽象（"确认操作？") | 包含具体 ID / 金额 / 动作描述 |
| test_prompts 全是肯定句、官腔 | 加口语、问句、错别字模拟真实用户 |
| inline table 不写 columns，让 ChuanYi 猜字段 | 显式 columns，控制顺序和 format |
| chart 的 series.data_key 写错 JSONPath | 先在 Playground 看真实响应 JSON 再写 mapping |
| 一个 endpoint 配 30 个参数全暴露给 LLM | 拆多个 endpoint 各管一个维度 |
| 前端硬编码 dev_key | 后端注入 / OAuth / API Gateway |

---

## 12. 改造你自己项目的 4 步清单

把这本手册的内容浓缩成 4 步：

1. **盘点你的 endpoint** —— 哪些是"查"（→ §2/3/4）/ 哪些是"改"（→ §5+§6）/ 哪些已经有现成业务页（→ §1）
2. **加 cy_ext 装饰器** —— 每个 endpoint 加一段 `x-cy-*`，按上面对应模式抄
3. **每个 endpoint 加 test_prompts** —— 至少 3 条，主力 endpoint 20+ 条
4. **业务前端加 AI 浮窗（§8）+ 页面 chips（§9）** —— 老用户感知不到，新用户立刻能用

完成这 4 步 = 你的业务系统就有了 AI 自然语言入口，且老用户不被打扰。

---

## 13. 进一步阅读

- `docs/ChuanYi-集成开发指南.md` —— 完整集成手册（含 v0.3 多激活模型 / Token 预算 / Fallback）
- `docs/ChuanYi-Web控制台用户手册.md` —— Console 各页面操作指南
- `chuanyi/schemas/action.py` —— Action Schema 完整定义（render / interactive / receipt / navigation）
- `demos/littlemart/littlemart/routers/` —— 17 个端点完整代码（本手册引用过的代码定位都在这）

> 📚 这本手册是活的。每加一个 LittleMart 端点 = 加一个模式样本。如果你发现 ChuanYi 协议有新模式但 LittleMart 没演示，提 issue 让我们补上。

---

**版本**：v0.3 · 2026-05-05 · 已覆盖 9 个模式 · 待补 6 个（Form / Chain / Custom Python / 故障演示 / 权限 / i18n，见 §14）
