#!/usr/bin/env bash
# ChuanYi - macOS 一键安装脚本
#
# 把首次环境搭建中所有踩过的坑封装进来：
#   1. 检查 Python 3.11+ / Node 20+
#   2. 装 pnpm（如果没装）
#   3. 创建 .venv 并装后端依赖（含 bcrypt<4.0 兼容修复）
#   4. 装前端依赖（chuanyi-console + chuanyi-chat-ui monorepo）
#   5. 创建 .env（如果不存在）
#   6. 起 Docker postgres + redis
#   7. 跑 alembic 迁移
#   8. bootstrap 种子（输出 dev API Key）
#
# 用法：bash scripts/mac-install.sh

set -euo pipefail

# 颜色
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

step() { echo -e "\n${BLUE}━━━ $1 ━━━${NC}"; }
ok()   { echo -e "${GREEN}✓ $1${NC}"; }
warn() { echo -e "${YELLOW}⚠ $1${NC}"; }
err()  { echo -e "${RED}✗ $1${NC}" >&2; }

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# ─────────────────────────────────────────────────────────────
# 1. 前置依赖检查
# ─────────────────────────────────────────────────────────────
step "1/8 检查前置依赖（Python / Node / Docker）"

PYTHON_BIN=""
for cand in python3.12 python3.11 python3; do
  if command -v "$cand" &>/dev/null; then
    ver=$("$cand" -c 'import sys;print("%d.%d"%sys.version_info[:2])')
    major=$(echo "$ver" | cut -d. -f1)
    minor=$(echo "$ver" | cut -d. -f2)
    if [ "$major" -ge 3 ] && [ "$minor" -ge 11 ]; then
      PYTHON_BIN="$cand"
      ok "Python $ver  (使用 $cand)"
      break
    fi
  fi
done
if [ -z "$PYTHON_BIN" ]; then
  err "需要 Python 3.11+，未找到。请先：brew install python@3.12"
  exit 1
fi

if ! command -v node &>/dev/null; then
  err "未找到 node。请先：brew install node@20"
  exit 1
fi
node_ver=$(node -v | tr -d 'v' | cut -d. -f1)
if [ "$node_ver" -lt 20 ]; then
  err "需要 Node 20+，当前 $(node -v)。brew install node@20"
  exit 1
fi
ok "Node $(node -v)"

if ! command -v docker &>/dev/null; then
  err "未找到 docker。请先安装 Docker Desktop for Mac"
  exit 1
fi
if ! docker info &>/dev/null; then
  err "Docker 守护进程没启动，先打开 Docker Desktop。"
  exit 1
fi
ok "Docker 已就绪"

# ─────────────────────────────────────────────────────────────
# 2. pnpm
# ─────────────────────────────────────────────────────────────
step "2/8 检查 pnpm"

if ! command -v pnpm &>/dev/null; then
  warn "pnpm 未安装，自动装一份…"
  curl -fsSL https://get.pnpm.io/install.sh | sh -
  # 让当前 shell 立刻能用
  export PNPM_HOME="$HOME/Library/pnpm"
  export PATH="$PNPM_HOME:$PATH"
fi
if ! command -v pnpm &>/dev/null; then
  err "pnpm 装好了但 PATH 没生效，重开终端再跑一次本脚本。"
  exit 1
fi
ok "pnpm $(pnpm -v)"

# ─────────────────────────────────────────────────────────────
# 3. .venv + 后端依赖
# ─────────────────────────────────────────────────────────────
step "3/8 创建虚拟环境 .venv"

if [ ! -d ".venv" ]; then
  "$PYTHON_BIN" -m venv .venv
  ok "已创建 .venv"
else
  ok ".venv 已存在，跳过"
fi

# shellcheck disable=SC1091
source .venv/bin/activate
ok "venv 激活：$(which python)"

step "4/8 装后端依赖"
pip install --upgrade pip wheel >/dev/null
pip install -e ".[dev]"
# 关键修复：passlib 1.7.4 与 bcrypt 4.x 不兼容
pip install 'bcrypt<4.0' --upgrade-strategy only-if-needed >/dev/null
ok "后端依赖装完（含 bcrypt<4.0 兼容修复）"

# ─────────────────────────────────────────────────────────────
# 5. 前端依赖
# ─────────────────────────────────────────────────────────────
step "5/8 装前端依赖（控制台 + SDK monorepo）"

(cd chuanyi-console && pnpm install --silent)
ok "chuanyi-console 装完"

(cd chuanyi-chat-ui && pnpm install --silent)
ok "chuanyi-chat-ui SDK 装完"

# ─────────────────────────────────────────────────────────────
# 6. .env
# ─────────────────────────────────────────────────────────────
step "6/8 准备 .env"

if [ ! -f ".env" ]; then
  cat > .env <<'EOF'
# ChuanYi 开发环境配置
# 生产请改用 secrets manager / 环境变量
DB_PASSWORD=devpass123
ENCRYPTION_KEY=0123456789abcdef0123456789abcdef
JWT_SECRET=dev-jwt-secret-please-change-in-prod
BOOTSTRAP_ADMIN_PASSWORD=admin123

# 关键：本机直接跑 alembic / chuanyi 时连 localhost；
# 容器内跑（docker compose up chuanyi）时 settings 默认走 host=postgres。
DATABASE_URL=postgresql+asyncpg://chuanyi:devpass123@localhost:5432/chuanyi
EOF
  ok "已生成 .env（默认开发凭据）"
else
  ok ".env 已存在，保留现有值"
fi

# ─────────────────────────────────────────────────────────────
# 7. 起 Docker postgres + redis
# ─────────────────────────────────────────────────────────────
step "7/8 启动 Postgres + Redis"

docker compose up -d postgres redis

# 等 postgres healthy
echo "等待 Postgres healthy ..."
for i in {1..30}; do
  status=$(docker inspect -f '{{.State.Health.Status}}' chuanyi-postgres 2>/dev/null || echo "")
  if [ "$status" = "healthy" ]; then
    ok "Postgres healthy"
    break
  fi
  sleep 1
done

# ─────────────────────────────────────────────────────────────
# 8. 数据库迁移 + bootstrap
# ─────────────────────────────────────────────────────────────
step "8/8 数据库迁移 + bootstrap 种子"

# 加载 .env 到当前 shell（让 DATABASE_URL 生效）
set -a
# shellcheck disable=SC1091
source .env
set +a

# 用 venv 的 python -m alembic（避免被系统 alembic 截胡）
python -m alembic upgrade head
ok "Alembic 迁移完成"

# bootstrap 种子（已存在数据会自动跳过）
if chuanyi bootstrap; then
  ok "Bootstrap 完成"
else
  warn "bootstrap 命令找不到，回退用 python -m cli.main"
  python -m cli.main bootstrap || true
fi

# ─────────────────────────────────────────────────────────────
# 完成
# ─────────────────────────────────────────────────────────────
# 自动维护 ~/.zshrc 注入 chuanyi_activate 函数
# shellcheck disable=SC1091
source "$(dirname "$0")/_zshrc-snippet.sh"
ensure_zshrc_snippet "$PROJECT_ROOT"

cat <<EOF

${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}
${GREEN}✓ ChuanYi 开发环境就绪${NC}
${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}

下一步：

  ${BLUE}# 1) 选模型（向导式：本地 / 国内 / 海外 / 自定义）${NC}
  chuanyi setup-model

  ${BLUE}# 2) 启动后端 + 控制台（两个终端）${NC}
  bash scripts/mac-up.sh
  bash scripts/mac-console.sh

  ${BLUE}# 跑单元测试${NC}
  bash scripts/mac-test.sh

  ${BLUE}# 关掉 Docker 容器${NC}
  bash scripts/mac-down.sh

API Key 在上面的输出里（搜 "DEV API KEY"）。
~/.zshrc 已注入 chuanyi_activate 函数；新终端 cd 进项目目录会自动激活。

EOF
