#!/usr/bin/env bash
# 停掉 Docker 容器（保留数据卷）
#
# 用法：bash scripts/mac-down.sh

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

echo "▶ 停止 chuanyi-postgres / chuanyi-redis ..."
docker compose down
echo "✓ 已停止（数据卷保留，下次 mac-up.sh 可继续用）"
echo ""
echo "如需彻底清理（含数据）："
echo "  docker compose down -v"
