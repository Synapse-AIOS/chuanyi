# LittleMart — ChuanYi 传译 Demo 系统

一个**真实可跑**的小型电商业务系统，用来完整演示 ChuanYi 的所有「传译」能力。

## 运行

```bash
cd demos/littlemart
pip install -r requirements.txt
python -m littlemart.app
# Server: http://localhost:9100
# OpenAPI: http://localhost:9100/openapi.json
# Docs:    http://localhost:9100/docs
```

首次启动会创建 `data.db`（sqlite3）并 seed 50 商品 + 30 客户 + 100 订单。

## 业务

| 实体 | 含义 |
|---|---|
| products | 商品 SKU + 库存 |
| customers | 客户（含 VIP 等级） |
| orders | 订单（pending → paid → shipped → delivered；可 refunded） |
| order_items | 订单明细 |
| refunds | 退款单 |
| inventory_movements | 库存出入库流水 |

## 端点 → ChuanYi 传译类型映射

每个端点在 OpenAPI 里都标了 `x-cy-*` 扩展，告诉 ChuanYi 该用哪种 Action 渲染：

| 端点 | 类型 | 演示 |
|---|---|---|
| `GET /products` | render.table | 商品列表（分页） |
| `GET /products/{id}` | render.card (kv) | 单个商品详情 |
| `GET /products/search` | render.table | 模糊搜索 |
| `POST /products` | interactive.form | 新建商品（form 弹窗） |
| `GET /customers/{id}` | render.card | 单个客户档案 |
| `GET /customers/{id}/page-url` | navigation.link | 跳转 CRM 页面 |
| `GET /orders` | render.table | 订单列表 |
| `GET /orders/{id}` | render.card | 订单详情（含明细） |
| `POST /orders/{id}/refund` | interactive.confirm + receipt | 退款（写操作要确认） |
| `POST /orders/{id}/ship` | interactive.confirm + receipt | 发货 |
| `GET /reports/today` | render.card (metric) | 今日销售额（数字+趋势） |
| `GET /reports/daily-revenue` | render.chart (line) | 近 14 天日销售线图 |
| `GET /reports/top-products` | render.chart (bar) | 销量 Top 10 柱图 |
| `GET /reports/customer-tier` | render.chart (pie) | 客户分层饼图 |
| `GET /inventory/low-stock` | render.table (alert) | 低库存预警 |
| `POST /inventory/restock` | interactive.form | 入库（form 录入） |

## 为什么是它

1. **真实业务**：商品/订单/客户/库存全套，比 hello-world 有意义
2. **覆盖全部 Action 类型**：6 大类 × 多个变体一次见齐
3. **支持复杂场景**：退款 → 多步 chain 演示；批量通知 VIP → forEach
4. **零外部依赖**：sqlite3 单文件，pip 一装就跑
5. **OpenAPI 完整**：直接导入 ChuanYi Console，不用手敲 schema

## AI 助手 Demo（v0.4）

`/console?ai=1` 打开后，右下角💬聊天气泡是一个**完整可演示的产品级 AI 助手**：

### 持久化（解决"切页面就丢消息"）

- **多会话**：所有聊天记录按"次"组织成多个会话，每个会话有独立的 `session_id`（ChuanYi 后端的会话上下文不会乱）
- **跨页面持久**：从「商品页」切到「订单页」消息不丢
- **跨浏览器持久**：关浏览器再开，记录还在
- **手动删除**：每条会话单独删，或一键清空所有
- **存储**：纯 `localStorage`，零后端依赖；schema 见 `_layout.html` 里 `KEY_*` 常量

### UI 两种模式

| 模式 | 触发 | 形态 |
|---|---|---|
| Mini | 默认 | 右下浮窗 480×680，单会话视图 |
| Max | 点头部 ⛶ | 居中 1200×85vh + 左侧会话列表 + 遮罩 |

切换状态本身也持久（下次打开还是上次的模式）。

### 其他细节

- 头部有 ＋（新建会话）/ ⛶（放大）/ ✕（关闭）三个操作
- 输入框 Enter 发送、Shift+Enter 换行、自适应高度（最多 120px）
- AI 回复打字机效果 + 流式 SSE 真实推流
- 16 种 Action 渲染成绿色卡片，点 details 看 JSON
- 页面感知 chips（💡）跟着当前页变，用过的 prompt 加 ✓
- 第一条用户消息自动当会话标题（截 18 字）
- 头像：用户 🧑 + 助手 🤖；颜色风格统一蓝紫渐变

### 怎么演示

1. 打开 http://localhost:9100/console?ai=1
2. 右下💬 → 问「今天卖了多少？」（看 metric 卡片）
3. 顶部菜单切到「订单管理」 → 消息还在
4. 点头部 ⛶ → 进入大窗模式 + 看到左侧会话列表
5. 点 ＋ 建第二个会话，问「列出最近 10 个订单」
6. 关浏览器 → 重开 → 一切都还在
7. hover 会话条目 → 点 ✕ 删单条，或左下 🗑 清空

详细开发指南见 `docs/v0.2/ChuanYi-传译开发指南-基于LittleMart.md`。
