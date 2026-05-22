#!/usr/bin/env bash
# 重置数据库（不删 .venv / node_modules，只清表）
#
# 用法：bash scripts/mac-reset.sh

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

YELLOW='\033[1;33m'
RED='\033[0;31m'
GREEN='\033[0;32m'
NC='\033[0m'

echo -e "${YELLOW}⚠ 警告：将清空 chuanyi 数据库的所有表${NC}"
read -p "确认继续？(y/N): " confirm
if [ "$confirm" != "y" ] && [ "$confirm" != "Y" ]; then
  echo "已取消。"
  exit 0
fi

# 激活 venv + 加载 .env
# shellcheck disable=SC1091
source .venv/bin/activate
set -a
# shellcheck disable=SC1091
source .env
set +a

# 确认 postgres 在跑
if ! docker ps --format '{{.Names}}' | grep -q '^chuanyi-postgres$'; then
  echo "Postgres 没在跑，先启动…"
  docker compose up -d postgres redis
  sleep 3
fi

echo -e "${YELLOW}清空 public schema ...${NC}"
docker exec chuanyi-postgres psql -U chuanyi -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
docker exec chuanyi-postgres psql -U chuanyi -c "GRANT ALL ON SCHEMA public TO chuanyi;"

echo -e "${YELLOW}重新跑 alembic 迁移 ...${NC}"
python -m alembic upgrade head

echo -e "${YELLOW}重新 bootstrap 种子 ...${NC}"
chuanyi bootstrap || python -m cli.main bootstrap

echo -e "\n${GREEN}✓ 重置完成${NC}"
