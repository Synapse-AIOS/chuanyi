#!/usr/bin/env bash
# 启动后探测：当前 demo-app 用的模型能不能调通？
# 不能调通 → 浏览器跳到 /setup 引导用户配置
#
# 用法：bash scripts/_check-setup-needed.sh [console_url]
# 默认 console_url = http://localhost:5173

set -euo pipefail

CONSOLE_URL="${1:-http://localhost:5173}"
SETUP_URL="$CONSOLE_URL/setup"
BACKEND="http://localhost:8000"

# 等后端起来（最多 30s）
for i in {1..30}; do
  if curl -s -o /dev/null -w '%{http_code}' "$BACKEND/healthz" 2>/dev/null | grep -q '^2'; then
    break
  fi
  sleep 1
done

# 探测当前模型可用性 —— 通过 /admin/setup/probe（无需 API Key）
probe_json=$(curl -s "$BACKEND/admin/setup/probe" 2>/dev/null || echo "")

if [ -z "$probe_json" ]; then
  # 后端没起来 / probe 端点不可达 → 也跳转
  needs_setup=1
elif echo "$probe_json" | grep -q '"current_app_model": *null'; then
  # demo-app 没配模型
  needs_setup=1
else
  # 当前有模型，但是不是真能用还要看 LLM call。这里简化：
  # 检查模型如果是 *-local-* 但 has_ollama=false → 需要配置
  if echo "$probe_json" | grep -q '"current_app_model": *"local-' && \
     echo "$probe_json" | grep -q '"has_ollama": *false'; then
    needs_setup=1
  else
    needs_setup=0
  fi
fi

if [ "$needs_setup" = "1" ]; then
  echo ""
  echo "  ──────────────────────────────────────────────────────"
  echo "  🧙 看起来还没配模型（或当前模型连不上）"
  echo "     正在打开浏览器到配置向导：$SETUP_URL"
  echo "     如果浏览器没自动开，复制这个地址到浏览器即可。"
  echo "  ──────────────────────────────────────────────────────"
  echo ""
  # macOS / Linux 通用打开浏览器
  if command -v open &>/dev/null; then
    open "$SETUP_URL" 2>/dev/null || true
  elif command -v xdg-open &>/dev/null; then
    xdg-open "$SETUP_URL" 2>/dev/null || true
  fi
fi
