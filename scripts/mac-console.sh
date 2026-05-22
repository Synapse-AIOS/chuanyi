#!/usr/bin/env bash
# 启动控制台前端（Vite dev 服）
#
# 用法：bash scripts/mac-console.sh
# 访问：http://localhost:5173

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 顺手维护 ~/.zshrc（幂等）
# shellcheck disable=SC1091
source "$PROJECT_ROOT/scripts/_zshrc-snippet.sh"
ensure_zshrc_snippet "$PROJECT_ROOT"

cd "$PROJECT_ROOT/chuanyi-console"

if [ ! -d "node_modules" ]; then
  echo "node_modules 不存在，先装依赖…"
  pnpm install
fi

# 后台等 vite 起来后，检测是否需要打开 setup 向导
(
  # 等 5173 端口监听
  for i in {1..30}; do
    if nc -z localhost 5173 2>/dev/null; then
      break
    fi
    sleep 1
  done
  bash "$PROJECT_ROOT/scripts/_check-setup-needed.sh" "http://localhost:5173" || true
) &

echo "▶ 控制台：http://localhost:5173"
exec pnpm dev
