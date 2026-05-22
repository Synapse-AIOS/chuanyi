#!/usr/bin/env bash
# 跑后端单元测试 + 前端类型检查
#
# 用法：
#   bash scripts/mac-test.sh             # 默认跑单测
#   bash scripts/mac-test.sh all          # 单测 + 前端 type-check
#   bash scripts/mac-test.sh fe           # 仅前端类型检查

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

MODE="${1:-unit}"

# 激活 venv
if [ -d ".venv" ]; then
  # shellcheck disable=SC1091
  source .venv/bin/activate
fi

case "$MODE" in
  unit|"")
    echo "▶ 单元测试 (pytest -m unit)"
    python -m pytest -m unit -v
    ;;
  all)
    echo "▶ 单元测试"
    python -m pytest -m unit -v
    echo ""
    echo "▶ 控制台 type-check"
    (cd chuanyi-console && pnpm type-check)
    echo ""
    echo "▶ SDK Vue 包 type-check"
    (cd chuanyi-chat-ui/packages/vue && pnpm lint || true)
    ;;
  fe)
    echo "▶ 控制台 type-check"
    (cd chuanyi-console && pnpm type-check)
    ;;
  *)
    echo "未知模式：$MODE"
    echo "可用：unit (默认) / all / fe"
    exit 1
    ;;
esac
