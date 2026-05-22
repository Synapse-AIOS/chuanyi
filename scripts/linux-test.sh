#!/usr/bin/env bash
# ============================================================================
# scripts/linux-test.sh —— ChuanYi Linux 测试入口
#
# 跑后端单元测试 + 前端类型检查
#
# 用法：
#   bash scripts/linux-test.sh             # 默认：后端 pytest
#   bash scripts/linux-test.sh all          # 后端单测 + 前端 type-check
#   bash scripts/linux-test.sh fe           # 仅前端类型检查
#   bash scripts/linux-test.sh be           # 仅后端单测（等同默认）
# ============================================================================
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$PROJECT_ROOT/scripts/_common.sh"

if [ "$(uname -s)" != "Linux" ]; then
  err "本脚本只能在 Linux 上运行；macOS 请用 scripts/mac-test.sh"
  exit 1
fi
CY_OS="linux"
export CY_OS
detect_paths

MODE="${1:-be}"

run_be() {
  if [ ! -d "$VENV_PY" ]; then
    err "Python venv 不存在：$VENV_PY"
    err "请先：bash scripts/linux-install.sh"
    return 1
  fi
  activate_py_venv
  cd "$PROJECT_ROOT"
  step "后端单元测试（pytest）"
  pytest tests/unit/ -v
}

run_fe() {
  cd "$PROJECT_ROOT/chuanyi-console"
  if [ ! -d "node_modules" ]; then
    warn "前端 node_modules 不存在，pnpm install"
    pnpm install
  fi
  step "前端类型检查 + lint"
  pnpm type-check
  pnpm lint
}

case "$MODE" in
  be|"")  run_be ;;
  fe)     run_fe ;;
  all)    run_be && run_fe ;;
  *)
    err "未知参数：$MODE （支持 be / fe / all）"
    exit 1
    ;;
esac

ok "测试完成"
