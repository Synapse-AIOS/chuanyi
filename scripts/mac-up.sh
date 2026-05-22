#!/usr/bin/env bash
# 日常启动：postgres + redis + 后端（前台）
#
# 控制台单独开终端跑：bash scripts/mac-console.sh
#
# 用法：bash scripts/mac-up.sh

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

GREEN='\033[0;32m'
BLUE='\033[0;34m'
YELLOW='\033[1;33m'
NC='\033[0m'

if [ ! -d ".venv" ]; then
  echo "未找到 .venv，请先：bash scripts/mac-install.sh"
  exit 1
fi
if [ ! -f ".env" ]; then
  echo "未找到 .env，请先：bash scripts/mac-install.sh"
  exit 1
fi

# 自动维护 ~/.zshrc 中的 chuanyi_activate 函数（首次跑时注入；之后只 update）
# shellcheck disable=SC1091
source "$(dirname "$0")/_zshrc-snippet.sh"
ensure_zshrc_snippet "$PROJECT_ROOT"

# shellcheck disable=SC1091
source .venv/bin/activate
set -a
# shellcheck disable=SC1091
source .env
set +a

# 起依赖（含自愈：补 .env 密码、清坏 PG volume、跑迁移）
# 详见 scripts/_docker-up.sh
bash "$(dirname "$0")/_docker-up.sh"

# Bootstrap seed —— 幂等，DB 已有数据时直接跳过（输出 bootstrap_skipped_db_not_empty）
# 解决场景：用户清掉 DB 重跑 mac-up.sh，不用再手动想起 chuanyi bootstrap
echo -e "${BLUE}▸${NC} 检查 bootstrap seed ..."
if chuanyi bootstrap >/dev/null 2>&1 \
   || python -m cli.main bootstrap >/dev/null 2>&1; then
  echo -e "${GREEN}✓${NC} bootstrap 完成（DB 已有数据则自动跳过）"
else
  echo -e "${YELLOW}⚠${NC} bootstrap 失败（不阻塞后端启动）—— 详细排查："
  echo -e "    ${YELLOW}chuanyi bootstrap${NC}  # 或  python -m cli.main bootstrap"
fi

echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo -e "${GREEN}ChuanYi 后端启动${NC}"
echo -e "  • Chat / Admin API：${BLUE}http://localhost:8000${NC}"
echo -e "  • Health           ：${BLUE}http://localhost:8000/healthz${NC}"
echo -e "  • Metrics          ：${BLUE}http://localhost:8000/metrics${NC}"
echo -e "  • 控制台需另开终端：${YELLOW}bash scripts/mac-console.sh${NC}"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}\n"

# 前台跑后端（Ctrl+C 退出）
exec uvicorn chuanyi.main:app --reload --host 0.0.0.0 --port 8000
