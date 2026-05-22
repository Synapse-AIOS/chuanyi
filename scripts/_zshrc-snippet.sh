#!/usr/bin/env bash
# 共用工具：检测 + 注入 ~/.zshrc 中的 chuanyi_activate 函数
#
# 幂等：用注释标记圈出我们的代码，二次运行只 update 不重复添加
#
# 用法（在其它脚本里 source）：
#   source "$(dirname "$0")/_zshrc-snippet.sh"
#   ensure_zshrc_snippet "$PROJECT_ROOT"

CHUANYI_RC_BEGIN="# >>> chuanyi venv auto-activate >>>"
CHUANYI_RC_END="# <<< chuanyi venv auto-activate <<<"

# 用临时文件构造 snippet，避开 macOS bash 3.2 的嵌套 heredoc 解析 bug
_chuanyi_build_snippet() {
  local project_root="$1"
  local out_file="$2"

  # 注意：这里 <<'CY_EOF' 用引号 → 完全 raw，没有 $ 替换
  cat > "$out_file" <<'CY_EOF'
# >>> chuanyi venv auto-activate >>>
# 由 chuanyi/scripts 自动维护。手动改的部分会在下次脚本运行时被重写。
# 用法：在终端敲 `chuanyi_activate` 进入已激活环境，或 cd 进项目自动激活。
chuanyi_activate() {
  local root="__CHUANYI_PROJECT_ROOT__"
  if [ -d "$root/.venv" ]; then
    source "$root/.venv/bin/activate"
    if [ -f "$root/.env" ]; then
      set -a
      source "$root/.env"
      set +a
    fi
    echo "[chuanyi] venv + .env 已加载（$(which chuanyi 2>/dev/null || echo 'chuanyi 未安装')）"
  else
    echo "[chuanyi] 未找到 .venv，请先跑：bash $root/scripts/mac-install.sh"
    return 1
  fi
}
# cd 进 chuanyi 目录时自动激活
chuanyi_chpwd_hook() {
  case "$PWD" in
    "__CHUANYI_PROJECT_ROOT__"|"__CHUANYI_PROJECT_ROOT__"/*)
      if [ -z "$VIRTUAL_ENV" ] || [ "$VIRTUAL_ENV" != "__CHUANYI_PROJECT_ROOT__/.venv" ]; then
        chuanyi_activate
      fi
      ;;
  esac
}
if [ -n "$ZSH_VERSION" ]; then
  autoload -Uz add-zsh-hook 2>/dev/null
  add-zsh-hook chpwd chuanyi_chpwd_hook 2>/dev/null
  chuanyi_chpwd_hook
fi
# <<< chuanyi venv auto-activate <<<
CY_EOF

  # 替换占位符为真实路径（用 | 作分隔符，避免路径里 / 冲突）
  # macOS sed 需要 -i ''；Linux 是 -i。用 -i.bak 做最大兼容
  sed -i.bak "s|__CHUANYI_PROJECT_ROOT__|$project_root|g" "$out_file"
  rm -f "${out_file}.bak"
}

ensure_zshrc_snippet() {
  local project_root="$1"
  local rc_file="${ZDOTDIR:-$HOME}/.zshrc"

  # 不存在 .zshrc：跳过（用户可能用 bash 等）
  if [ ! -f "$rc_file" ]; then
    return 0
  fi

  # 构造期望的 snippet 到临时文件
  local new_snippet_file
  new_snippet_file=$(mktemp)
  _chuanyi_build_snippet "$project_root" "$new_snippet_file"

  # 检查 ~/.zshrc 是否已有标记
  if grep -qF "$CHUANYI_RC_BEGIN" "$rc_file" 2>/dev/null; then
    # 已存在 → 提取现有内容比较
    local existing_file
    existing_file=$(mktemp)
    awk -v b="$CHUANYI_RC_BEGIN" -v e="$CHUANYI_RC_END" \
      'index($0,b){p=1} p{print} index($0,e){p=0}' "$rc_file" > "$existing_file"

    if cmp -s "$existing_file" "$new_snippet_file"; then
      # 完全一致，啥也不做
      rm -f "$existing_file" "$new_snippet_file"
      return 0
    fi

    # 不一致 → 用临时文件替换两标记之间的内容
    local merged_file
    merged_file=$(mktemp)
    awk -v b="$CHUANYI_RC_BEGIN" -v e="$CHUANYI_RC_END" -v new_path="$new_snippet_file" '
      BEGIN { in_block = 0 }
      index($0, b) {
        # 命中起始标记 → 输出新内容（包含两个标记），跳过原来这一段
        while ((getline line < new_path) > 0) print line
        close(new_path)
        in_block = 1
        next
      }
      index($0, e) { in_block = 0; next }
      !in_block { print }
    ' "$rc_file" > "$merged_file"

    mv "$merged_file" "$rc_file"
    rm -f "$existing_file" "$new_snippet_file"
    echo "[chuanyi] 已更新 ~/.zshrc 中的 chuanyi_activate 函数"
    echo "[chuanyi] 让改动生效：source ~/.zshrc"
    return 0
  fi

  # 不存在 → 追加
  printf '\n' >> "$rc_file"
  cat "$new_snippet_file" >> "$rc_file"
  rm -f "$new_snippet_file"
  echo "[chuanyi] 已写入 ~/.zshrc：chuanyi_activate 函数 + cd 自动激活 hook"
  echo "[chuanyi] 让改动生效（任选其一）："
  echo "          • source ~/.zshrc                  在当前终端立刻生效"
  echo "          • 重开一个终端                      新终端自动生效"
}
