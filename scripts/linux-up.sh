#!/usr/bin/env bash
# ============================================================================
# scripts/linux-up.sh —— ChuanYi Linux 启动入口
#
# 同时启后端 + 前端（前端跑后台，后端跑前台便于 Ctrl+C 退出）。
#
# 用法：
#   bash scripts/linux-up.sh                  # dev 模式：uvicorn --reload + vite dev
#   bash scripts/linux-up.sh --prod           # prod 模式：uvicorn workers=4 + vite preview(dist)
#   bash scripts/linux-up.sh --be-only        # 只起后端
#   bash scripts/linux-up.sh --fe-only        # 只起前端
#   bash scripts/linux-up.sh --prod --be-only # 生产模式只起后端
#
# 端口：
#   后端：从 chuanyi.yaml 的 server.port 读（默认 8000）
#   前端：从 vite.config.ts 读（默认 dev 5173 / prod 5174）
#
# 日志：
#   后端：前台输出
#   前端（后台模式）：tail -f /tmp/chuanyi-fe.log
#
# 注：如果你已经把 ChuanYi 装成 systemd 服务（linux-install.sh --systemd），
# 推荐用 systemctl 管理，不要再用本脚本：
#   sudo systemctl start chuanyi-backend chuanyi-frontend
# ============================================================================
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$PROJECT_ROOT/scripts/_common.sh"

if [ "$(uname -s)" != "Linux" ]; then
  err "本脚本只能在 Linux 上运行；macOS 请用 scripts/mac-up.sh"
  exit 1
fi
CY_OS="linux"
CY_ARCH="$(uname -m)"
export CY_OS CY_ARCH
detect_paths

MODE="dev"
BE_ONLY=0
FE_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --prod|prod) MODE="prod" ;;
    --dev|dev)   MODE="dev" ;;
    --be-only)   BE_ONLY=1 ;;
    --fe-only)   FE_ONLY=1 ;;
    -h|--help)
      sed -n '2,25p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      err "未知参数：$arg"
      exit 1
      ;;
  esac
done

if [ ! -d "$VENV_PY" ]; then
  err "Python venv 不存在：$VENV_PY"
  err "请先：bash scripts/linux-install.sh"
  exit 1
fi

# 起 docker 依赖（已在 install 起过，这里检查 + 补起）
if command -v docker &>/dev/null && [ -f "$PROJECT_ROOT/docker-compose.yaml" ]; then
  if ! docker compose ps postgres 2>/dev/null | grep -q "Up"; then
    info "postgres 没在跑，启 Docker 依赖"
    bash "$PROJECT_ROOT/scripts/_docker-up.sh" 2>/dev/null || docker compose up -d postgres redis
  fi
fi

FE_PID=""
cleanup() {
  if [ -n "$FE_PID" ] && kill -0 "$FE_PID" 2>/dev/null; then
    info "停前端 (PID=$FE_PID)"
    kill "$FE_PID" 2>/dev/null || true
    sleep 1
    kill -9 "$FE_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

# ── 起前端（后台） ──
start_fe_bg() {
  cd "$PROJECT_ROOT/chuanyi-console"
  if [ ! -d "node_modules" ]; then
    warn "前端 node_modules 不存在，pnpm install"
    pnpm install
  fi

  local port log_file
  log_file="/tmp/chuanyi-fe.log"

  if [ "$MODE" = "prod" ]; then
    if [ ! -d "dist" ]; then
      warn "dist/ 不存在，先 pnpm build"
      pnpm build
    fi
    port="${CHUANYI_FE_PORT:-5174}"
    nohup pnpm preview --port "$port" --host 0.0.0.0 > "$log_file" 2>&1 &
  else
    port="$(read_frontend_port 5173)"
    nohup pnpm dev --port "$port" > "$log_file" 2>&1 &
  fi
  FE_PID=$!
  echo "$FE_PID" > /tmp/chuanyi-fe.pid
  info "前端 PID=$FE_PID  端口=$port  (查日志：tail -f $log_file)"
}

# ── 起后端（前台） ──
start_be_fg() {
  cd "$PROJECT_ROOT"
  activate_py_venv

  if [ -f ".env" ]; then
    set -a
    # shellcheck disable=SC1091
    source .env
    set +a
  fi

  local port host
  port="$(read_backend_port 8000)"
  host="${CHUANYI_HOST:-0.0.0.0}"

  # Bootstrap seed —— 幂等，DB 已有数据时跳过
  # 解决场景：清掉 DB 重跑，不用再手动想起 chuanyi bootstrap
  info "检查 bootstrap seed ..."
  if chuanyi bootstrap >/dev/null 2>&1 \
     || python -m cli.main bootstrap >/dev/null 2>&1; then
    ok "bootstrap 完成（DB 已有数据则自动跳过）"
  else
    warn "bootstrap 失败（不阻塞后端启动）——手动排查：chuanyi bootstrap"
  fi

  step "ChuanYi 后端启动（$MODE 模式）"
  info "venv: $VENV_PY"
  info "host: $host"
  info "port: $port"

  case "$MODE" in
    dev)
      info "uvicorn --reload  （改 .py 自动热加载）"
      exec uvicorn chuanyi.main:app --reload --host "$host" --port "$port"
      ;;
    prod)
      local workers="${CHUANYI_WORKERS:-4}"
      info "uvicorn --workers $workers  （生产模式）"
      exec uvicorn chuanyi.main:app --host "$host" --port "$port" --workers "$workers"
      ;;
  esac
}

start_fe_fg() {
  cd "$PROJECT_ROOT/chuanyi-console"
  if [ ! -d "node_modules" ]; then
    warn "前端 node_modules 不存在，pnpm install"
    pnpm install
  fi
  if [ "$MODE" = "prod" ]; then
    if [ ! -d "dist" ]; then
      warn "dist/ 不存在，先 pnpm build"
      pnpm build
    fi
    exec pnpm preview --port "${CHUANYI_FE_PORT:-5174}" --host 0.0.0.0
  else
    exec pnpm dev --port "$(read_frontend_port 5173)"
  fi
}

if [ "$BE_ONLY" = "1" ]; then
  start_be_fg
elif [ "$FE_ONLY" = "1" ]; then
  start_fe_fg
else
  step "前端：后台启动（日志 → /tmp/chuanyi-fe.log）"
  start_fe_bg
  start_be_fg
fi
