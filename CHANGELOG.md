# Changelog

ChuanYi 是把传统 PC 业务系统（ERP/CRM/OA/工单/库存/WMS/MES…）的 HTTP API 通过自然语言对话操作起来的中间件。本文档按版本记录每轮迭代里**真正影响使用**的改动。

## v0.4.4 — 2026-05-22（首次开源准备）

**主线**：从内部开发版本切换到 GitHub 公开仓库，把首次启动的零配置门槛、安装脚本健壮性、文档逻辑一次性打磨到位。

### ✨ 新增

#### 首次启动零配置
- **`ENCRYPTION_KEY` / `JWT_SECRET` 自动生成**：`chuanyi/main.py` 启动时检测 `.env` 缺失这两个密钥就自动 `secrets.token_hex(32)` 生成并写回，首次启动用户不用手填
- **`mac-up.sh` / `linux-up.sh` 自动跑 bootstrap seed**：依赖起来后无脑调一次 `chuanyi bootstrap`，幂等；解决 DB 清空后重启忘记 seed 导致 Playground 401 的踩坑
- **LittleMart seed 数据从 500 → 2000 条**：删 `data.db` 重启即自动重新初始化，方便测试报表 / 图表类工具

#### Alpha 安全声明
- **README 中英双语版**置顶 Alpha 警告：当前没有 admin 鉴权层，安全使用场景与禁用场景明确写清楚（本机 / 内网可，公网不可）
- **GitHub About 描述**精简到 350 字符内的双语版本

### 🐛 修复

| Bug | 根因 | 修法 |
|---|---|---|
| Playground partial-state 永远 401 | `is_db_empty()` 只看 model/app，api_keys 表空时 bootstrap 永远跳过 seed | 抽出 `ensure_bootstrap_dev_api_key()` 独立函数，无论 DB 状态如何都补 dev key |
| `chuanyi bootstrap --rotate-dev-key` 不同步文件 | CLI rotate 只写 DB 不写 `data/.dev_key`，导致 Playground 拿旧 key | rotate 后同步 `write_dev_key_file()` |
| Toolset URL 末尾空白导致 OpenAPI 404 | 用户粘贴 URL 带空格，转发时变 `%20` | Pydantic `field_validator` 在 admin/openapi 接口层 strip |

### 📝 文档

- **README 中英双语重构**：移除 5 个失效的内部文档链接（`docs/v4/`、`docs/v0.5-*` 等已移出仓库）；Alpha 警告从 9 行 callout 压缩到 1 行；架构图独立成节；"三个不变量"从第 9 节提到第 5 节
- **`scripts/README-mac.md`** 加 troubleshooting 条目：清 DB 后 Playground 401 的诊断路径
- **`.gitignore` 首次落地**：覆盖 `.env` / `.venv/` / `node_modules/` / `__pycache__/` / `data/.dev_key` / `demos/littlemart/data.db` / `.DS_Store` 等
- **死字段清理**：`chuanyi.yaml` 删掉 `console.static_dir` / `tool_executor:` / `healthcheck:` 三个从未生效的占位段
- **`CONSOLE_PASSWORD`** 环境变量彻底移除（无 Python 代码读取，纯死字段）

### ⚖️ License & 治理

- **AGPL-3.0** 公开发布；商业 License 联系 `synapse-os@proton.me`
- **GitHub Topics**：`llm` · `ai` · `middleware` · `openapi` · `function-calling` · `chatbot` · `fastapi` · `vue3` · `agpl-v3` · `chinese`

---

## v0.4.0 — 2026-05-10（产品级 demo + 大规模 Bug 修复）

**主线**：把 LittleMart demo 从"能跑"打磨到"产品级"，同时把 v0.1-v0.3 累积的"演示翻车"级别 bug 一次清掉。

### ✨ 新增

#### LittleMart AI 助手 v2（`demos/littlemart/littlemart/templates/_layout.html`）
完全重写嵌入式聊天面板，从单会话临时窗口升级到**产品级组件**：
- **多会话持久化**：会话列表 + 每会话独立 `session_id`，`localStorage` 全程持久（关浏览器、切页面、重登录都不丢）
- **三态布局**：mini（右下浮窗 480×680）/ max（居中 1200×85vh + 左侧会话列表）；状态本身记 localStorage
- **Action 真渲染**：16 种 Action 全部带专属渲染器（chart.js 真画线/柱/饼/环图、HTML 表格、metric 大数字 + 趋势徽章、KV 卡片、确认/选择/输入/表单、receipt、plan、progress、link 等）
- **会话管理**：➕ 新建 / ✕ 删除单条 / 🗑 清空所有；交互全确认；首条用户消息自动当会话标题
- **页面感知 chips（继承自 v0.3）**：每个业务页有专属推荐问法
- **打字机效果 + 流式 SSE 实时推**

#### LIMIT 10 + Deep-link 回填（核心新协议）
解决"AI chat 里塞千万行数据"的产品级问题：
- **inline querier 自动注入 `limit=10`**（端点声明 limit 时），并强制硬上限 100，LLM 传超大 limit 也压回
- **`x-cy-result-mapping.deep_link` 协议**：业务方在 OpenAPI 里声明"完整结果跳哪"，AI 助手返回的表格底部自动出蓝色按钮"→ 在订单页查看全部 N 条"
- **业务响应自带 `view_url` 字段**（推荐用法）：URL 由业务方 100% 控制，AI 助手原样转给用户。退回 `url_template + pass_args` 拼接（兜底）
- **业务页面自动延续 AI 助手**：deep-link URL 带 `?ai=1`，跳过去助手仍在
- **TableAction / ChartAction 加 `view_more` 字段**（schema 升级）

#### LittleMart 业务页支持过滤参数 + 修分页
- `/console/products` 支持 `?low_stock=1&threshold=N&category=X&keyword=Y` 过滤参数（支持 AI 助手 deep-link 跳进来）
- **修分页 URL 漏过滤参数 bug**：原模板分页链接只保留 `category/keyword`，跳页 2 就丢 `low_stock/threshold/ai` 等，导致点页 2 回到全 500 条。改成完整 query 透传

#### `chuanyi.yaml` 配置 + 启动护栏
- 项目根加 `chuanyi.yaml`（覆盖 example），加 `localhost:9100` 到 CORS 白名单
- mac-up.sh 引导带 `NO_PROXY="localhost,127.0.0.1,::1"` 启动，避免系统代理拦截 ChuanYi httpx 调本地服务

### 🐛 修复（这一轮真踩到的 bug，每一条都让演示翻车）

| Bug | 根因 | 修法 |
|---|---|---|
| **OpenAPI x-cy-* 前缀全失效** | parser 只读 `x-chuanyi-*`，但 v0.2 起 demo 全用 `x-cy-*`（短前缀） | parser 入口加前缀别名层 + 内部字段名翻译（`x-cy-render` dict 拆 subtype/title/chart_type；`x-cy-result-mapping.value` → `value_path`、`x_axis` → `x_axis_data`、`series.data_key` → `series.data`、pie 的 `labels+values` → `series:[{name,value}]`） |
| **导入 0 工具 / 20 warning** | LittleMart 把 `x-cy-render` 写成 dict，ToolMeta.render 是 str，pydantic 校验异常被 except 静默吞掉 16 个 | 同上的拆字段逻辑解决 |
| **chart_mapping 拿不到** | parser 把 `x-cy-result-mapping` 映射到 `x-chuanyi-result-mapping`，但实际读的字段是 `x-chuanyi-chart-mapping`，名字差一截 | normalize 时用对的目标 key |
| **inline querier 丢 query 参数（核心 bug）** | `render_url_template` 要求模板写 `?{querystring}` 占位符才会拼 query；OpenAPI 自动转出来的 path 都没这个占位符。**LLM 传 threshold=100 永远被默默丢**，所有 inline 工具的过滤都不工作 | 模板没 `{querystring}` 时自动追加未消费的 query 参数到 URL，复用 base_url 拼接路径 |
| **importer overrides 别名遗漏** | parser 修了 `x-cy-*` 但导入向导第 3 步的 `operation_overrides` 还在按 `x-chuanyi-*` 读，前端覆盖被默默丢 | importer 入口同款 normalize 逻辑（`_normalize_override_keys`） |
| **前端多消息并发渲染错乱** | `lmAi.send` 把 `this.sending = true` 放 `await fetchKey()` 之后；用户连点 → 锁漏过 → 两个 SSE 流用 "最后一条 AI" 互相覆盖；`Object.assign` 复用 aiMsg 对象引用混乱 | 锁立刻设；`(convoId, idx)` 双坐标定位（不再"最后一条"）；钉住 convoId 防切会话写错；action 后开"全新"对象不复用 |
| **切页面丢消息 / 关浏览器丢历史** | `lmAiSession` 每次 `_layout.html` 加载重新生成；消息只挂 DOM | localStorage 多会话持久化；init 时清掉 SSE 中断留下的 typing 孤儿气泡 |
| **AI 助手 CORS 拦截** | `chuanyi.yaml` 不存在时 settings 兜底加载 `chuanyi.example.yaml`，里面只白名单 5173/8001 没 9100 | 创建 `chuanyi.yaml` 加 9100 |
| **后端持续 502 拉 LittleMart OpenAPI** | Mac 系统代理（Clash/Surge）拦本地 9100，httpx 默认 `trust_env=True` 走代理 | 启动加 `NO_PROXY=localhost,127.0.0.1,::1` |
| **tool_calls.external_url 永远空 / token 计费链路不通** | `action_translator.py` 调 `write_audit_row` 漏传 `external_url` / `tokens_*` / `external_status`；导致 budget 永远不触发，daily/monthly token 上限形同虚设 | inline querier 把实际 URL 挂到 action 上；translator 在审计成功路径补传 6 个字段；TranslationContext 新增 `tokens_prompt/tokens_completion/estimated_cost_cny` |
| **registry.reload() 期间 chat 看到空索引** | `load()` 先 clear 再 rebuild，clear 与 rebuild 之间的并发请求拿到空 dict | double-buffer：build 到本地变量后原子赋值 |
| **chain 多步执行器全部失败** | `_INTERP_RE` 只匹配双花括号 `{{var}}`，但 docs 全用单花括号 `{base_url}/api/...`；URL 直接被发字面 `{base_url}` 出去 | 加 `_COMPILE_RE` 处理单花括号"编译期"插值（args + base_url），保留双花括号"运行时"跨步变量；缺变量从静默改 logger.warning |
| **DeepSeek 偷懒不传 threshold** | LLM 看到 prompt"库存少于 100"但用了默认 threshold=10 | 工具参数 description 加明确"用户说 N 必须传 N"；demo-app system_prompt 升级为 few-shot 示例（"库存少于 100 → low_stock(threshold=100)"等 8 条），同时强制"卡片有数据时不要在文字里再编 SKU" |
| **render dict 灌进 str 字段引发 silent skip** | LittleMart `x-cy-render: {type, subtype, variant, title}` 是 dict，ChuanYi `ToolMeta.render` 是 str | 拆 subtype 当 render 字符串、title 单独提到 `x-chuanyi-title`、variant 暂时丢 |

### ⚙️ 改进

- **inline querier 参数处理变白名单**：原来只把 `query/path` 类型排除，header / cookie 类型参数被错误塞进 body。现在 body 只接 `body/formData` 类型，`header` 类型参数注入到 headers（且不覆盖 auth headers）
- **identity passthrough 撞名警告**：撞已有 header（如 build_auth_headers 写的 Authorization）时不覆盖且 logger.warning，避免鉴权静默丢失
- **`chart_mapping._map_table` rows path 智能 fallback**：`mapping.rows` 没配时按常见命名 (`$.data` / `$.list` / `$.items` / `$.results`) 自动尝试 + warning 提示开发者
- **deep-link URL 用 `urlencode(doseq=True)`** 替代手拼 `quote(k)=quote(v)`，正确处理 = / & / 中文 / 列表值
- **chain 多步插值缺变量** logger.warning（之前静默原样保留 `{{key}}`）

### 🗄 数据流升级

```
LittleMart sqlite DB
  ↓ SELECT * FROM products WHERE stock <= ?
LittleMart API /inventory/low-stock?threshold=100
  ↓ HTTP GET（args 通过新 url_template 自动追加 query）
ChuanYi inline querier
  ↓ 记录 tool_calls.arguments / external_url（v0.4.2 链路打通）
LLM 决策（DeepSeek + 强化 system_prompt）
  ↓ 选工具 + 提取参数
ChuanYi action 渲染（chart_mapping 翻译 LittleMart 风格 → ChuanYi 风格）
  ↓ SSE 流式推 + view_more 链接
LittleMart 前端 _renderAction 真画 16 种卡片 + 蓝色 deep-link 按钮
  ↓ 用户点链接
LittleMart 业务页面（带 ?ai=1 + 完整过滤参数）
  ↓ 列表分页 / 排序 / 详情
真实数据展示
```

### 📚 文档

- `docs/ChuanYi-AI助手UI组件化-可行性方案.md`：业界调研（CopilotKit / assistant-ui / Vercel AI SDK / OpenAI ChatKit / Sendbird / Botpress 等 12 个产品对照）+ iframe vs Web Component vs React 包 vs 内联 4 种集成形态对比 + JWT 认证标准 + postMessage 协议 + v0.5/v0.6/v0.7/v1.0 演进路线（v0.5 立项前的设计草案）
- `demos/littlemart/README.md` 加"AI 助手 Demo（v0.4）"章节：列卖点、演示路径、持久化设计

### 🛠 工程化

- `scripts/test-loop.sh`：端到端闭环白盒测试脚本，从 sqlite DB 一直跑到 LLM 回环对账，6 步逐步打印每个环节真实数据，方便快速定位"假数据 / 字段名不对齐 / 静默兜底"
- `scripts/reimport-littlemart.sh` + `scripts/_reimport_littlemart.py`：一键重新解析 + 导入 LittleMart OpenAPI（纯 Python，避免 shell 嵌大 JSON 转义地雷），导入完抽样查 mode 分布

### 💡 浏览器实测全部通过

- ✅ "今天卖了多少" → 真 metric 卡：¥XX,XXX.XX + 趋势 ↑/↓ 徽章
- ✅ "最近 14 天销售曲线" → Chart.js 真折线图
- ✅ "客户分层占比" → 真饼图
- ✅ "销量榜前 10" → 真柱图
- ✅ "列出最近 10 个订单" → 真 8 列表格 + ¥XX.XX 格式化 + YYYY-MM-DD HH:MM 时间
- ✅ "库存少于 100 的商品" → 表格 10 行预览 + "共 209 条 仅在 chat 中预览前 10 条" + 蓝按钮"→ 在商品页查看全部 209 个低库存"
- ✅ 点蓝按钮 → 跳 `/console/products?ai=1&low_stock=1&threshold=100`，业务页只显示 209 条 + 11 页 + 库存升序 + 右下 💬 AI 助手仍在
- ✅ 点页 2 → URL 完整保留 `low_stock=1&threshold=100&ai=1`，依然 11 页（不再回 500）

### 🎯 v0.5 backlog（已识别但未修，留 v0.5 立项）

下面 8 条来自 v0.4 收口前一轮深度审计，按重要程度排（参考 [v0.5-backlog 文档](docs/v0.5-backlog.md)）：

1. **AI 助手 UI 组件化**（最大方向）—— 见 `docs/ChuanYi-AI助手UI组件化-可行性方案.md`，把 `_layout.html` 那块抽成独立 widget + iframe + JWT
2. **抽屉式 UI**（drawer 模式）—— 主内容自动让位 + 拖拽改宽度，约 150 行
3. **chain executor `steps` 必须是 list 校验**（dict 误写会被 enumerate 出 key）
4. **url_template 占位符空槽 logger.warning**（`/orders//detail` 静默生成）
5. **`parse_openapi` 单 operation 失败显式暴露在 ParseResult**，不再混在 warnings 里（admin 导入页应专门列"丢失工具"）
6. **chart_mapping 主分支抛 InlineFetchError 而不是退回 JsonAction**，让开发者立刻看到 mapping 配错
7. **toolset 启停 + tool 启停的 Console UI**（已建迁移 010，UI 部分未做完）
8. **统一规范："任何 `.get(default)` / `except: pass` 必须配 logger.warning + metric"**

### 🗄 迁移

无新增（沿用 v0.3 至迁移 010）。

### 💰 模型推荐

LittleMart demo 默认绑 `deepseek-v3`（DeepSeek 云端，2-3 秒/调用）。本地 Ollama qwen2.5:3b 太慢（30+ 秒/调用），仅作"能离线跑"的存在意义。Apple Silicon + qwen3:8b 可接受。生产环境推荐 GPT-4o / Claude / DeepSeek 任一。

---

## v0.3.0 — 2026-05-05（减法 + 收口）

**主线**：v0.3 是一次**减法**版本。砍冗余、收外散、把 v0.2 的设计错误纠正回来。

### ✨ 新增（实质价值）

- **CI 测试集**（`tests/integration/test_llm_tool_routing.py`）：把所有 `tools.test_prompts` 自动展开成测试用例跑真实 LLM，命中率门槛 90%。配套 `.github/workflows/llm-routing-regression.yml`。**这是产品质量永远不偷偷下降的核心机制**。
- **Token 预算 + Fallback 降级**：`apps.daily_token_budget` / `monthly_token_budget`（迁移 008）。chat 调用前查累计用量，达 90% 切 fallback_chain，达 100% 返 429。
- **AI 辅助生成 prompts + 强制审核**（`POST /admin/tools/{id}/suggest-prompts`）：开发者点【🤖 AI 建议】生成草稿，必须删 ≥1 + 改 ≥1 才能保存。改过的标 `ai_generated_then_edited`。假名检测："客户ABC" / "test" / "xxx" 给红字警告。
- **从日志反向生成 prompts**（`POST /admin/tools/{id}/from-logs`）：扫近 N 天 `tool_calls.user_message` 让 LLM 归纳 5-10 条精炼 prompts，标 `source=from_logs`，质量优于纯 AI 生成。**这是 ChuanYi 独有的护城河**。
- **trace 详情含用户原话 + LLM 推理**：调用日志点 trace 抽屉展开看 `user_message` / `assistant_reasoning` / `tool_call_seq`。

### 🔄 架构调整

- **多激活回滚**：从 v0.2 的"全局单激活"回到"多个 model 可同时激活，App 自由选用"。每个 App 自己配 `model_name`。Setup Wizard 模型表 radio → checkbox。
- **chat 校验更严**：`app.model_name` 引用的 model 必须 `is_active=true AND last_test_status='ok'`，否则返 503 `model_not_active`。
- **dev_key 默认绑定所有 App**：bootstrap 不再写死 `apps=["demo-app"]`，自动绑当前所有 App。
- **LittleMart 双前端简化**：删 `/console-ai/...` 路由群（字符串替换 hack），改为 `/console?ai=1` query param。一个路由 + 一个 if，代码减半。

### ❌ 删除

- **JudgeScheduler**（LLM-as-Judge 异步评分）：曾出过启动卡死事故，价值不明。CI 测试集替代。
- **React SDK**（`@chuanyi/chat-ui-react`）：维护两套成本高，LittleMart Demo 都没用 SDK。Vue 包仍维护。
- **`GET /admin/models/active` 端点**：多激活语义下"返单个"概念不存在。统一用 `GET /admin/models/list?status=active`。
- **`BackgroundTaskScheduler` 包装类**：30 行 inline 代码套了 80 行接口的过度抽象。main.py 直接 inline 启动两个调度器。
- **Docker 脚本自动 `volume rm`**：v0.2 检测到失败自动清盘有数据丢失风险。v0.3 改为只给清晰提示 + `--reset` 才真删。

### 🔧 修复

- **Ollama 8B 测试不通**：`bootstrap.py` 默认 base_url 写死容器名 `http://ollama:11434/v1`，host 跑后端解析不了。改成读 `CHUANYI_RUNTIME` 环境变量，host 模式默认 `localhost:11434`。配套 `scripts/diagnose-ollama.sh` 自动诊断脚本。

### 📚 文档收口

- 4 份重叠文档 → 2 份权威：
  - `docs/ChuanYi-用户手册.md`（运营 / 客服）
  - `docs/ChuanYi-集成开发指南.md`（开发者）
- 旧文档归 `docs/v0.2/`，标 deprecated 保留作历史。
- `docs/v0.3-验证清单.md`：8 章逐项验证，照着跑一遍知道 v0.3 是否落地。

### 🗄 迁移

| 编号 | 内容 |
|---|---|
| 008 | `apps` 表加 `daily_token_budget` / `monthly_token_budget` |

### 💡 浏览器实测通过

- ✅ Setup Wizard 多激活 checkbox + deepseek-v3 测试通过 + 自动 active
- ✅ App 创建弹窗只显示已激活模型，无激活时给"先去模型配置"红字提示
- ✅ App 详情 📋 测试提示语管理 + PromptsManager 抽屉 + AI 建议错误处理
- ✅ Playground 端到端：listOrders → render.table 8 行 + Trace 流
- ✅ 调用日志 trace 详情显示「用户原话：最近 5 个订单」+ `seq #1`
- ✅ Insights KPI + 工具聚合 + 错误码分布
- ✅ 0 跨边界引用（LittleMart ↔ ChuanYi）



---

## [0.2.0] — 2026-05-04

第一个**端到端可用**版本：浏览器里能选模型、装 Ollama、导入 OpenAPI、Playground 走完真实工具调用 + 16 种 Action 渲染。

### ✨ 新增

#### 新工具命令
- **`chuanyi setup-model`** — 模型配置一站式向导（终端版）：选本地 / 国内云端 / 海外云端 / 自定义 → 测连接 → 写 `.env` + DB
- **`chuanyi install-local-model`** — 一键装 Ollama + 拉模型 + 注册到 ChuanYi DB
  - 探测平台自动选 `--mode native` / `--mode docker`
  - `--model auto` 按机器配置（Apple Silicon / NVIDIA GPU / CPU only）推荐合适模型大小（1.7B / 4B / 8B / 14B / 32B）
- **`chuanyi recommend-models`** — 探测硬件 + 网络 → 推荐 Top 5 模型组合（含月成本估算）
- **`chuanyi doctor`** — 22 项自诊断（venv / .env / DB / Redis / Ollama / API Keys / 端口 / 迁移 / 编译…）每个失败给修复命令
- **`chuanyi quickstart`** — 30 秒一键起完整 demo
- **`chuanyi mock-server`** — 起样例业务 API（pet-store 风格，覆盖 link / inline / tool 三种模式）
- **`chuanyi tool test <op_id>`** — 离线直调工具，不经过 LLM（开发期调 OpenAPI 配置最快）
- **`chuanyi bootstrap --rotate-dev-key`** — 找回 / 重新生成 dev API key

#### Console 三个新页面
- **`/setup`** 模型配置向导（4 步：选类型 → 选模型 → 填 Key → 测连接 + 保存）
- **`/playground`** 浏览器内对话 + 实时 trace 流 + Action 渲染（16 种类型全支持）
- **`/logs`** 调用日志列表 + Trace 详情抽屉

#### 后端 API
- `GET /admin/setup/{catalog,probe}` — 模型目录 + 硬件/网络/已配 Key 探测
- `POST /admin/setup/{test-connection,apply}` — 测试连接（不写 DB，临时调一次）+ 写 .env + 写 DB + reload gateway
- `GET /admin/models` — 列已注册模型（前端下拉用）
- `GET /admin/logs/{,id,trace/{trace_id}}` — 审计日志查询（按 app/status/tool/user_id/时间段筛）
- `POST /v1/chat/resume` — 续跑 Confirm/Choice/Input 已经回应的 prompt
- `POST /v1/feedback` — 用户反馈（thumb / rating / comment 三种）+ PII 脱敏

#### 前端 SDK 9 个新 Vue 组件（`@chuanyi/chat-ui-vue`）
- `ConfirmCard` `ChoiceCard` `InputCard` `FormCard` `FileUploadCard`（Interactive 5 种）
- `PlanCard` `ProgressCard` `ReceiptCard`（Workflow 3 种）
- `ChartCard`（ECharts 集成）
- 至此 **16 种 Action 全部有原生 Vue 渲染器**

#### 模型适配器
- `AnthropicAdapter`（Claude Messages API）
- `GeminiAdapter`（Google Generative AI）
- LLM Gateway 加 `fallback_chain` + `health_check_all`

#### 工具执行器
- `HttpProxyExecutor`（tool 模式 default）
- `ChainExecutor`（多 API 串联 + JSONPath 变量传递 + ProgressAction 进度回调）
- `CustomPythonExecutor`（subprocess full_open，让客户上传 Python 脚本扩展工具）

#### 安全 / 可观测
- 26 个错误码统一表（`chuanyi/errors.py`）含 `next_step` 文案
- PII 脱敏（手机 / 身份证 / 邮箱 / 银行卡 + 自定义正则），写入 audit log 前自动过一遍
- Prometheus `/metrics` 指标：`chuanyi_chat_*` / `chuanyi_tool_*` / `chuanyi_inline_*` / `chuanyi_llm_*`

#### Mac 一键脚本
- `scripts/mac-install.sh` — 首次环境（含所有踩坑修复）
- `scripts/mac-{up,console,test,down,reset,shell}.sh`
- `scripts/_zshrc-snippet.sh` — 自动维护 `~/.zshrc` 的 `chuanyi_activate` 函数
- `scripts/mac-debug-import.sh` — 导入 OpenAPI 失败时一键自检

### 🐛 修复（这版踩过的真实坑）

| Bug | 影响 | 修法 |
|---|---|---|
| `parse_openapi() missing 3 kwargs` | 控制台导入 OpenAPI 报 500 | parse 端点传占位值 / import 传真实值 |
| LLM Gateway 漏 `await` async iterator | 调任何 LLM 报 "'async for' on coroutine" | 加 `await adapter.chat_completion(...)` |
| OpenAI SDK `.stream(stream=True)` | 调流式报 `unexpected keyword argument 'stream'` | 改用 `.create(stream=True)` |
| `bcrypt 4.x` 与 `passlib 1.7.4` 不兼容 | bootstrap 时报 `password cannot be longer than 72 bytes` | `pyproject.toml` pin `bcrypt<4.0` |
| 迁移文件 PG ARRAY 默认值 `'[]'` | `alembic upgrade head` 报 `malformed array literal` | 按 dialect 选 `'{}'` (PG) / `'[]'` (SQLite) |
| `settings.load` 找不到 yaml 直接抛 | CLI 不在项目根跑就报 FileNotFoundError | 找不到时回退默认 `Settings()` + 向上 5 层递归找 |
| Resume 时 args 上下文丢失 | LLM 第二轮再问"哪个订单" | `pending.args` 塞回 `human_msg` |
| uvicorn `--reload` 不重读 shell env | setup wizard 写新 key 后老 worker 还用旧 key | lifespan 启动时主动 reload `.env` |
| Console `tsconfig.node.json` extends 失效 | `pnpm dev` 报 `failed to resolve "extends"` | `@vue/tsconfig 0.7+` 移除了 `tsconfig.node.json`，改自包含 |
| Choice options schema 类型错 | 测试 fail | `ToolMeta.choice_options` 从 `dict` 改 `list[dict]` |

### ⚙️ 改进
- App 详情 / 新建 App 页面**模型名改成下拉选**（从 `/admin/models` 加载），支持 filterable 搜索
- Playground 加 `elapsed` 计时器 + 取消按钮 + `>30s` 提示去 `/setup` 换云端
- Setup wizard 测试连接超时单独 240s（适配本地 cold start）
- mock-server 默认 `0.0.0.0` 而不是 `127.0.0.1`
- `.zshrc` 自动注入：`cd` 进项目自动激活 venv

### 📊 测试覆盖
- 单元测试：约 220 个用例，覆盖率 57%
- 端到端：Playground 7 个 prompt 真实跑通（DeepSeek 云端，平均 2-4 秒/调用）
- 16 种 Action 全部渲染验证

### 🔬 已知限制（不阻塞使用）
- **Intel Mac CPU 跑 8B+ 模型 + 工具 schema** prompt encoding 数分钟才出第一个 token —— 硬件限制，非 ChuanYi。生产建议云端模型（DeepSeek / Qwen-Max / Claude）或 GPU 服务器
- **PromptStore 进程内**（不持久化）—— 多 worker / 多实例部署时 confirm 续跑可能 miss。下版 LangGraph PG checkpoint 替换
- **DeepSeek 等 LLM 自带的"删除安全护栏"** 让某些 confirm 工具不被主动调用 —— LLM 行为，靠 system_prompt 强化引导

---

## [0.1.0] — 2026-05-02

初始版本。所有文档 + Sprint 0-2.5 + Sprint 3.1 后端 + 前端 SDK 骨架 + 控制台 Apps/OpenAPI 页。

### 包含
- 16 种 Action Pydantic Schema + 后端生成器
- 3 种 LLM 协议适配器（OpenAI 兼容 / Anthropic stub / Gemini stub）
- 3 种 mode（link / inline / tool）+ Mode Dispatcher
- ReAct Agent 流式循环
- POST /v1/chat SSE
- Admin API（apps / openapi 导入向导 / logs）
- Console Apps 列表 / 详情 / OpenAPI 3 步导入
- 11 张数据库表 + Alembic 001 初始迁移
- v3 / v4 文档（13 + 13 个 markdown 文件，~1.4 万行）

完整任务清单见 git history（task #1-#36）。
