# shellcheck shell=bash
# ============================================================================
# scripts/_common.sh —— 跨平台部署脚本的公共函数库
#
# 由 install.sh / run.sh / stop.sh 和 scripts/_install_*.sh 等 source。
# 不直接执行（没 shebang，没 exit）。
# ============================================================================

# ───────── 颜色 ─────────
if [ -t 1 ]; then
  C_RED=$'\033[0;31m'
  C_GREEN=$'\033[0;32m'
  C_YELLOW=$'\033[1;33m'
  C_BLUE=$'\033[0;34m'
  C_DIM=$'\033[2m'
  C_NC=$'\033[0m'
else
  C_RED=""
  C_GREEN=""
  C_YELLOW=""
  C_BLUE=""
  C_DIM=""
  C_NC=""
fi

step() { printf "\n%s━━━ %s ━━━%s\n" "$C_BLUE" "$1" "$C_NC"; }
ok()   { printf "%s✓ %s%s\n" "$C_GREEN" "$1" "$C_NC"; }
info() { printf "%s• %s%s\n" "$C_DIM" "$1" "$C_NC"; }
warn() { printf "%s⚠ %s%s\n" "$C_YELLOW" "$1" "$C_NC"; }
err()  { printf "%s✗ %s%s\n" "$C_RED" "$1" "$C_NC" >&2; }

# ───────── OS 检测 ─────────
# 设置全局变量：
#   CY_OS    = mac | linux
#   CY_ARCH  = x86_64 | arm64 (mac) / x86_64 | aarch64 (linux)
detect_os() {
  local uname_s
  uname_s="$(uname -s)"
  case "$uname_s" in
    Darwin)
      CY_OS="mac"
      ;;
    Linux)
      CY_OS="linux"
      ;;
    *)
      err "不支持的操作系统：$uname_s"
      err "ChuanYi 当前支持 macOS / Linux；Windows 请用 WSL2。"
      return 1
      ;;
  esac
  CY_ARCH="$(uname -m)"
  export CY_OS CY_ARCH
}

# ───────── 路径 ─────────
# 必须由调用方先设置 PROJECT_ROOT 再 source 本文件
# 或调用 detect_paths 自动推导
detect_paths() {
  # PROJECT_ROOT：脚本所在目录的上一层
  if [ -z "${PROJECT_ROOT:-}" ]; then
    PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[1]}")/.." && pwd)"
  fi
  export PROJECT_ROOT

  VENV_DIR="$PROJECT_ROOT/venv"
  VENV_PY_MAC="$VENV_DIR/py_venv_mac"
  VENV_PY_LINUX="$VENV_DIR/py_venv_linux"
  case "${CY_OS:-}" in
    mac)   VENV_PY="$VENV_PY_MAC"   ;;
    linux) VENV_PY="$VENV_PY_LINUX" ;;
    *)     VENV_PY=""               ;;
  esac
  export VENV_DIR VENV_PY_MAC VENV_PY_LINUX VENV_PY
}

# ───────── uv 检测 & 安装 ─────────
# 优先用项目目录里的 uv（venv/bin/uv），其次 PATH 里的 uv，否则一行装上。
ensure_uv() {
  if command -v uv &>/dev/null; then
    info "uv 已就绪：$(uv --version 2>/dev/null | head -1)"
    return 0
  fi

  warn "uv 未安装，正在自动安装（Astral 官方 installer，一行命令）..."
  if command -v curl &>/dev/null; then
    curl -LsSf https://astral.sh/uv/install.sh | sh
  elif command -v wget &>/dev/null; then
    wget -qO- https://astral.sh/uv/install.sh | sh
  else
    err "需要 curl 或 wget 才能下载 uv，请先装一个："
    err "  macOS:  brew install curl"
    err "  Ubuntu: sudo apt-get install -y curl"
    return 1
  fi

  # 安装到 ~/.local/bin/uv —— 自动 export PATH
  # shellcheck disable=SC2016
  if ! command -v uv &>/dev/null; then
    export PATH="$HOME/.local/bin:$HOME/.cargo/bin:$PATH"
  fi
  if ! command -v uv &>/dev/null; then
    err "uv 安装后仍找不到，请把 \$HOME/.local/bin 加进 PATH 后重跑"
    return 1
  fi
  ok "uv 安装完成：$(uv --version)"
}

# ───────── Python 版本要求 ─────────
# pyproject.toml 写 >=3.11；我们用 3.12（含 typing 改进 + 性能提升）
CY_PY_VERSION="${CY_PY_VERSION:-3.12}"

# ───────── 命令检测 ─────────
need_cmd() {
  if ! command -v "$1" &>/dev/null; then
    err "缺少命令：$1${2:+（$2）}"
    return 1
  fi
}

# ───────── Node / pnpm 检测 ─────────
ensure_node_pnpm() {
  if ! command -v node &>/dev/null; then
    err "未找到 node。请先装："
    err "  macOS:  brew install node@20"
    err "  Ubuntu: curl -fsSL https://deb.nodesource.com/setup_20.x | sudo bash - && sudo apt-get install -y nodejs"
    return 1
  fi
  local node_major
  node_major=$(node -v | tr -d 'v' | cut -d. -f1)
  if [ "$node_major" -lt 18 ]; then
    err "node 版本太老（v$node_major），需要 >=18"
    return 1
  fi
  info "node $(node -v)"

  if ! command -v pnpm &>/dev/null; then
    warn "未找到 pnpm，自动用 corepack 启用..."
    if command -v corepack &>/dev/null; then
      corepack enable
      corepack prepare pnpm@latest --activate
    else
      npm install -g pnpm
    fi
  fi
  info "pnpm $(pnpm --version)"
}

# ───────── 后端 venv 激活辅助 ─────────
# 把对应平台的 venv 加进 PATH（不用 source activate，避免污染 shell）
activate_py_venv() {
  if [ -z "${VENV_PY:-}" ] || [ ! -d "$VENV_PY" ]; then
    err "Python venv 不存在：$VENV_PY"
    err "请先：bash scripts/linux-install.sh （Linux）或 bash scripts/mac-install.sh （macOS）"
    return 1
  fi
  export VIRTUAL_ENV="$VENV_PY"
  export PATH="$VENV_PY/bin:$PATH"
  unset PYTHONHOME 2>/dev/null || true
}

# ───────── 端口读取（从 chuanyi.yaml） ─────────
# 用 Python 读 yaml，避免依赖外部 yq。
read_backend_port() {
  local default_port="${1:-8000}"
  local yaml="$PROJECT_ROOT/chuanyi.yaml"
  [ -f "$yaml" ] || { echo "$default_port"; return; }
  # 用 venv 里的 python 读，避免系统 python 没装 pyyaml
  local py="${VENV_PY:-}/bin/python"
  [ -x "$py" ] || py="$(command -v python3 || command -v python)"
  "$py" - <<PY 2>/dev/null || echo "$default_port"
import sys
try:
    import yaml
except Exception:
    print("$default_port"); sys.exit(0)
try:
    d = yaml.safe_load(open("$yaml", encoding="utf-8")) or {}
    print(int((d.get("server") or {}).get("port") or $default_port))
except Exception:
    print("$default_port")
PY
}

# ───────── 前端端口（从 vite.config.ts 或默认 5173） ─────────
read_frontend_port() {
  local default_port="${1:-5173}"
  local cfg="$PROJECT_ROOT/chuanyi-console/vite.config.ts"
  if [ -f "$cfg" ]; then
    local found
    found=$(grep -E "port:\s*[0-9]+" "$cfg" | head -1 | grep -oE "[0-9]+" | head -1)
    if [ -n "$found" ]; then
      echo "$found"
      return
    fi
  fi
  echo "$default_port"
}
