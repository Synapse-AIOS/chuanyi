# macOS 一键脚本（开发环境）

封装了首次搭建过程中踩过的所有坑。脚本默认 zsh + Apple Silicon 也通用。

## 快速开始（首次）

```bash
cd /path/to/chuanyi
bash scripts/mac-install.sh
```

脚本会自动做这 8 步：

1. 检查 Python 3.11+ / Node 20+ / Docker（缺什么提示装什么）
2. 装 pnpm（如果系统没有）
3. 创建 `.venv`
4. 装后端依赖（含 **bcrypt<4.0** 兼容修复 —— passlib 1.7.4 不兼容 bcrypt 4.x）
5. 装前端依赖（控制台 + SDK monorepo，**两个都要 pnpm**）
6. 自动写 `.env`（含 `DATABASE_URL=...localhost...` —— 本机直接跑必需，否则 asyncpg 解析不到容器名 `postgres`）
7. 起 Docker postgres + redis，等 healthy
8. 跑 alembic 迁移 + bootstrap 种子（输出 dev API Key）

完成后会打印 `DEV API KEY`，请保存。

## 日常使用

| 场景 | 命令 |
|---|---|
| 启动后端 | `bash scripts/mac-up.sh` |
| 启动控制台（**新终端**）| `bash scripts/mac-console.sh` |
| **想直接敲 `chuanyi xxx` 命令**（如 `chuanyi tool test`）| 当前终端跑 `chuanyi_activate`（首次需 `source ~/.zshrc`），或开新终端进项目自动激活 |
| 跑单测 | `bash scripts/mac-test.sh` |
| 跑单测 + 前端类型检查 | `bash scripts/mac-test.sh all` |
| 停 Docker | `bash scripts/mac-down.sh` |
| 重置数据库（保留 venv）| `bash scripts/mac-reset.sh` |

> **`mac-up.sh` 已自动跑 bootstrap seed**——清完 DB 重起也不用再手动 `chuanyi bootstrap`。
> bootstrap 是幂等的：DB 已有数据 → 跳过；DB 空 → 自动写入默认 model + demo-app + dev API Key（key 持久化在 `data/.dev_key`）。

### `chuanyi_activate` 怎么来的

`mac-install.sh` / `mac-up.sh` / `mac-console.sh` 启动时会自动幂等地往 `~/.zshrc` 注入一段（标记成 `>>> chuanyi venv auto-activate >>>`）：

- 一个 `chuanyi_activate` 函数：手动激活 venv + 加载 `.env`
- 一个 `chpwd` hook：`cd` 进 chuanyi 项目目录时自动激活

**首次注入后**：当前终端需要 `source ~/.zshrc` 一次让它生效；之后所有新终端 / `cd` 进项目都会自动加载，不用再手敲 `source .venv/bin/activate`。

**手动卸载**：编辑 `~/.zshrc` 删掉 `>>> chuanyi venv auto-activate >>>` 到 `<<< chuanyi venv auto-activate <<<` 之间的内容。

## 手工版本（理解每一步）

如果不想用脚本：

```bash
# 1. venv
python3.12 -m venv .venv
source .venv/bin/activate

# 2. 后端依赖
pip install -e ".[dev]"
pip install 'bcrypt<4.0'        # ⚠ 关键修复：passlib + bcrypt 4.x 不兼容

# 3. 前端依赖
npm install -g pnpm             # 或 curl -fsSL https://get.pnpm.io/install.sh | sh -
cd chuanyi-console && pnpm install && cd ..
cd chuanyi-chat-ui && pnpm install && cd ..

# 4. .env
cat > .env <<EOF
DB_PASSWORD=devpass123
ENCRYPTION_KEY=0123456789abcdef0123456789abcdef
JWT_SECRET=dev-jwt-secret
BOOTSTRAP_ADMIN_PASSWORD=admin123
DATABASE_URL=postgresql+asyncpg://chuanyi:devpass123@localhost:5432/chuanyi
EOF

# 5. 起 docker
docker compose up -d postgres redis

# 6. 加载 .env 到 shell（不加这步 alembic 取不到 DATABASE_URL）
set -a; source .env; set +a

# 7. 迁移（用 python -m alembic 而不是 alembic，避免被系统旧 alembic 截胡）
python -m alembic upgrade head

# 8. bootstrap 种子（输出 API Key）
chuanyi bootstrap
```

## 踩过的坑全记录

| 现象 | 根因 | 修法 |
|---|---|---|
| `command not found: pnpm` | Mac 默认没装 pnpm | `npm i -g pnpm` 或脚本自动装 |
| `docker compose ps` 报 `DB_PASSWORD missing` | 没有 `.env` 文件（只有 `.env.example`） | 拷贝 `.env.example` → `.env` 并填值 |
| `alembic: NameError: datetime \| None` | 系统 PATH 里的 alembic 是 Python 3.9 装的，不认 PEP 604 联合类型 | 用 `python -m alembic upgrade head` 强制走 venv |
| `unexpected connection_lost()` 来自 asyncpg | settings 默认 `host=postgres`（Docker 网络名），Mac 本机解析不到 | 在 `.env` 里加 `DATABASE_URL=...localhost...` |
| `malformed array literal: "[]"` | 迁移里 PG ARRAY 默认值用了 JSON 风格 `'[]'`，PG 数组字面量是 `'{}'` | 已修：迁移 001 按 dialect 区分 |
| `bcrypt has no attribute __about__` + `password cannot be longer than 72 bytes` | passlib 1.7.4 探测 bcrypt 4.x 兼容性时炸掉 | `pip install 'bcrypt<4.0'`；已 pin 到 pyproject.toml |
| `chuanyi: No such command 'bootstrap'` | CLI 之前没暴露 bootstrap 子命令 | 已加：`cli/main.py` 增加 `@app.command() bootstrap` |
| Playground 报 `HTTP 401: API key is invalid or revoked` | DB 被清空（DROP SCHEMA / mac-reset）后只跑了 `mac-up.sh`，alembic 建了表但没 seed，`api_keys` 表空 | `mac-up.sh` 现在已自动跑 bootstrap；如果你用的是更老的版本：手动 `chuanyi bootstrap`（明文 key 仍在 `data/.dev_key`，会被复用） |

## 验证清单

跑完 `mac-install.sh` 后，按顺序验证：

```bash
# 1. 表都建好了（应该 14 张）
docker exec chuanyi-postgres psql -U chuanyi -c "\dt"

# 2. seed 数据存在
docker exec chuanyi-postgres psql -U chuanyi -c "SELECT name FROM apps; SELECT name FROM models;"

# 3. 后端起得来
bash scripts/mac-up.sh
# 另一个终端
curl http://localhost:8000/healthz
curl http://localhost:8000/metrics | head

# 4. Admin API
export CHUANYI_KEY=<你的 dev API Key>
curl -s http://localhost:8000/admin/apps -H "Authorization: Bearer $CHUANYI_KEY" | python -m json.tool

# 5. 控制台（另一个终端）
bash scripts/mac-console.sh
# 浏览器打开 http://localhost:5173
```
