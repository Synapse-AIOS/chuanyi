#!/usr/bin/env bash
# 进入一个已经激活 venv + 加载 .env 的交互 shell
#
# 用法：bash scripts/mac-shell.sh
#
# 之后可以直接：
#   chuanyi bootstrap
#   chuanyi tool test ...
#   pytest -m unit -v
#   alembic upgrade head
# 不用每次手敲 source .venv/bin/activate

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

if [ ! -d ".venv" ]; then
  echo "未找到 .venv，先跑：bash scripts/mac-install.sh"
  exit 1
fi

# 用一个 zshrc 启动子 shell，这样 venv + .env 都在
TMP_RC=$(mktemp)
cat > "$TMP_RC" <<EOF
[ -f ~/.zshrc ] && source ~/.zshrc
cd "$PROJECT_ROOT"
source "$PROJECT_ROOT/.venv/bin/activate"
if [ -f "$PROJECT_ROOT/.env" ]; then
  set -a
  source "$PROJECT_ROOT/.env"
  set +a
fi
echo ""
echo "[chuanyi] venv + .env 已加载（在子 shell 中）"
echo "[chuanyi] which chuanyi: \$(which chuanyi)"
echo "[chuanyi] 退出回主 shell：exit"
echo ""
EOF

ZDOTDIR_BACKUP="${ZDOTDIR:-}"
export ZDOTDIR=$(mktemp -d)
mv "$TMP_RC" "$ZDOTDIR/.zshrc"

zsh -i

# 清理
rm -rf "$ZDOTDIR"
if [ -n "$ZDOTDIR_BACKUP" ]; then
  export ZDOTDIR="$ZDOTDIR_BACKUP"
else
  unset ZDOTDIR
fi
