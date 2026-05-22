#!/usr/bin/env bash
# ============================================================================
# Ollama 优化启动脚本（Intel Mac / Apple Silicon 通用）
#
# 用法：
#   bash scripts/ollama-optimized.sh
#
# 做的事：
#   1. 杀掉所有现有 ollama 进程（包括 Desktop app）
#   2. 用 CLI ollama serve 启 server，带 ChuanYi 推荐的优化参数
#   3. 后台跑（nohup），日志写 /tmp/ollama.log
#   4. 验证起来 + 输出配置
# ============================================================================

set -uo pipefail

GREEN='\033[0;32m'
YELLOW='\033[1;33m'
RED='\033[0;31m'
NC='\033[0m'

# ---------- 1. 找 ollama 可执行文件 ----------
OLLAMA_BIN="$(which ollama 2>/dev/null || true)"
if [ -z "$OLLAMA_BIN" ]; then
  echo -e "${RED}✗ 找不到 ollama 命令${NC}"
  echo "  请先装 Ollama: https://ollama.com/download"
  exit 1
fi

# 解析符号链接拿真实路径（如果是 Desktop app 的链接，警告但继续）
REAL_BIN="$(readlink -f "$OLLAMA_BIN" 2>/dev/null || echo "$OLLAMA_BIN")"
if [[ "$REAL_BIN" == *Applications/Ollama.app* ]]; then
  echo -e "${YELLOW}⚠ 检测到 Ollama Desktop app 安装；本脚本会用它的 CLI 二进制${NC}"
fi
echo "  Ollama: $REAL_BIN"

# ---------- 2. 杀干净 ----------
echo -e "${YELLOW}▸ 杀掉所有 ollama 进程...${NC}"
osascript -e 'quit app "Ollama"' 2>/dev/null || true
killall Ollama 2>/dev/null || true
killall ollama 2>/dev/null || true
sleep 3

if pgrep -fa ollama > /dev/null; then
  echo -e "${RED}✗ 还有 ollama 进程在跑，强杀:${NC}"
  pgrep -fa ollama
  pgrep -f ollama | xargs kill -9 2>/dev/null || true
  sleep 2
fi

# ---------- 3. 推荐配置（Intel / Apple Silicon 通用）----------
PHYS_CORES="$(sysctl -n hw.physicalcpu 2>/dev/null || echo 8)"
ARCH="$(uname -m)"

echo -e "${YELLOW}▸ 配置：${NC}"
echo "  CPU 物理核数 : $PHYS_CORES"
echo "  架构         : $ARCH"
echo "  FLASH_ATTN   : on"
echo "  KV cache type: q8_0  (节省 50% 内存)"
echo "  context len  : 8192   (带 20 工具 schema 至少 6000 token，太小会截断)"
echo "  num parallel : 1      (不抢 CPU)"
echo "  max loaded   : 1      (只保留 1 个模型在内存)"
echo "  keep alive   : 24h    (避免 cold start)"
echo "  num thread   : $PHYS_CORES (= 物理核数)"

# ---------- 4. 启 ----------
echo -e "${YELLOW}▸ 启动 ollama serve（后台 + 日志到 /tmp/ollama.log）...${NC}"

nohup env \
  OLLAMA_FLASH_ATTENTION=1 \
  OLLAMA_KV_CACHE_TYPE=q8_0 \
  OLLAMA_NUM_PARALLEL=1 \
  OLLAMA_MAX_LOADED_MODELS=1 \
  OLLAMA_KEEP_ALIVE=24h \
  OLLAMA_NUM_THREAD="$PHYS_CORES" \
  OLLAMA_CONTEXT_LENGTH=8192 \
  "$REAL_BIN" serve > /tmp/ollama.log 2>&1 &

OLLAMA_PID=$!
echo "  PID: $OLLAMA_PID"

# ---------- 5. 等就绪 ----------
echo -e "${YELLOW}▸ 等 Ollama 起来...${NC}"
for i in 1 2 3 4 5 6 7 8 9 10; do
  if curl -s -o /dev/null -w "%{http_code}" http://localhost:11434/api/tags 2>/dev/null | grep -q 200; then
    echo -e "${GREEN}✓ Ollama 起来了${NC}"
    break
  fi
  sleep 1
done

# ---------- 6. 输出状态 ----------
echo ""
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
echo "Ollama 启动完成"
echo "  API     : http://localhost:11434"
echo "  日志    : tail -f /tmp/ollama.log"
echo "  PID     : $OLLAMA_PID"
echo ""
echo "下一步建议："
echo "  ollama ps                     # 看已加载模型"
echo "  ollama list                   # 看本地有哪些模型"
echo "  curl -s http://localhost:11434/api/tags | python3 -m json.tool | head"
echo -e "${GREEN}━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━${NC}"
