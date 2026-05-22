<div align="right">

[English](README.en.md) · **中文**

</div>

# 传译 ChuanYi

> **给传统业务系统加 AI 对话能力 —— 不重写 UI、不改 API、不锁行业。**

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Vue 3](https://img.shields.io/badge/vue-3.5-42b883.svg)](https://vuejs.org/)
[![Status: Alpha](https://img.shields.io/badge/status-alpha-orange.svg)](#-状态-与-roadmap)

ChuanYi（传译）是一个**行业通用**的语义路由中间件，把已有业务系统（ERP / CRM / OA / 工单 / 库存 / WMS 等）的 HTTP API 通过 **OpenAPI 注解零代码**包装成对话能力。最终用户在原系统里多了一个对话框，就能用自然语言完成原本要点 5 层菜单的操作。

类比：**Twilio** 给系统加短信、**Stripe** 加支付、**Auth0** 加认证、**ChuanYi** 加对话操作能力。

> ⚠️ **Alpha 阶段**：目前没有内置 admin 鉴权。本机 / 内网 / 小团队封闭环境可放心跑；**不要直接暴露到公网**。详见 [状态与 Roadmap](#-状态-与-roadmap)。

---

## 🚀 5 分钟跑通

需要：Node 20+、Docker（Python 由 `uv` 自动装）

```bash
git clone https://github.com/Synapse-AIOS/chuanyi.git
cd chuanyi

# macOS
bash scripts/mac-install.sh    # 一次性装：Python + 前端 + Docker 依赖 + alembic + seed
bash scripts/mac-up.sh         # 启后端
bash scripts/mac-console.sh    # 启前端（另开终端）

# Linux 把 mac- 换成 linux-
```

启动后打开：

| 地址 | 用途 |
|---|---|
| http://localhost:5173 | 管理控制台（配模型 / 应用 / 工具） |
| http://localhost:8000/healthz | 后端健康检查 |
| http://localhost:9100 | LittleMart Demo（集成范例，跑通后可用 Playground 体验） |

详细安装说明、生产部署、故障排查见 [安装部署](#-安装部署)。

---

## 🏗 整体架构

```
┌──────────────────────────────────────────────────────────┐
│  ChuanYi（中间件 / 行业通用）                            │
│  • LLM 编排（OpenAI / Claude / Ollama / DeepSeek...）    │
│  • OpenAPI → Tool Schema 自动派生                        │
│  • 16 种 Action 渲染语义（table / chart / card / form…） │
│  • e-context 透传业务身份（HMAC 签名，零信任）           │
└──────────────────────────────────────────────────────────┘
              ↑ OpenAPI 注解             ↓ Action 渲染
┌──────────────────────────────────────────────────────────┐
│  你的业务系统（任意：ERP / CRM / OA / 自建 / 第三方）   │
│  • 写 HTTP API，加 x-cy-* 注解                           │
│  • 嵌入 widget，传 e-context                             │
└──────────────────────────────────────────────────────────┘
```

ChuanYi **不存业务数据、不渲染业务 UI、不执行业务逻辑**——它只做语义翻译。

---

## 🤔 为什么用 ChuanYi

直接接 LLM 看似不难，但**每接一个业务系统都得重写一遍胶水**。ChuanYi 把"加 AI 对话"这件事变成行业通用基础设施：

| 你的痛点 | 自己接 LLM | ChuanYi 的解法 |
|---|---|---|
| 每接一个系统都要写胶水 | prompt / tool schema / SSE / Action 全写一遍 | OpenAPI 注解协议（`x-cy-*`），后端无侵入 |
| 厂商绑定 | 换 LLM 重写一半代码 | 10+ 模型适配器统一抽象，Console 一键切 |
| 身份穿透 / 越权 | 自己造 JWT 或共享 secret | e-context 协议：业务系统 HMAC 签名透传，中间件零信任 |
| LLM 编造数据 | "VIP 占 30%" 实际 3.8% | Action Summary 协议：真实数据精炼回喂，禁止 LLM 编百分比 |
| UI 渲染碎片化 | 每种数据自己写组件 | 16 种标准 Action（table / chart / card / form / receipt …） |
| 行业绑定 | 医疗 SaaS 接完了卖不动金融 | 行业无关，业务逻辑全在客户的 OpenAPI 里 |

---

## ✨ 核心特性

- 🌐 **行业通用** —— 不绑定医疗 / 金融 / 政务等任何具体行业
- 🌿 **棕地路径** —— 给已有系统加 AI，不让客户重写 UI、不让客户改 API
- 🤖 **多模型** —— 内置 OpenAI / Anthropic / Gemini / DeepSeek / Qwen / GLM / Moonshot / 本地 Ollama 等 10+ 模型适配
- 🎨 **白标 SDK** —— 嵌入业务系统，最终用户感知不到中间件
- 🔐 **e-context 身份透传** —— HMAC 签名的不透明载荷，无需共享 JWT secret
- 📊 **16 种 Action** —— table / chart / card / form / receipt / link…前端渲染一致
- 📈 **可观测** —— Trace / Audit / Metrics / Feedback 全栈支持
- 🐍 **跨平台** —— `mac-*` 和 `linux-*` 两套对称脚本，各走各的逻辑

---

## 🧱 三个不变量

ChuanYi 的所有设计决策都建立在这三条之上，任何违反它们的提案都不会被接受：

```
1. 不存业务数据    —— 业务数据始终在外部系统
2. 不渲染业务 UI    —— ChuanYi 只产出 Action，UI 由业务系统渲染
3. 不执行业务逻辑   —— ChuanYi 是翻译器，不是业务执行者
```

这三条是 ChuanYi 跟"自研 AI 中台"的根本区别——我们做基础设施，不抢业务方的地盘。

---

## 📦 安装部署

### 本地开发

> macOS 和 Linux **完全独立的两套脚本**，互不依赖。

**macOS**：

```bash
bash scripts/mac-install.sh       # 一次性装好
bash scripts/mac-up.sh            # 启动后端（前台）
bash scripts/mac-console.sh       # 启动前端（另开终端）
bash scripts/mac-down.sh          # 停 Docker 容器
bash scripts/mac-test.sh          # 跑测试
```

**Linux**：

```bash
bash scripts/linux-install.sh     # 一次性装好（末尾会问是否注册 systemd）
bash scripts/linux-up.sh          # 启动（dev 模式：前端后台 + 后端前台，热重载）
bash scripts/linux-down.sh        # 停止
bash scripts/linux-test.sh        # 跑测试
```

Linux 常用参数：

```bash
bash scripts/linux-install.sh --no-docker     # 跳过 Docker 起 PG/Redis（自备）
bash scripts/linux-install.sh --build         # 装完顺手 build 前端生产产物
bash scripts/linux-install.sh --systemd       # 自动注册 systemd 服务（无交互）

bash scripts/linux-up.sh --prod               # 生产模式：uvicorn workers=4 + vite preview
bash scripts/linux-up.sh --be-only            # 只启后端
```

### 生产部署（Linux 服务器）

最简流程：装完后回答「是」给 systemd 提问，开机自启 + 崩溃自重启都搞定。

```bash
# 1. 拷源码到 /opt/chuanyi
sudo mkdir -p /opt/chuanyi && sudo cp -r . /opt/chuanyi/
sudo useradd -r -s /sbin/nologin chuanyi 2>/dev/null || true
sudo chown -R chuanyi:chuanyi /opt/chuanyi

# 2. 装 + 自动注册 systemd
cd /opt/chuanyi
sudo -u chuanyi bash scripts/linux-install.sh --build --systemd

# 3. 看状态 / 日志
sudo systemctl status chuanyi-backend
sudo journalctl -u chuanyi-backend -f
```

更细的部署说明、安全加固、nginx 反代见 [deploy/systemd/README.md](deploy/systemd/README.md)。

**生产建议**：前端用 nginx 静态 serve `chuanyi-console/dist/` + 反代 `/api` → 8000，性能远超 vite preview。

### Docker

仓库自带 `docker-compose.yaml`，单机一键起：

```bash
docker compose up -d
```

---

## 🗂 项目结构

```
chuanyi/                # 后端 Python 包 (FastAPI + LangGraph)
cli/                    # chuanyi 命令行工具
chuanyi-console/        # 管理控制台 (Vue 3 + Vite)
chuanyi-chat-ui/        # 嵌入业务系统的对话 SDK (Vue / React 双版本)
demos/littlemart/       # 集成 demo（小型电商，文档示例都用它）
tests/                  # unit / integration / e2e
migrations/             # Alembic 数据库迁移
deploy/systemd/         # Linux systemd 部署模板
docs/                   # 公开文档（见下方索引）
scripts/                # 所有入口脚本（mac-* / linux-* 两套对称）
chuanyi.yaml            # 主配置（非 secret）
.env.example            # secret 模板
```

入口脚本两套对称（互不依赖）：

| 操作 | macOS | Linux |
|---|---|---|
| 装 | `scripts/mac-install.sh` | `scripts/linux-install.sh` |
| 启动 | `scripts/mac-up.sh` | `scripts/linux-up.sh` |
| 停止 | `scripts/mac-down.sh` | `scripts/linux-down.sh` |
| 测试 | `scripts/mac-test.sh` | `scripts/linux-test.sh` |

---

## 📚 文档索引

| 文档 | 用途 | 适合谁 |
|---|---|---|
| [docs/ChuanYi-用户手册.md](docs/ChuanYi-用户手册.md) | 产品功能、Console 使用 | 运营 / 实施 |
| [docs/ChuanYi-集成开发指南.md](docs/ChuanYi-集成开发指南.md) | OpenAPI 怎么写、widget 怎么嵌、e-context 怎么签（以 LittleMart 为例）| 客户端开发 |
| [docs/LittleMart-设计模式手册.md](docs/LittleMart-设计模式手册.md) | LittleMart 9 个集成模式 + 可复制 OpenAPI 片段，改造自己业务系统照着抄 | 客户端开发 |
| [docs/Configuration.md](docs/Configuration.md) | 配置策略：`.env` vs `chuanyi.yaml` 边界 | 部署 / 运维 |
| [CONTRIBUTING.md](CONTRIBUTING.md) | 贡献指南 | 贡献者 |
| [CHANGELOG.md](CHANGELOG.md) | 版本变更 | 所有人 |

---

## 🚦 状态 与 Roadmap

- **当前版本**：v0.4.4（Alpha）
- **生产可用度**：MVP 级，适合 demo / POC / 内网试点
- **下一里程碑**：v0.5 widget 嵌入协议（设计已完成，开发中）
- **路线图**：v0.5 widget → v0.6 多租户 + admin 鉴权 → v0.7 Workflow 编排 → v1.0 GA

详见 [CHANGELOG.md](CHANGELOG.md)。

---

## 🤝 贡献 / 商业合作

欢迎 issue、PR、文档改进、demo 共建。先看 [CONTRIBUTING.md](CONTRIBUTING.md)。

议题分类（GitHub Labels）：`bug` · `enhancement` · `docs` · `good-first-issue` · `protocol`

**商业 License / 定制开发 / 企业咨询 / demo 共建** —— 邮件联系：[synapse-os@proton.me](mailto:synapse-os@proton.me)

---

## ⚖️ License

[GNU AGPL v3 or later](LICENSE)

可以免费用、改、商用，但**修改后发布或对外提供 SaaS 必须开源**（含修改部分）。

需要不受 AGPLv3 约束的**商业 license**：邮件 [synapse-os@proton.me](mailto:synapse-os@proton.me)。

---

<div align="center">

*"小而精，不大作。"*

</div>
