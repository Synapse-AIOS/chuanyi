#!/usr/bin/env bash
# ============================================================================
# scripts/linux-down.sh —— 停止 ChuanYi Linux 后端 + 前端
#
# 用法：
#   bash scripts/linux-down.sh           # 停后端 + 前端（不停 docker）
#   bash scripts/linux-down.sh --docker  # 同时停 Docker 依赖（postgres / redis）
#   bash scripts/linux-down.sh --all     # 停所有：后端 + 前端 + docker
#
# 注：本脚本只 kill 自己启动的进程；如果是用 systemd 管理，请用：
#   sudo systemctl stop chuanyi-backend chuanyi-frontend
# ============================================================================
set -uo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/.."
PROJECT_ROOT="$(cd "$PROJECT_ROOT" && pwd)"
# shellcheck disable=SC1091
source "$PROJECT_ROOT/scripts/_common.sh"

if [ "$(uname -s)" != "Linux" ]; then
  err "本脚本只能在 Linux 上运行；macOS 请用 scripts/mac-down.sh"
  exit 1
fi

STOP_DOCKER=0
for arg in "$@"; do
  case "$arg" in
    --docker|--all) STOP_DOCKER=1 ;;
    -h|--help)
      sed -n '2,12p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
  esac
done

step "停 ChuanYi"

# ── 前端 ──
if [ -f /tmp/chuanyi-fe.pid ]; then
  FE_PID=$(cat /tmp/chuanyi-fe.pid)
  if kill -0 "$FE_PID" 2>/dev/null; then
    info "停前端 PID=$FE_PID"
    kill "$FE_PID" 2>/dev/null || true
    sleep 1
    kill -9 "$FE_PID" 2>/dev/null || true
    ok "前端已停"
  fi
  rm -f /tmp/chuanyi-fe.pid
fi

# 兜底：扫所有 vite / pnpm dev / pnpm preview 进程
pkill -f "vite.*chuanyi-console" 2>/dev/null || true
pkill -f "pnpm.*dev" 2>/dev/null || true
pkill -f "pnpm.*preview" 2>/dev/null || true

# ── 后端 ──
UV_PIDS=$(pgrep -f "uvicorn.*chuanyi.main:app" 2>/dev/null || true)
if [ -n "$UV_PIDS" ]; then
  info "停后端 PIDs：$UV_PIDS"
  echo "$UV_PIDS" | xargs kill 2>/dev/null || true
  sleep 1
  echo "$UV_PIDS" | xargs kill -9 2>/dev/null || true
  ok "后端已停"
else
  info "没有运行中的后端进程"
fi

# ── Docker（可选）──
if [ "$STOP_DOCKER" = "1" ]; then
  step "停 Docker 依赖"
  cd "$PROJECT_ROOT"
  docker compose down 2>/dev/null || true
  ok "Docker 已停"
fi

ok "全部停完"
