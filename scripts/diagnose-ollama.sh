#!/usr/bin/env bash
# 诊断本地 Ollama 8B 模型测试不通的常见原因。
#
# 用法：bash scripts/diagnose-ollama.sh

set -u

GREEN='\033[0;32m'; RED='\033[0;31m'; YELLOW='\033[1;33m'; BLUE='\033[0;34m'; NC='\033[0m'
ok()   { echo -e "${GREEN}✓${NC} $*"; }
fail() { echo -e "${RED}✗${NC} $*"; }
warn() { echo -e "${YELLOW}⚠${NC} $*"; }
info() { echo -e "${BLUE}▸${NC} $*"; }

echo "=========================================="
echo "  Ollama 8B 模型诊断"
echo "=========================================="
echo ""

# 1. ollama 命令是否存在
if ! command -v ollama >/dev/null 2>&1; then
  fail "ollama 命令找不到 — 没装 Ollama"
  echo "  安装：brew install ollama  (Mac)"
  echo "  或下载：https://ollama.com"
  exit 1
fi
ok "ollama 已装：$(ollama --version 2>&1 | head -1)"

# 2. ollama 服务在跑吗
if ! curl -s --max-time 2 http://localhost:11434/api/tags >/dev/null 2>&1; then
  fail "Ollama 服务没在跑（localhost:11434 连不上）"
  echo ""
  echo "  Mac 启动："
  echo "    brew services start ollama"
  echo "  或手动："
  echo "    ollama serve  &"
  exit 1
fi
ok "Ollama 服务在跑（localhost:11434）"

# 3. qwen3:8b 模型是否拉了
echo ""
info "已下载的模型："
ollama list 2>&1 | sed 's/^/    /'
echo ""

if ! ollama list 2>&1 | grep -qE "^qwen3:8b\s|^qwen3:8b$"; then
  fail "qwen3:8b 没下载"
  echo "  拉模型（5GB，等几分钟）："
  echo "    ollama pull qwen3:8b"
  echo ""
  echo "  或换更小的（1GB 左右）："
  echo "    ollama pull qwen2.5:3b"
  echo "    然后到 ChuanYi 模型配置改 model_id=qwen2.5:3b"
  exit 1
fi
ok "qwen3:8b 已下载"

# 4. OpenAI 兼容端点能调吗（关键）
echo ""
info "测试 OpenAI 兼容端点 /v1/chat/completions ..."
RESP=$(curl -s --max-time 60 \
  -H "Content-Type: application/json" \
  -d '{"model":"qwen3:8b","messages":[{"role":"user","content":"回复一个字：好"}],"max_tokens":8,"stream":false}' \
  http://localhost:11434/v1/chat/completions 2>&1)

if echo "$RESP" | grep -q '"content"'; then
  REPLY=$(echo "$RESP" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['choices'][0]['message']['content'])" 2>/dev/null)
  ok "OpenAI 兼容端点跑通"
  echo "    模型回复：$REPLY"
else
  fail "OpenAI 兼容端点失败"
  echo "$RESP" | head -10 | sed 's/^/    /'
  exit 1
fi

# 5. 看 ChuanYi DB 里 qwen3-8b-local 的 base_url 是不是对
echo ""
if [ -f ".env" ]; then
  set -a; source .env; set +a 2>/dev/null
fi

PSQL_URL="${DATABASE_URL:-}"
if [ -z "$PSQL_URL" ] && command -v psql >/dev/null 2>&1; then
  info "查 ChuanYi DB 里 qwen3-8b-local 的 base_url ..."
  BASE_URL=$(docker exec chuanyi-postgres psql -U chuanyi -d chuanyi -tAc \
    "SELECT base_url FROM models WHERE name='qwen3-8b-local'" 2>/dev/null)

  if [ -n "$BASE_URL" ]; then
    if [[ "$BASE_URL" == *"ollama:11434"* ]]; then
      fail "base_url='$BASE_URL' 是容器名！"
      echo "    后端在 host 上跑时 ollama 这个 hostname 解析不了。"
      echo "    修复："
      echo "      docker exec chuanyi-postgres psql -U chuanyi -d chuanyi -c \\"
      echo "        \"UPDATE models SET base_url='http://localhost:11434/v1' WHERE name='qwen3-8b-local'\""
    else
      ok "base_url='$BASE_URL' 看起来正确"
    fi
  else
    warn "DB 里没找到 qwen3-8b-local 模型"
  fi
fi

echo ""
echo "=========================================="
ok "Ollama 本地诊断完成"
echo "=========================================="
echo ""
echo "去 Console: http://localhost:5173/setup"
echo "在已配置的模型表里点 qwen3-8b-local 一行的【测试】按钮"
