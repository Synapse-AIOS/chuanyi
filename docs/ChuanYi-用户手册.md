% ChuanYi 用户手册（控制台）
% 给运营 / 业务 / 系统管理员
% v0.3 · 持续迭代

---

# 0. 这是什么

ChuanYi（传译）是一套把传统业务系统（ERP / CRM / OA / 工单 / 库存 / WMS / MES）套上「对话能力」的中间件。终端用户用自然语言提问，ChuanYi 自动调业务系统 API，渲染成卡片 / 表格 / 表单 / 链接呈现给前端。

Web 控制台是运营大脑。本手册按侧边栏顺序逐章讲。

---

# 1. 模型配置（🧙 Setup Wizard）

## 1.1 ChuanYi Dev Key（顶部卡片）

ChuanYi 自己的 API 鉴权 Bearer Token，调 `/v1/chat` 用。Console 里的 Playground / SDK 都自动用这个 Key。

操作：**【显示明文】** / **【复制】** / **【重新生成】**（旧 Key 立刻失效）。

> ⚠️ Dev Key ≠ LLM Provider Key（DeepSeek/OpenAI）。前者是 ChuanYi 发的，后者是你向 LLM 厂商买的。

## 1.2 已配置的模型（v0.3 多激活）

表格列出所有模型。每行有 checkbox 标记是否激活。多个模型可同时激活，App 自由选用哪个。

| 状态 | 含义 |
|---|---|
| ✓ 已激活（绿背景） | `is_active=true` 且测试通过，App 可以选 |
| ⚪ 已配置 / 未激活 | 测试通过但未激活 |
| ✗ 未配置 | 未测试或测试失败 |

**操作**：勾选 checkbox = 激活；取消 = 停用；【测试】重新跑连接测试；【删除】（被 App 引用时禁用）。

## 1.3 4 步向导（首次配模型）

| Step | 干什么 |
|---|---|
| 1 选类型 | 本地（Ollama）/ 国内云端 / 海外云端 / 自定义 endpoint |
| 2 选模型 | 在选定类型下展示候选 |
| 3 填 Key | 写 .env 对应环境变量 |
| 4 测试 + 保存 | 实际调一次 LLM 验证；通过后自动 `is_active=true` |

> 💡 .env 已配过相应 KEY 时自动跳过 Step 3。

---

# 2. App 管理

一个 App ≈ 一个独立业务场景：LLM model + system_prompt + 一组 Toolsets。

## 2.1 列表页

| 列 | 说明 |
|---|---|
| App 名 | url-safe |
| 模型 | 该 App 当前用的 LLM（多激活下可独立配） |
| 工具集 / 工具数 | 含多少 Toolsets / Tools |
| 状态 / 操作 | 详情 / 删除 |

**新建**时下拉选**已激活**的 model。如无激活 model 弹错并提示去模型配置激活。

## 2.2 详情页

### 基础信息
名称 / 模型 / 描述 / Fallback 链。

### 工具集
表格列：ID / 名称 / 来源（openapi_url / openapi_inline / chain_yaml / python_module）/ Base URL / 状态 / 工具数 / 上次刷新。

### 📋 测试提示语管理（v0.3 新增）
列出该 App 所有 tools。每行展示 prompts 数量 + 各 source 分布徽章（人工 / 日志 / AI审 / AI待审）。点【管理】弹抽屉编辑：
- 添加 / 删除 / 修改
- **🤖 AI 建议**（基于 schema 生成）
- **📊 从日志归纳**（基于近 30 天真实 user_message）
- 强制审核：删除≥1 + 修改≥1 才能保存

### 导入 OpenAPI
URL / 粘贴 / 上传三种方式。详见集成开发指南。

---

# 3. Playground 调试器

## 3.1 顶部
- **App 选择器**
- **当前 App 用：[model name]** ← v0.3 多激活下显示该 App 引用的具体 model
- **显示 trace** 开关
- **dev_key 已自动加载** 提示

## 3.2 三栏

**左：发送消息**
- Textarea
- **测试提示语面板（v0.3 新增）** —— 按 toolset/tool 分组列出所有 test_prompts，按 source 着色（绿=日志 / 蓝=AI审 / 黄=AI待审 / 灰=人工）；点选填入输入框
- 【发送】/ 【取消】/ 【清空】

**中：LLM 输出 + Action**
按 `type.subtype` 渲染对应 Vue 组件。

**右：Trace 事件流**
原始 SSE 事件（trace / text / action / interrupt / error / done）。

---

# 4. 调用日志（含实时模式）

## 4.1 列字段
ID / 时间 / App / 工具 / 模式 / Action / 状态 / 耗时 / Trace（点跳详情）

## 4.2 trace 详情抽屉（v0.3 增强）
点 `trace_xxxxxx` 链接打开右抽屉，显示该 trace 所有工具调用：
- **用户原话** ← 触发该工具的 user_message（PII 脱敏）
- **💭 LLM 推理**（折叠）← assistant_reasoning
- **参数 / payload**（折叠）

## 4.3 实时模式
右上角 **🟢 实时** 切换。开后 WebSocket 推送新事件实时冒头。

## 4.4 过滤
App 名 / 工具名 / 状态 / 用户 ID / 时间范围。

---

# 5. Insights 数据看板

## 5.1 KPI 4 卡片
总调用数 / 错误率 / 平均耗时 / 反馈数。

## 5.2 Token 成本
prompt_tokens × 输入价 + completion_tokens × 输出价。内置定价表：DeepSeek / Qwen / GPT-4o-mini / Claude-3.5。Ollama 本地为 0。

## 5.3 按工具聚合 Top 20
工具 / Mode / 调用数 / 错误数 / 错误率 / 平均耗时。

## 5.4 时间筛选
24h / 7d / 30d，可选 App 维度。

---

# 6. Advisor 改进建议

5 条规则自动扫数据：

| Kind | 触发条件 |
|---|---|
| `high_error_rate` | 工具错误率 > 20% 且 ≥ 5 次调用 |
| `slow_tool` | 工具平均耗时 > 5s 且 ≥ 3 次调用 |
| `low_rating` | 工具收到 ≥ 3 条评分且均分 < 3 |
| `frequent_error_code` | 同一错误码 ≥ 10 次 |
| `unused_tool` | 注册但 30 天 0 调用（仅 30d 时段触发） |

严重度：🔥 紧急 / ⚠️ 警告 / ℹ️ 提示。每条含 rationale + suggested_action。

---

# 7. 🐍 自定义 Python 脚本

OpenAPI 不能覆盖时（老系统、复杂数据处理）：上传 .py 脚本当工具用。

## 7.1 脚本规范

```python
__chuanyi_name__ = "my_tool"
__chuanyi_description__ = "干啥用的"
__chuanyi_render__ = "card"

def chuanyi_run(ctx, args):
    # ctx: 含 ctx.user_context / ctx.trace_id / ctx.log()
    # args: LLM 解析后的 dict
    return {"value": ..., "title": ...}
```

## 7.2 列表页操作
**+ 新建脚本** / **详情/调试** / **删除**

## 7.3 详情 Drawer
- 基础信息
- 版本（v1/v2/...）：上传新版本、设为 active、查代码
- 🧪 调试：填 args (JSON) → 运行 active 版本 → 看输出

---

# 8. v0.3 关键变更

## ✨ 新增
- 模型激活：单激活 → 多激活，App 自由选 model（多 LLM 共存）
- 测试提示语管理（App 详情页）：人工 / AI 建议 / 日志反向生成 / 强制审核
- trace 详情显示用户原话 + LLM 推理
- 调用日志加 user_message / assistant_reasoning / tool_call_seq
- Token 预算（App.daily/monthly_token_budget）+ Fallback chain 启用
- CI 测试集（pytest）：LLM 命中率回归 < 90% → CI 失败

## 🔄 变更
- Playground 顶部"当前模型"改成显示当前 App 用的 model（多激活下可能不同）
- AppsListView 创建 App 时下拉选 active model
- SetupWizardView 模型表 radio → checkbox（多激活）

## ❌ 删除
- JudgeScheduler（用 CI 测试集替代）
- React SDK（保留 Vue）
- LittleMart 双前端架构（一个路由 + ?ai=1 query param）
- BackgroundTaskScheduler 抽象类（过度设计，main.py inline 即可）

---

# 9. 故障排查 FAQ

## Q1: Playground 提示「dev_key 未配置」
去【模型配置】顶部卡片【重新生成】。

## Q2: LLM 调用 401
LLM Provider Key 错或额度用光。改 .env 或重新跑【测试】。

## Q3: chat 返 503 model_not_active
该 App 引用的 model 未激活。去【模型配置】激活，或【App 管理】给该 App 切到其它已激活 model。

## Q4: chat 返 429 budget_exceeded
App 的 daily/monthly_token_budget 用尽。增加预算或等到次日。

## Q5: 工具集 base_url 不可达
看 App 详情工具集状态 = `failed`。`curl <base_url>/openapi.json` 验证。改 URL 后等 60s 自动 refresh。

## Q6: Insights / Advisor 全是空
没数据。先 Playground 跑几个提示。

## Q7: 实时日志连不上
F12 看 WS 失败原因（多半是后端没启动或代理拦截）。

## Q8: Ollama 8B 测试不通过
跑 `bash scripts/diagnose-ollama.sh` 自动诊断。常见：base_url 写成容器名 `ollama:11434`（host 跑后端解析不了）→ 改成 `localhost:11434`。

## Q9: CI 测试集失败
看输出"哪些 prompt 让 LLM 选错"。一般是 description 写得不准 / test_prompts 不够覆盖参数组合 / 升级了 LLM。

---

# 附录：关键路径速查

| 路径 | 用途 |
|---|---|
| `/healthz` | 存活探测 |
| `/v1/chat` | 业务系统调（Bearer Dev Key） |
| `/admin/apps` | App CRUD |
| `/admin/apps/{name}/test-prompts` | 该 App 所有 prompts（按 toolset 分组） |
| `/admin/apps/{name}/all-tools` | 该 App 所有 tools（含无 prompts 的） |
| `/admin/dev-key` | Dev Key 查看 / 重新生成 |
| `/admin/models/list?status=active` | 已激活模型 |
| `/admin/openapi/import` | 导入 OpenAPI |
| `/admin/scripts` | Python 脚本 CRUD + 版本 |
| `/admin/insights/*` | 聚合查询 |
| `/admin/advisor/suggestions` | Advisor 规则触发 |
| `/admin/logs/stream` (WS) | 实时日志推送 |
| `/admin/logs/trace/{id}` | trace 详情（含 user_message + reasoning） |
| `/admin/tools/{id}/suggest-prompts` | AI 辅助生成 prompts 草稿 |
| `/admin/tools/{id}/from-logs` | 从真实日志反向生成 prompts |
| `/admin/tools/{id}/test-prompts` (PUT) | 保存编辑后的 prompts |
