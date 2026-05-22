#!/usr/bin/env bash
# ============================================================================
# scripts/linux-install.sh —— ChuanYi Linux 一键安装
#
# 把首次环境搭建中所有要做的事封装进来：
#   1. 检查 Docker
#   2. 装 uv（如果没装）
#   3. 用 uv 装 Python 3.12 + 后端依赖 → venv/py_venv_linux/
#   4. 装前端依赖（pnpm install on chuanyi-console + chuanyi-chat-ui）
#   5. 创建 .env（如果不存在）
#   6. 起 Docker postgres + redis
#   7. 跑 alembic 迁移
#   8. 询问：是否把 ChuanYi 注册为 systemd 自启动服务？
#
# 用法：
#   bash scripts/linux-install.sh                # 完整安装（交互）
#   bash scripts/linux-install.sh --no-docker    # 跳过 Docker（自备 PG/Redis）
#   bash scripts/linux-install.sh --no-fe        # 跳过前端
#   bash scripts/linux-install.sh --build        # 装完顺手 build 前端（生产用）
#   bash scripts/linux-install.sh --no-systemd   # 安装末尾不问 systemd
#   bash scripts/linux-install.sh --systemd      # 安装末尾自动装 systemd（不问）
# ============================================================================
set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
# shellcheck disable=SC1091
source "$PROJECT_ROOT/scripts/_common.sh"

# 锁定 Linux
if [ "$(uname -s)" != "Linux" ]; then
  err "本脚本只能在 Linux 上运行；macOS 请用 scripts/mac-install.sh"
  exit 1
fi
CY_OS="linux"
CY_ARCH="$(uname -m)"
export CY_OS CY_ARCH
detect_paths

# 解析 flags
SKIP_DOCKER=0
SKIP_FE=0
DO_BUILD=0
SYSTEMD_MODE="ask"   # ask | yes | no
for arg in "$@"; do
  case "$arg" in
    --no-docker)  SKIP_DOCKER=1 ;;
    --no-fe)      SKIP_FE=1 ;;
    --build)      DO_BUILD=1 ;;
    --no-systemd) SYSTEMD_MODE="no" ;;
    --systemd)    SYSTEMD_MODE="yes" ;;
    -h|--help)
      sed -n '2,21p' "$0" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      err "未知参数：$arg"
      err "用法：bash scripts/linux-install.sh [--no-docker] [--no-fe] [--build] [--systemd|--no-systemd]"
      exit 1
      ;;
  esac
done

step "ChuanYi Linux 安装  ($CY_ARCH)"
info "项目根：$PROJECT_ROOT"
info "Python venv 将装到：$VENV_PY"

# ─── 1. Python 后端 ───
step "Python 后端：装 venv 到 $VENV_PY"
ensure_uv || exit 1

if [ -d "$VENV_PY" ] && [ -x "$VENV_PY/bin/python" ]; then
  info "venv 已存在，跳过创建（删 $VENV_PY 后重跑可重建）"
else
  mkdir -p "$VENV_DIR"
  info "uv venv --python $CY_PY_VERSION $VENV_PY"
  uv venv --python "$CY_PY_VERSION" "$VENV_PY"
  ok "venv 创建完成"
fi

cd "$PROJECT_ROOT"
if [ -f "pyproject.toml" ]; then
  info "uv pip install -e .  （editable，pyproject.toml 为 source of truth）"
  VIRTUAL_ENV="$VENV_PY" uv pip install --python "$VENV_PY/bin/python" -e .
elif [ -f "requirements.txt" ]; then
  info "uv pip install -r requirements.txt"
  VIRTUAL_ENV="$VENV_PY" uv pip install --python "$VENV_PY/bin/python" -r requirements.txt
else
  err "找不到 pyproject.toml 或 requirements.txt"
  exit 1
fi
ok "Python 依赖装完"
info "Python: $($VENV_PY/bin/python --version)"

# ─── 2. .env ───
step "准备 .env"
if [ ! -f "$PROJECT_ROOT/.env" ]; then
  if [ -f "$PROJECT_ROOT/.env.example" ]; then
    cp "$PROJECT_ROOT/.env.example" "$PROJECT_ROOT/.env"
    ok "已从 .env.example 创建 .env  → 按需改密码"
  else
    warn "没有 .env.example，跳过；如运行报缺密码请手动建 .env"
  fi
else
  info ".env 已存在，跳过"
fi

# ─── 3. 前端 ───
if [ "$SKIP_FE" = "0" ]; then
  step "前端：装 chuanyi-console 依赖"
  ensure_node_pnpm || exit 1
  cd "$PROJECT_ROOT/chuanyi-console"
  pnpm install --reporter=default
  ok "chuanyi-console 依赖装完"

  if [ -d "$PROJECT_ROOT/chuanyi-chat-ui" ] && [ -f "$PROJECT_ROOT/chuanyi-chat-ui/package.json" ]; then
    step "前端：装 chuanyi-chat-ui 依赖"
    cd "$PROJECT_ROOT/chuanyi-chat-ui"
    pnpm install --reporter=default
    ok "chuanyi-chat-ui 依赖装完"
  fi

  if [ "$DO_BUILD" = "1" ]; then
    step "前端构建：chuanyi-console"
    cd "$PROJECT_ROOT/chuanyi-console"
    pnpm build
    ok "构建完成：chuanyi-console/dist/"
  fi
else
  info "跳过前端（--no-fe）"
fi

# ─── 4. Docker 依赖 ───
if [ "$SKIP_DOCKER" = "0" ]; then
  step "起 Docker 依赖（postgres + redis）"
  if ! command -v docker &>/dev/null; then
    warn "未找到 docker，跳过 PG/Redis 自动启动"
    warn "  装 Docker：curl -fsSL https://get.docker.com | sudo sh"
    warn "  或自备 PG/Redis 并在 .env 改 DATABASE_URL"
  else
    cd "$PROJECT_ROOT"
    if [ -f "scripts/_docker-up.sh" ]; then
      bash scripts/_docker-up.sh
    else
      docker compose up -d postgres redis
      info "等 postgres healthy..."
      for _ in {1..30}; do
        if docker compose ps postgres 2>/dev/null | grep -q "(healthy)"; then
          ok "postgres ready"
          break
        fi
        sleep 1
      done
    fi

    step "跑 alembic upgrade head"
    activate_py_venv
    alembic upgrade head
    ok "迁移完成"
  fi
else
  info "跳过 Docker（--no-docker）"
fi

# ─── 5. systemd 自启动（可选）───
maybe_install_systemd() {
  local svc_dir="$PROJECT_ROOT/deploy/systemd"
  if [ ! -d "$svc_dir" ]; then
    info "未找到 deploy/systemd/，跳过 systemd 注册"
    return
  fi

  # 决定要不要装
  local do_install
  case "$SYSTEMD_MODE" in
    yes) do_install=1 ;;
    no)  do_install=0 ;;
    ask)
      echo ""
      step "可选：注册为 systemd 自启动服务"
      info "把 ChuanYi 后端 + 前端注册成 systemd 服务，开机自启 + 崩溃自重启。"
      info "需要 sudo 权限；service 文件预期项目装在 /opt/chuanyi/（当前在 $PROJECT_ROOT）。"
      read -r -p "$(printf '%s? %s' "${C_BLUE}是否安装 systemd 自启动" "${C_NC}[y/N]: ")" ans
      case "${ans,,}" in
        y|yes) do_install=1 ;;
        *)     do_install=0 ;;
      esac
      ;;
  esac

  if [ "$do_install" = "0" ]; then
    info "跳过 systemd 注册（可后续运行：sudo bash scripts/linux-install.sh --systemd 再装）"
    return
  fi

  if [ "$EUID" -ne 0 ] && ! sudo -n true 2>/dev/null; then
    warn "需要 sudo 权限，准备提示输入密码..."
  fi

  step "安装 systemd 服务"
  if [ "$PROJECT_ROOT" != "/opt/chuanyi" ]; then
    warn "项目当前路径是 $PROJECT_ROOT，而 service 文件假定 /opt/chuanyi"
    warn "已自动用 sed 替换 service 文件里的路径"
  fi

  local tmpdir
  tmpdir=$(mktemp -d)
  trap "rm -rf '$tmpdir'" RETURN

  for svc in chuanyi-backend.service chuanyi-frontend.service; do
    sed "s|/opt/chuanyi|$PROJECT_ROOT|g" "$svc_dir/$svc" > "$tmpdir/$svc"
    sudo cp "$tmpdir/$svc" /etc/systemd/system/
    ok "/etc/systemd/system/$svc"
  done

  # 确保 chuanyi 用户存在
  if ! id -u chuanyi &>/dev/null; then
    info "创建系统用户 chuanyi"
    sudo useradd -r -s /sbin/nologin chuanyi 2>/dev/null || true
  fi
  sudo chown -R chuanyi:chuanyi "$PROJECT_ROOT" 2>/dev/null || true

  sudo systemctl daemon-reload
  sudo systemctl enable --now chuanyi-backend chuanyi-frontend
  ok "已启用 + 启动 chuanyi-backend / chuanyi-frontend"

  info "状态：sudo systemctl status chuanyi-backend"
  info "日志：sudo journalctl -u chuanyi-backend -f"
}

maybe_install_systemd

# ─── 6. 结果 ───
step "安装完成"
ok "Python 后端：$VENV_PY"
[ "$SKIP_FE" = "0" ] && ok "前端依赖：chuanyi-console/node_modules/"
[ "$DO_BUILD" = "1" ] && ok "前端构建产物：chuanyi-console/dist/"

cat <<EOF

${C_GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${C_NC}
下一步：

  ${C_BLUE}启动${C_NC}（开发模式，前端 + 后端都跑）：
    bash scripts/linux-up.sh

  ${C_BLUE}启动${C_NC}（生产模式）：
    bash scripts/linux-up.sh --prod

  ${C_BLUE}只启动后端${C_NC}：
    bash scripts/linux-up.sh --be-only

  ${C_BLUE}停止${C_NC}：
    bash scripts/linux-down.sh

  ${C_BLUE}跑测试${C_NC}：
    bash scripts/linux-test.sh
${C_GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${C_NC}
EOF
