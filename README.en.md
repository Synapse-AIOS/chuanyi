<div align="right">

**English** · [中文](README.md)

</div>

# ChuanYi

> **Add AI conversation to legacy business systems — without rewriting UI, changing APIs, or being locked to any industry.**

[![License: AGPL v3](https://img.shields.io/badge/License-AGPL_v3-blue.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Vue 3](https://img.shields.io/badge/vue-3.5-42b883.svg)](https://vuejs.org/)
[![Status: Alpha](https://img.shields.io/badge/status-alpha-orange.svg)](#-status--roadmap)

ChuanYi (传译, "translator") is an **industry-agnostic semantic routing middleware**. It wraps any existing business system's HTTP API (ERP, CRM, OA, ticketing, inventory, WMS, etc.) into a conversational interface **via OpenAPI annotations alone** — zero glue code on the backend. End users gain a chat box inside their existing app and can do in one sentence what used to take five menu clicks.

Think of it as: **Twilio** for SMS, **Stripe** for payments, **Auth0** for auth — **ChuanYi** for AI conversation.

> ⚠️ **Alpha**: No built-in admin authentication yet. Safe for local / intranet / closed-network use; **do NOT expose to the public internet without an external auth layer**. See [Status & Roadmap](#-status--roadmap).

---

## 🚀 5-minute quickstart

Requirements: Node 20+, Docker (Python is auto-installed by `uv`).

```bash
git clone https://github.com/Synapse-AIOS/chuanyi.git
cd chuanyi

# macOS
bash scripts/mac-install.sh    # installs Python + frontend + Docker deps + alembic + seed
bash scripts/mac-up.sh         # start backend
bash scripts/mac-console.sh    # start frontend (in a second terminal)

# Linux: replace mac- with linux-
```

Once running:

| URL | Purpose |
|---|---|
| http://localhost:5173 | Admin console (models / apps / tools) |
| http://localhost:8000/healthz | Backend health check |
| http://localhost:9100 | LittleMart demo (reference integration; test it through Playground) |

For detailed install / production deployment / troubleshooting, see [Install & Deploy](#-install--deploy).

---

## 🏗 Architecture

```
┌──────────────────────────────────────────────────────────┐
│  ChuanYi (middleware, industry-agnostic)                 │
│  • LLM orchestration (OpenAI / Claude / Ollama / ...)    │
│  • OpenAPI → Tool Schema auto-derivation                 │
│  • 16 Action types (table / chart / card / form / ...)   │
│  • e-context: business identity passthrough (HMAC)       │
└──────────────────────────────────────────────────────────┘
              ↑ OpenAPI annotations    ↓ Action rendering
┌──────────────────────────────────────────────────────────┐
│  Your business system (any ERP / CRM / OA / custom)     │
│  • Write HTTP APIs with x-cy-* annotations               │
│  • Embed the widget, pass e-context                      │
└──────────────────────────────────────────────────────────┘
```

ChuanYi **stores no business data, renders no business UI, executes no business logic** — it does semantic translation only.

---

## 🤔 Why ChuanYi

Plugging an LLM directly into your app seems easy, but **every system needs the same glue code rewritten**. ChuanYi makes "add AI conversation" a piece of generic infrastructure:

| Your pain point | DIY LLM integration | ChuanYi's answer |
|---|---|---|
| Glue code per system | Write prompts / tool schemas / SSE / Action handling from scratch | OpenAPI annotation protocol (`x-cy-*`), no backend changes |
| Vendor lock-in | Switching LLMs means rewriting half the code | 10+ model adapters with a unified abstraction, one click in console |
| Identity passthrough | Roll your own JWT or share a secret | e-context protocol: business system signs an HMAC payload, middleware is zero-trust |
| LLM hallucinations | "VIPs are 30%" (actual: 3.8%) | Action Summary protocol: real data fed back to the LLM, no percentages invented |
| Fragmented UI rendering | Write a component per data shape | 16 standard Action types (table / chart / card / form / receipt / ...) |
| Industry lock-in | Built a healthcare SaaS, can't sell into finance | Industry-neutral — business logic lives in the customer's OpenAPI |

---

## ✨ Features

- 🌐 **Industry-neutral** — no lock-in to healthcare, finance, gov, etc.
- 🌿 **Brownfield-friendly** — add AI to existing systems without rewriting UI or changing APIs
- 🤖 **Multi-model** — OpenAI, Anthropic, Gemini, DeepSeek, Qwen, GLM, Moonshot, local Ollama, and more
- 🎨 **White-label SDK** — embed in business systems; end users never see the middleware
- 🔐 **e-context identity passthrough** — opaque HMAC-signed payloads, no shared JWT secret
- 📊 **16 Action types** — table / chart / card / form / receipt / link / ... consistent frontend rendering
- 📈 **Observability** — Trace / Audit / Metrics / Feedback across the stack
- 🐍 **Cross-platform** — symmetric `mac-*` and `linux-*` scripts, each native to its OS

---

## 🧱 Three invariants

Every design decision in ChuanYi rests on these three rules. Any proposal that violates them is rejected:

```
1. No business data storage   — data lives in external systems
2. No business UI rendering   — ChuanYi emits Actions; UI is rendered by the host app
3. No business logic execution — ChuanYi is a translator, not an executor
```

These invariants are what separates ChuanYi from yet-another "AI middle platform" — we build infrastructure, not a competitor to our customers' business apps.

---

## 📦 Install & Deploy

### Local development

> macOS and Linux ship as **two completely separate script sets**. They don't share logic.

**macOS**:

```bash
bash scripts/mac-install.sh       # one-shot setup
bash scripts/mac-up.sh            # start backend (foreground)
bash scripts/mac-console.sh       # start frontend (second terminal)
bash scripts/mac-down.sh          # stop Docker containers
bash scripts/mac-test.sh          # run tests
```

**Linux**:

```bash
bash scripts/linux-install.sh     # one-shot setup (will ask about systemd at the end)
bash scripts/linux-up.sh          # start (dev mode: frontend background + backend foreground, hot reload)
bash scripts/linux-down.sh        # stop
bash scripts/linux-test.sh        # run tests
```

Linux flags:

```bash
bash scripts/linux-install.sh --no-docker     # skip Docker (BYO Postgres/Redis)
bash scripts/linux-install.sh --build         # also build frontend production bundle
bash scripts/linux-install.sh --systemd       # non-interactive systemd registration

bash scripts/linux-up.sh --prod               # production: uvicorn workers=4 + vite preview
bash scripts/linux-up.sh --be-only            # backend only
```

### Production (Linux server)

Easiest path: say "yes" to systemd when installing — autostart and crash-restart are taken care of.

```bash
# 1. copy source to /opt/chuanyi
sudo mkdir -p /opt/chuanyi && sudo cp -r . /opt/chuanyi/
sudo useradd -r -s /sbin/nologin chuanyi 2>/dev/null || true
sudo chown -R chuanyi:chuanyi /opt/chuanyi

# 2. install + register systemd
cd /opt/chuanyi
sudo -u chuanyi bash scripts/linux-install.sh --build --systemd

# 3. status / logs
sudo systemctl status chuanyi-backend
sudo journalctl -u chuanyi-backend -f
```

For deployment details, hardening, and nginx reverse proxy, see [deploy/systemd/README.md](deploy/systemd/README.md).

**Production tip**: serve `chuanyi-console/dist/` from nginx and reverse-proxy `/api` to `:8000`. Much faster than `vite preview`.

### Docker

A `docker-compose.yaml` ships in the repo:

```bash
docker compose up -d
```

---

## 🗂 Project layout

```
chuanyi/                # backend Python package (FastAPI + LangGraph)
cli/                    # chuanyi CLI tool
chuanyi-console/        # admin console (Vue 3 + Vite)
chuanyi-chat-ui/        # embeddable chat SDK (Vue / React)
demos/littlemart/       # reference integration (small e-commerce, all docs use it)
tests/                  # unit / integration / e2e
migrations/             # Alembic database migrations
deploy/systemd/         # Linux systemd templates
docs/                   # public docs (see index below)
scripts/                # entry-point scripts (symmetric mac-* / linux-*)
chuanyi.yaml            # main config (non-secret)
.env.example            # secret template
```

Entry-point scripts come as two symmetric sets:

| Action | macOS | Linux |
|---|---|---|
| Install | `scripts/mac-install.sh` | `scripts/linux-install.sh` |
| Start | `scripts/mac-up.sh` | `scripts/linux-up.sh` |
| Stop | `scripts/mac-down.sh` | `scripts/linux-down.sh` |
| Test | `scripts/mac-test.sh` | `scripts/linux-test.sh` |

---

## 📚 Documentation

| Doc | Purpose | Audience |
|---|---|---|
| [docs/ChuanYi-用户手册.md](docs/ChuanYi-用户手册.md) | Product features, Console usage | Ops / implementers |
| [docs/ChuanYi-集成开发指南.md](docs/ChuanYi-集成开发指南.md) | How to write OpenAPI annotations, embed the widget, sign e-context (LittleMart walkthrough) | Customer developers |
| [docs/LittleMart-设计模式手册.md](docs/LittleMart-设计模式手册.md) | 9 integration patterns from LittleMart plus copy-pasteable OpenAPI snippets | Customer developers |
| [docs/Configuration.md](docs/Configuration.md) | Configuration strategy: `.env` vs `chuanyi.yaml` boundary | Ops / DevOps |
| [CONTRIBUTING.md](CONTRIBUTING.md) | Contribution guide | Contributors |
| [CHANGELOG.md](CHANGELOG.md) | Release notes | Everyone |

---

## 🚦 Status & Roadmap

- **Current version**: v0.4.4 (Alpha)
- **Production readiness**: MVP — suitable for demos, POCs, intranet pilots
- **Next milestone**: v0.5 widget embed protocol (design done, in development)
- **Roadmap**: v0.5 widget → v0.6 multi-tenant + admin auth → v0.7 workflow orchestration → v1.0 GA

See [CHANGELOG.md](CHANGELOG.md).

---

## 🤝 Contributing & Commercial

Issues, PRs, doc improvements, and demo contributions all welcome. Start with [CONTRIBUTING.md](CONTRIBUTING.md).

Issue labels: `bug` · `enhancement` · `docs` · `good-first-issue` · `protocol`

**Commercial licenses, custom development, enterprise consulting, demo co-builds** — email [synapse-os@proton.me](mailto:synapse-os@proton.me).

---

## ⚖️ License

[GNU AGPL v3 or later](LICENSE)

You can use, modify, and run ChuanYi commercially for free — but **distributing modified versions or providing it as SaaS requires releasing your changes under AGPLv3**.

Need a **commercial license without the AGPLv3 obligation**? Email [synapse-os@proton.me](mailto:synapse-os@proton.me).

---

<div align="center">

*"Small and sharp, not big and bloated."*

</div>
