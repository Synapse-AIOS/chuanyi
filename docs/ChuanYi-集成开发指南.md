% ChuanYi 集成开发指南
% 给开发者的唯一权威文档（v0.3 起持续迭代，不再新增）
% 最后更新：2026-05-10（v0.4 收口 + v0.5 widget 协议）

> ⚠️ **v0.5 重大变更**：AI 助手集成方式从"业务方写代码"改为"业务方在 Console 配置 + 一行 `<script>`"。
> 见 §7 ChuanYi Widget。
>
> 业务方身份认证协议从 ChuanYi 验签 JWT 改为 **业务方自签自验的 e-context opaque blob**。
> ChuanYi 不再持有任何业务方 JWT 公钥，只透传。详见 [`docs/v0.5-widget-设计.md` · 附录 A](./v0.5-widget-设计.md#附录-a认证与权限协议详解)。

---

# 阅读指南

| 你是 | 读哪几章 |
|---|---|
| 第一次接 ChuanYi | 1, 2, 4, 5, 9 |
| 写自己业务的 OpenAPI | 2, 3, 4, 5 |
| 想用 AI 辅助 / 反向生成 prompts | 6 |
| 接 chat widget 到自己前端 | 7 |
| 部署到生产 | 8, 9 |
| 自定义 LLM 适配器 / 内置执行器 | 10 |

---

# 1. ChuanYi 是什么 / 30 秒看懂

ChuanYi 把传统业务系统的 HTTP API 套上"对话能力"。终端用户用自然语言提问，ChuanYi 自动调你的业务 API，把结果以**卡片 / 表格 / 表单 / 跳转链接**等形式呈现给前端。

**最少集成成本**：3 步 + 50 分钟。

```
┌──────────────────┐         ┌──────────────────┐        ┌──────────────────┐
│  你的业务系统     │ HTTP    │   ChuanYi 中间件  │  SSE   │  你的前端 +      │
│  (任何语言)       │ ◄────►  │   8000 + 5173    │ ◄────► │  ChuanYi widget │
│                  │         │                  │        │                  │
│  暴露 OpenAPI    │         │  解析 / 路由 /    │        │  渲染 Action     │
│  + x-cy-* 扩展   │         │  鉴权 / 审计      │        │                  │
└──────────────────┘         └──────────────────┘        └──────────────────┘
```

---

# 2. 集成前后对比（实例：LittleMart 小电商）

`demos/littlemart/` 是个 500 条数据 / 表的真实小电商，端口 9100，有自己业务前端。

```
┌─ 集成前（普通版 /console） ──┐    ┌─ 集成后（AI 助手版 /console?ai=1）─┐
│  侧边栏：                    │    │  侧边栏（菜单加 [AI] 标签）：        │
│  - 仪表盘                    │    │  - 仪表盘 [AI]                      │
│  - 商品管理                  │    │  - 商品管理 [AI]                    │
│  - 客户管理                  │    │  - 客户管理 [AI]                    │
│  - 订单管理                  │    │  - 订单管理 [AI]                    │
│  - 数据报表                  │    │  - 数据报表 [AI]                    │
│                              │    │                                      │
│            （无聊天框）       │    │              ┌─────────┐ 💬          │
│                              │    │              │AI 助手  │              │
│                              │    │              │ ...     │              │
│                              │    │              └─────────┘              │
└──────────────────────────────┘    └──────────────────────────────────────┘
   /console (port 9100)                 /console?ai=1 (port 9100, 同一路由)
```

**关键观察**：业务页面**完全不变**，AI 版只是右下角浮动一个聊天按钮 + 菜单加 `[AI]` 标识 + 顶部模式徽章。

---

# 3. Step-by-Step 集成（开发者视角）

## Step 1：让你的 HTTP API 暴露 OpenAPI

ChuanYi 通过 OpenAPI 文档"理解"你的系统能做什么。**OpenAPI 是 ChuanYi 集成的唯一硬要求**。

```python
# FastAPI 自动从 Pydantic 模型生成 OpenAPI（最省事）
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="My ERP API", version="1.0.0")

class Order(BaseModel):
    id: int
    order_no: str
    status: str
    total_cents: int

@app.get(
    "/orders",
    summary="列出订单",                          # ← 给 LLM 看的一句话
    description="按状态过滤、分页返回订单列表",   # ← 详细
)
async def list_orders(status: str | None = None, page: int = 1) -> list[Order]:
    ...
```

启动后访问 `http://localhost:9100/openapi.json`，FastAPI 已经生成好完整文档。

> 📌 **任何能产出 OpenAPI 3.0 文档的语言/框架**都能集成 ChuanYi——Java Spring、Express、Django、Go 等。

## Step 2：给端点加 `x-cy-*` 扩展

OpenAPI 有了，但 LLM 不知道某个端点应该**渲染成什么**（表格？卡片？图表？）。用 `x-cy-*` 扩展告诉它：

```yaml
paths:
  /orders:
    get:
      operationId: list_orders
      summary: 列出订单
      x-cy-mode: inline                       # 内嵌渲染（不是跳链接）
      x-cy-render:
        type: render
        subtype: table
        title: 订单列表
      x-cy-result-mapping:
        rows: $.data
        columns:
          - { key: order_no, label: 订单号 }
          - { key: customer_name, label: 客户 }
          - { key: total_cents, label: 金额, format: currency_cny_cents }
          - { key: status, label: 状态 }
      x-cy-test-prompts:                      # ← v0.2 起强烈建议写
        - 列出最近 10 个订单
        - 看下 paid 状态的订单
        - 已发货的订单
```

LittleMart 在 Python 里用装饰器挂这些扩展（FastAPI 不会自动嵌任意 dict）：

```python
# demos/littlemart/littlemart/cy_ext.py
def cy_ext(extensions: dict) -> Callable:
    def deco(fn):
        existing = getattr(fn, "__cy_ext__", {}) or {}
        existing.update(extensions)
        fn.__cy_ext__ = existing
        return fn
    return deco

# 用法
@router.get("")
@cy_ext({
    "x-cy-mode": "inline",
    "x-cy-render": {"type": "render", "subtype": "table", "title": "订单列表"},
    "x-cy-result-mapping": {
        "rows": "$.data",
        "columns": [...],
    },
    "x-cy-test-prompts": ["列出最近 10 个订单", ...],
})
async def list_orders(...): ...
```

## Step 3：在 ChuanYi Console 导入 OpenAPI

**v0.3 简化为单页表单**，大部分情况只需填一个 URL：

1. `http://localhost:5173/apps/<你的 App>` → 右上【导入 OpenAPI】
2. 弹窗里只填一个字段：**OpenAPI URL** = `http://localhost:9100/openapi.json`
3. 点【一键导入】→ 完成

ChuanYi 自动做：
- 拉 OpenAPI 文档（容错：解析失败给具体错误）
- 自动推断 **Toolset 名**（从 URL host/path）
- 自动取 **Base URL**（OpenAPI 的 `servers[0]` 或 URL 同源）
- **默认全选** 所有 endpoints（除了 ignored）
- import 一次完成

### 我要精细控制怎么办（Toolset 名 / Base URL / 取消选某些 op）？

弹窗里展开 **「高级选项」** 折叠面板：
- 改 Toolset 名（默认从 URL 推断）
- 改 Base URL（默认 OpenAPI 的 servers[0]）
- 改超时秒数
- 看解析后的工具列表，**取消勾选不想暴露给 LLM 的端点**
- 看 warnings（OpenAPI 有缺陷时给提示）

### LittleMart Demo 接入示例（最常见）

启动 LittleMart 后终端会打印：

```
══════════════════════════════════════════════════════════════════════
🛒 LittleMart Demo 已启动
══════════════════════════════════════════════════════════════════════
  业务前端（普通版）    : http://localhost:9100/console
  业务前端（AI 助手版）  : http://localhost:9100/console?ai=1
  Swagger UI            : http://localhost:9100/docs

─── 接入 ChuanYi（Console → App 详情 → 导入 OpenAPI）───

  OpenAPI URL     : http://localhost:9100/openapi.json
  Base URL        : http://localhost:9100
  Toolset 名      : littlemart
  来源类型        : openapi_url   （远端拉取，60s 自动 refresh）

  注意：URL 用 .json（不是 .yaml）；用 localhost（不是 0.0.0.0）
══════════════════════════════════════════════════════════════════════
```

复制 `http://localhost:9100/openapi.json` 粘到 Console 弹窗 → 点【一键导入】。

### URL 写法常见错误

| ❌ 错 | 原因 | ✅ 对 |
|---|---|---|
| `http://0.0.0.0:9100/openapi.json` | `0.0.0.0` 是监听地址，不是访问地址 | `http://localhost:9100/openapi.json` |
| `http://localhost:9100/openapi.yaml` | FastAPI 默认 `.json`（YAML 路径不存在 → 404） | `http://localhost:9100/openapi.json` |
| `localhost:9100/openapi.json` | 缺协议头 → URL 解析失败 | 加 `http://` 前缀 |
| `https://localhost:9100/...` | 本地服务通常没 SSL | 用 `http://`，除非业务系统真有证书 |

### 远端 URL 还是粘贴内容？

| 场景 | 推荐 |
|---|---|
| 开发态、本地业务系统在跑 | **URL**（自动 60s 刷新，业务改了 ChuanYi 自动捡） |
| 生产态、业务系统部署在内网不可达 | **粘贴内容** |
| 离线分发 / 一次性 demo | **粘贴内容** |

## Step 4：去 Playground 验证

`http://localhost:5173/playground` → 选 App → 输入"列出最近 10 个订单"。

期望：LLM 调 `list_orders` → 返回 `render.table` Action → 表格渲染。

---

# 4. ⭐️ 核心：「传译」7 大类型 + 完整代码

| 类型 | 协议字段 | 渲染效果 | 例子 |
|---|---|---|---|
| `render.table` | `x-cy-render.subtype=table` + result-mapping.columns | 表格 | 列出订单 |
| `render.card` (kv) | subtype=card + variant=kv | 卡片（KV 形式） | 订单详情 |
| `render.card` (metric) | variant=metric + value/trend | 大数字 | 今日销售额 |
| `render.chart` | subtype=chart, chart_type=line/bar/pie | 图表 | 14 天销售曲线 |
| `navigation.link` | `x-cy-mode=link` | 跳转外链 | 打开客户档案 |
| `interactive.confirm + receipt` | `x-cy-confirm-required=true` | 弹确认对话框 | 退款 / 删除 |
| `interactive.form + receipt` | `x-cy-form-required=true` | 弹表单 | 新建商品 |

每类的协议字段、Python 完整实例、Playground 验证用例见 LittleMart 仓库的对应 endpoint：`demos/littlemart/littlemart/routers/`。

### LittleMart 端点速查

| 路径 | 方法 | 演示类型 |
|---|---|---|
| `/products` | GET | render.table |
| `/products/{id}` | GET | render.card kv |
| `/products` | POST | form + receipt |
| `/customers/{id}/page-url` | GET | navigation.link |
| `/orders` | GET | render.table（**6 维度查询，参数组合矩阵示范**）|
| `/orders/{id}/refund` | POST | confirm + receipt |
| `/reports/today` | GET | render.card metric |
| `/reports/daily-revenue` | GET | render.chart line |
| `/reports/top-products` | GET | render.chart bar |
| `/reports/customer-tier` | GET | render.chart pie |
| `/inventory/low-stock` | GET | render.table (alert) |
| `/inventory/restock` | POST | form + receipt |

### 验收 13 句提示

跑一遍下面 13 句，所有传译类型一次见全：

| Playground 提示 | 期望 Action |
|---|---|
| 列出最近 10 个订单 | render.table |
| 商品 ID=3 的详情 | render.card kv |
| 今天卖了多少？ | render.card metric |
| 看一下最近 14 天销售曲线 | render.chart line |
| 销量 Top 10 商品 | render.chart bar |
| 客户分层 | render.chart pie |
| 打开客户 5 的档案 | navigation.link |
| 退款订单 3，原因：质量问题 | confirm → receipt |
| 给商品 8 入库 100 件 | form → receipt |
| 张伟 5 月份 已支付的订单 | render.table（多维度组合） |
| 哪些商品快没货了 | render.table |
| 客户 李静 买过普洱茶吗 | render.table |
| 已支付且金额超 1000 的订单 | render.table |

---

# 5. ⭐️ 核心方法论：参数组合矩阵 + test_prompts

这是 ChuanYi 集成中**最容易被忽视、却价值最大**的一环。

## 为什么 test_prompts 必须写

LLM 选工具靠两条信号：

| 信号 | 强度 | 说明 |
|---|---|---|
| `summary` / `description` | 弱 | 抽象描述 |
| **`test_prompts`（示例提问）** | **强 5-10 倍** | 接近 LLM 训练分布的"自然语言→函数调用" |

实测对比：

| 场景 | 仅 description | + 3 条 test prompts | 提升 |
|---|---|---|---|
| 选对工具 | ~65% | ~92% | **+27pp** |
| 参数填对 | ~70% | ~88% | +18pp |
| 边界场景（多工具歧义） | ~40% | ~78% | **+38pp** |

## 参数组合矩阵（最重要！）

如果一个 endpoint 支持**多个 query 参数**，**写 test_prompts 不能只写一个维度**。

### 数学公式
> N 个独立维度 → 至少 **2N+ 条单维度 + 5 条多维度组合**。

### 示例：LittleMart `GET /orders` 6 维度查询 → 28 条 prompts

维度：status / customer / 时间段 / product_keyword / order_no / 金额

```python
"x-cy-test-prompts": [
    # 0 维度
    "列出最近 10 个订单",
    "看下所有订单",

    # 1 维度（每个维度 2-3 条同义说法）
    "看下 paid 状态的订单",  "已发货的订单",  "已退款的订单",
    "客户 ID=5 的订单",  "查 张伟 的订单",  "李芳买过什么",
    "最近 7 天的订单",  "5 月 1 号到 5 月 3 号的订单",  "上个月的订单",
    "包含蓝牙耳机的订单",  "买过羊毛大衣的订单",
    "订单号 ORD-20260504-00012",  "查 ORD-20260503 开头的订单",
    "金额超过 500 元的订单",  "金额在 100 到 300 之间的订单",

    # 2 维度组合
    "客户 王娟 已支付的订单",                # customer + status
    "张伟最近 7 天的订单",                    # customer + 时间段
    "客户 李静 买过普洱茶吗",                 # customer + 商品（高价值）
    "蓝牙耳机最近 7 天卖了哪些订单",          # 商品 + 时间段
    "已发货且包含羊毛大衣的订单",             # status + 商品
    "已支付且金额超 1000 的订单",             # status + 金额

    # 3 维度组合
    "张伟 5 月份 已支付的订单",
    "李芳上周 买过 蓝牙耳机吗",               # customer + 时间段 + 商品
    "已发货且含羊毛大衣 且金额超 500",

    # 4-5 维度
    "张伟 上个月 已支付的 蓝牙耳机订单",
    "李静 5 月份 已支付且金额超 800 的羊毛大衣订单",
]
```

## 5 个心法

1. **覆盖同义说法** —— "退款" / "退钱" / "把订单退了" / "理赔"
2. **包含过滤维度** —— 不只 "列出订单"，还要 "已发货订单" / "VIP 客户的订单"
3. **写边界 / 易混淆场景** —— 故意写跟另一工具描述很像的 prompt
4. **5-10 条/端点** —— 太少不够多样，太多稀释信号
5. **每条 < 30 字** —— 模拟真实用户语气

## 反模式

- ❌ 全是同义重复："列出订单" / "查订单" / "看订单"
- ❌ 假人名："客户 ABC" / "用户 X" → 用 seed 数据里**真实存在**的人名
- ❌ 太长的句子

## ChuanYi 怎么用 test_prompts

3 处一份数据：

```
开发者写 OpenAPI x-cy-test-prompts
        ↓
ChuanYi 解析落库 tools.test_prompts (list[dict])
        ↓
   ┌────┬─────────────────────────────┬────────┐
   ▼    ▼                             ▼        ▼
Playground   LLM tool description   CI 测试集   日志反向生成
按 toolset   注入 few-shot examples  自动跑 chat 验  扫真实 user_message
分组展示     "用户提问示例:"          命中率 ≥ 90%   反向归纳新 prompts
```

---

# 6. AI 辅助 + 日志反向生成（v0.3 新增）

## 6.1 source 标签机制

每条 test_prompt 带 source 字段：

| source | 含义 | 颜色 |
|---|---|---|
| `human_authored` | 开发者从 0 写 | 灰 |
| `ai_generated` | AI 草稿，**未审核** | 黄（警告）|
| `ai_generated_then_edited` | AI 草稿被改过 | 蓝 |
| `from_logs` | 真实日志反向生成 | 绿（推荐）|

打标签 → Insights 后期能算出"哪种来源命中率高"。

## 6.2 AI 辅助生成（Console 操作）

App 详情页 → 📋 测试提示语管理 → 选某 tool 行【管理】→ 抽屉里点【🤖 AI 建议】：

1. ChuanYi 把 endpoint 的 summary / description / parameters 一起送给当前激活 LLM
2. LLM 生成 10 条草稿，标 `source=ai_generated`
3. **强制审核**：删 ≥1 条不准的 + 改 ≥1 条不通顺的，才允许保存
4. 改过的自动标 `ai_generated_then_edited`
5. 假名检测：发现 "客户 ABC" / "xxx" / "test" 给红字提醒

## 6.3 日志反向生成（最高质量）

同一个抽屉里点【📊 从日志归纳】：

1. ChuanYi 扫 `tool_calls` 表中近 30 天**该工具的所有 user_message**（PII 已脱敏）
2. 喂给 LLM 让它归纳出 5-10 条精炼的 test_prompts
3. 标 `source=from_logs`，质量优于纯 AI 生成（用真实业务分布）

> 🔑 **这是 ChuanYi 独有的护城河**——别的 LLM gateway 没你的真实日志数据。

## 6.4 强化日志（v0.2.2 引入）

`tool_calls` 表加了 3 个关键字段：

| 字段 | 用途 |
|---|---|
| `user_message` | 触发本次工具调用的原始用户提问（PII 脱敏后） |
| `assistant_reasoning` | LLM 选这个工具时的 thought 文本 |
| `tool_call_seq` | 同 trace 内调用序号（chain 多步用） |

调用日志 → 点 trace_id → 抽屉展开能看到「用户原话 / LLM 推理」。

---

# 7. 接 AI 助手到自己前端（v0.5 起：Widget 组件化）

## 7.0 形态总览

| 方案 | 适合 | 工作量 |
|---|---|---|
| **A. ChuanYi Widget**（v0.5+，**主推**）| 任何 PC web 业务系统 | 1 行 `<script>` + 业务方后端签 e-context |
| B. 手撸 JS / iframe | 极端定制 | 100+ 行，自维护 |
| C. Vue SDK（v0.2 旧版）| 历史项目 | 维护中，新项目不推荐 |

## 7.1 ⭐ ChuanYi Widget 集成（推荐）

### Step 1：在 ChuanYi Console 创建 Widget 配置

进入 Console → Widgets → ➕ 新建：

- 名称：`my-erp-prod`
- 绑定 App：`erp-prod`
- 形态：浮窗 / 抽屉 / 全屏 / 内嵌卡片 / 浮动按钮（5 选 1）
- 主题：浅色 / 深色 / 跟随系统 / 蓝 / 紫（5 选 1）
- 默认语言：中文 / 英文 / 跟随浏览器
- 允许嵌入域名：填业务方域名（如 `https://erp.acme.com`）
- 认证：勾"必须 e-context"
- 限频：每用户 QPS / 每天上限

保存得到 `config_id` 和 `embed_token`。

### Step 2：业务方后端签 e-context（关键）

每次渲染嵌入 widget 的页面时，业务方后端动态签 e-context。**不能写死、不能进 JS 源码**：

```python
# 业务方后端（FastAPI 示例）
import base64, hashlib, hmac, json, time, os

SECRET = os.environ["E_CONTEXT_SECRET"]  # 业务方自己的密钥

def sign_e_context(user) -> str:
    payload = {
        "user_id": user.id,
        "name": user.name,
        "roles": list(user.roles),
        "tenant": user.tenant_id,
        "ts": int(time.time()),
    }
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    payload["sig"] = hmac.new(
        SECRET.encode(), canonical.encode(), hashlib.sha256
    ).hexdigest()
    return base64.b64encode(json.dumps(payload).encode()).decode()

@app.get("/dashboard")
def dashboard(request: Request, user=Depends(current_user)):
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "e_context": sign_e_context(user),  # 注入到模板
    })
```

### Step 3：模板嵌入一行

```html
<!-- 业务方 dashboard.html -->
<head>
  ...
  <script src="https://chuanyi.example.com/static/widget/v1/cy.js"
          data-config="cfg_abc123"
          data-embed-token="et_xxx"
          data-e-context="{{ e_context }}"
          data-user-key="{{ user.id }}_{{ user.tenant }}"
          data-locale="zh"></script>
</head>
```

完事。AI 助手按 Console 选的形态自动出现，并把 e-context 透传给业务方的 OpenAPI。

### Step 4：业务方 OpenAPI 验 e-context（每个端点）

```python
@app.get("/api/orders")
def list_orders(x_e_context: str = Header(...)):
    user = verify_e_context(x_e_context)  # 业务方自己的验签函数
    if not user:
        raise HTTPException(401)
    if "read_orders" not in user.permissions:
        raise HTTPException(403)
    return query_orders_for_user(user)
```

完整流程、签验代码、view_url 规范、3 套 SSO 集成模板见 [`docs/v0.5-widget-设计.md` · 附录 A](./v0.5-widget-设计.md#附录-a认证与权限协议详解)。

## 7.2 手撸方案（极端定制）

如果你不能用 Console 配置（如完全离线环境），可参考 LittleMart `_layout.html` 自己实现 iframe + SSE 解析。

完整源码：`demos/littlemart/littlemart/templates/_layout.html`，约 1500 行带：
- 16 种 Action 渲染器
- localStorage 多会话持久化
- 三态布局（浮窗 / 大窗 / 内嵌）
- e-context 透传

这块本来就是 v0.5 widget 抽出来的代码，自吃自己。

## 7.3 Vue SDK（v0.2 历史方案，已不推荐）

```bash
npm install @chuanyi/chat-ui-vue   # 还在维护，但不推荐新项目用
```

新项目直接走 7.1 widget 路线，**业务方零代码**。

---

# 8. 部署 + Docker

## 8.1 4 个进程

```
┌──────────────┐ ┌──────────────┐ ┌──────────────┐ ┌──────────────┐
│ PostgreSQL   │ │ Redis        │ │ ChuanYi 后端 │ │ Console      │
│ (docker)     │ │ (docker)     │ │ uvicorn :8000│ │ vite :5173   │
└──────────────┘ └──────────────┘ └──────────────┘ └──────────────┘
                          ▲                ▲                ▲
                          └────────────────┴────────────────┘
                                           │
                                  ┌────────────────┐
                                  │ 你的业务系统    │
                                  │ port 9100      │
                                  └────────────────┘
```

## 8.2 启动

**本地开发**（推荐）：

```bash
cd /path/to/chuanyi
bash scripts/_docker-up.sh        # 起 PG + Redis（自动 .env 补密码 + 跑迁移）
bash scripts/mac-up.sh            # 起后端（host）
cd chuanyi-console && pnpm dev    # 起 Console
```

**生产部署**：

```bash
docker compose up -d              # 起 4 个容器（含 chuanyi 主服务镜像）
```

## 8.3 Docker 镜像分工

`Dockerfile` 3 阶段构建：

| Stage | 干什么 |
|---|---|
| 1 | node:20-alpine 跑 `pnpm build` 打前端 |
| 2 | python:3.11-slim 装后端依赖 + 拷源码 |
| 3 | 干净的 python:3.11-slim 运行（最终 ~250MB） |

```bash
docker compose build chuanyi      # 产出 chuanyi/chuanyi:latest
```

## 8.4 镜像里包含 / 不包含什么

✅ 包含：后端代码、前端 dist、healthcheck `curl /healthz`、端口 8000 + 8001
❌ 不包含：`.env`（外挂）、`chuanyi.yaml`（外挂）、`data/` volume、`demos/` 

## 8.5 生产部署清单

```bash
# 1. 拉镜像
docker pull chuanyi/chuanyi:latest

# 2. 创建 .env（生产密码）
DB_PASSWORD=...
ENCRYPTION_KEY=...
DEEPSEEK_API_KEY=...

# 3. 起服务
docker compose up -d

# 4. 进 Console 配模型 + 导入业务系统 OpenAPI
http://your-server:8001
```

---

# 9. 集成清单（你的项目要做的事）

| 文件 | 改动 | 工作量 |
|---|---|---|
| ✅ OpenAPI 文档 | 加 `x-cy-*` 扩展 | ~30 分钟 |
| ✅ 业务前端 | 嵌聊天 widget（80 行 JS 或 SDK） | ~10 分钟 |
| ✅ 业务后端 | **0 修改** | 0 |
| ✅ 数据库 | **0 修改** | 0 |

ChuanYi 一侧（运营操作）：

| 操作 | 工作量 |
|---|---|
| 模型配置（设 LLM provider） | ~3 分钟 |
| 导入 OpenAPI | ~1 分钟 |
| Playground 测一遍 | ~5 分钟 |
| 给关键 endpoint 写 test_prompts | ~10 分钟 |

**总计：约 60 分钟把现有系统升级 AI 版**。

---

# 10. 进阶：自定义 LLM 适配器 / 内置执行器

## 10.0 本地模型试用（Ollama）

不想花云模型 token、想离线开发？用 `scripts/ollama-helper.sh` 一把梭。

```bash
bash scripts/ollama-helper.sh recommend          # 看本机硬件适合什么模型
bash scripts/ollama-helper.sh pull qwen2.5:3b    # 拉一个轻量的
bash scripts/ollama-helper.sh bench qwen2.5:3b   # 模拟 ChuanYi 长 prompt 看真实速度
bash scripts/ollama-helper.sh register qwen2.5:3b  # 注册到 ChuanYi DB（走 sync 端点，不直连 SQL）
```

或者直接在 Console **模型管理页** 顶部点 `🔄 同步本机 Ollama` —— 自动列本机已装 tag 和 DB 状态对账，勾选要操作的项一键应用：

| 状态 | 含义 | 推荐操作 |
|---|---|---|
| ✓ 已同步 | DB 1 行 ↔ Ollama 1 个 tag | 不动 |
| ✨ 新发现 | 本机有 tag、DB 没注册 | 勾选注册 |
| 👻 孤立 | DB 有行、本机 tag 已删 | 勾选删除 |
| 🔁 重复 | 同 endpoint+model_id 多行 | 留 1 行删多余 |

命名规则统一在 `chuanyi/recommendations/ollama_slug.py`：`local-{tag.replace(':','-').replace('.','-').lower()}`，三个入口（Setup Wizard / sync 端点 / helper script）都用同一个，不会再出现"两个 qwen3:8b"。

DB 有 UNIQUE 约束（migration 009）`(provider, base_url, model_id)`，再也插不进重复行。

8 个子命令：`status / recommend / pull / rm / test / bench / list / register`，详见 `bash scripts/ollama-helper.sh`（无参数即帮助）。

⚠️ **硬件提醒**：

| 硬件 | 推荐 | 原因 |
|---|---|---|
| Apple Silicon (M1+) ≥16G | qwen2.5:7b / qwen3:8b | Metal GPU 加速，2-5s/轮 |
| Apple Silicon (M1+) 8G | qwen2.5:3b | 7B 会爆内存换页 |
| Intel Mac（任何配置） | qwen2.5:1.5b 或直接用云模型 | 无 GPU，8B 在 CPU 上单轮 60-180s |
| Linux + NVIDIA | qwen2.5:7b/14b | CUDA 加速 |
| Linux 纯 CPU | 云模型 | CPU 体验远不如云 |

判断方法：`bash scripts/ollama-helper.sh status` 会显示 `ollama ps` 的 `PROCESSOR` 列。出现 `100% CPU` 表示走 CPU，长 prompt 必慢。

## 10.1 加 LLM 适配器（接私有 LLM / 新厂商）

实现 `BaseLLMAdapter` 接口（详见 `chuanyi/llm/adapters/base.py`）。

```python
class CohereAdapter(BaseLLMAdapter):
    async def chat_completion(self, *, messages, tools, **kw) -> AsyncIterator[ChatChunk]:
        ...  # 调 Cohere API + yield ChatChunk
```

注册到 Gateway：

```python
# chuanyi/llm/gateway.py register() 里加分支
elif model.provider == "cohere":
    adapter = CohereAdapter(api_key=os.environ[model.api_key_env])
```

## 10.2 加内置执行器（接 SOAP / gRPC / 私有 RPC）

实现 `BaseExecutor` 接口：

```python
class SoapExecutor(BaseExecutor):
    name = "soap_proxy"
    async def execute(self, tool, args, user_context, trace_id) -> Action:
        ...  # 调 SOAP + 转 Action
```

注册：

```python
# chuanyi/modes/tool/__init__.py register_builtin_executors()
registry.register(SoapExecutor())
```

## 10.3 加 Action 类型 + Vue 卡片

详见 `chuanyi/schemas/action.py`（加新 BaseModel）+ `chuanyi-chat-ui/packages/vue/src/components/`（加 .vue 组件）+ InlineActionRenderer 注册。

## 10.4 自定义 Python 脚本工具（不走 OpenAPI）

业务没 OpenAPI 时用：在 Console 【🐍 Python 脚本】上传带 `__chuanyi_name__` / `__chuanyi_description__` / `chuanyi_run(ctx, args)` 的 .py 文件。详见用户手册第 7 章。

---

# 11. CI 测试集（v0.3 D1，最高价值）

每次代码改动**自动跑** LLM 工具命中率回归：

```bash
pytest tests/integration/test_llm_tool_routing.py -v
```

把 DB 里所有 `tools.test_prompts` 展开成测试用例，对每条调真实 LLM 验证选中工具是否对，命中率 < 90% → CI 失败 → PR 拦截。

GitHub Actions 配置见 `.github/workflows/llm-routing-regression.yml`。

> 📌 这是「让客户离不开你」的根本机制：**任何修改都不会让产品质量偷偷下降**。

---

# 12. Token 预算 + Fallback 降级（v0.3 D2）

App 可配 daily/monthly token 上限：

```python
# Console App 详情 / DB 直改
app.daily_token_budget = 1_000_000     # 每天 100w token
app.monthly_token_budget = 30_000_000  # 每月 3000w
app.fallback_chain = ["deepseek-v3", "qwen-plus", "qwen3-8b-local"]
```

行为：

- ≥ 90% 用量 → 切到 fallback_chain 下一个 model（保业务不停）
- ≥ 100% → HTTP 429 拒绝 chat
- 不配预算 → 默认无限

---

# 13. 边界声明

`demos/littlemart/` 是**完全独立**的外部业务系统：

```bash
grep -rn 'from chuanyi\|import chuanyi' demos/   # 0 输出
grep -rn 'littlemart' chuanyi/ migrations/        # 0 输出
```

ChuanYi 主代码 ↔ LittleMart 永远只通过 HTTP 交互。详见 `demos/ARCHITECTURE.md`。

---

# 附录 A：OpenAPI 扩展速查表

| 字段 | 含义 | 示例 |
|---|---|---|
| `x-cy-mode` | 执行模式 | `inline` / `link` / `chain` |
| `x-cy-confirm-required` | 写操作要弹确认 | `true` |
| `x-cy-confirm-message-template` | 确认提示模板 | `"确认对订单 {order_id} 退款？"` |
| `x-cy-form-required` | 字段太多要弹表单 | `true` |
| `x-cy-render.type` | Action 大类 | `render` / `navigation` / `receipt` |
| `x-cy-render.subtype` | Action 子类 | `table` / `card` / `chart` / `link` |
| `x-cy-render.variant` | 卡片变体 | `kv` / `metric` |
| `x-cy-render.chart_type` | 图类型 | `line` / `bar` / `pie` |
| `x-cy-render.title` | 写死标题 | `"商品列表"` |
| `x-cy-render.title_key` | 从结果取标题字段 | `"name"` |
| `x-cy-render.title_template` | 模板标题 | `"订单 {order_no}"` |
| `x-cy-result-mapping.rows` | 表格 rows JSONPath | `"$.data"` |
| `x-cy-result-mapping.columns` | 表格列定义 | `[{key, label, format}]` |
| `x-cy-result-mapping.fields` | 卡片字段定义 | `[{key, label, format}]` |
| `x-cy-result-mapping.value` | metric 主数字 | `"$.revenue"` |
| `x-cy-result-mapping.x_axis` | 图 X 轴 | `"$.dates"` |
| `x-cy-result-mapping.series` | 图系列定义 | `[{name, data_key}]` |
| `x-cy-result-mapping.url` | navigation URL | `"$.url"` |
| **`x-cy-test-prompts`** | **测试提示语数组** | `["列出订单", "查 paid 订单"]` |
| `x-cy-ignored` | 该 endpoint 不暴露给 LLM | `true` |

# 附录 B：错误码统一格式

业务系统返错时建议：

```python
raise HTTPException(409, detail={
    "code": "already_refunded",
    "message": "订单已退款，不能再退",
    "next_step": "查询订单状态后再决定",  # ChuanYi 显示给用户
})
```

ChuanYi 自动转 `receipt.error` Action，前端显示红框 + 错误标题 + next_step。

# 附录 C：术语对照

| 术语 | 含义 |
|---|---|
| App | 业务"应用"实例 = LLM + 工具集 + system_prompt |
| Toolset | 工具集 = 一组 OpenAPI / Chain / Python 脚本的集合 |
| Tool | 单个可调用工具 = 一个 OpenAPI operationId |
| Action | ChuanYi 输出协议，前端按 type.subtype 渲染 |
| Trace | 一次完整对话的全链路 ID |
| Inline / Link / Chain | 工具执行模式：直返渲染 / 跳转外链 / 多步编排 |
| Dev Key | ChuanYi 的 Bearer Token（调 /v1/chat 用） |
| LLM Key | 你向 LLM 厂商买的 API Key（DeepSeek / OpenAI 等） |
| test_prompts | 开发者写的"该工具典型用户提问"，3 处共用 |
| source 标签 | test_prompt 的来源标记（人工/AI/日志归纳）|
