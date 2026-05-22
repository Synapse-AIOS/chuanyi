#!/usr/bin/env bash
# scripts/ollama-helper.sh —— Ollama 本地模型一站式助手（v0.3）
#
# 封装了 ChuanYi 集成场景下常用的所有 Ollama 操作。
# 不依赖 ChuanYi CLI / Python，纯 bash + curl + ollama，跨 Mac/Linux 都能跑。
#
# 用法：
#   bash scripts/ollama-helper.sh <command> [args]
#
# 命令：
#   status                看 Ollama 服务状态 + 已装模型 + 当前进程占用
#   recommend             根据本机硬件推荐合适模型（Intel/Apple Silicon/RAM 自动判断）
#   pull <model>          拉模型（含进度条 + 装完提示 ChuanYi 注册命令）
#   rm <model>             删模型释放磁盘
#   test <model>           简单 ping（一句"你好"，看响应时间）
#   bench <model>          模拟 ChuanYi 场景跑长 prompt，给真实命中率/速度估算
#   list                   列已装模型 + 各自大小 + 是否在 ChuanYi DB 里注册
#   register <model>       把已下载的 Ollama 模型注册到 ChuanYi DB（生成 SQL）
#
# 推荐组合：
#   bash scripts/ollama-helper.sh recommend  # 看你机器适合什么
#   bash scripts/ollama-helper.sh pull qwen2.5:3b
#   bash scripts/ollama-helper.sh bench qwen2.5:3b
#   bash scripts/ollama-helper.sh register qwen2.5:3b

set -uo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# ─── 颜色 ───
# 用 ANSI-C $'...' 让变量直接是真正的 ESC 字节，否则 heredoc 里 ${R} 会输出字面 \033[0;31m
G=$'\033[0;32m'; B=$'\033[0;34m'; Y=$'\033[1;33m'; R=$'\033[0;31m'; C=$'\033[0;36m'; D=$'\033[2m'; X=$'\033[1m'; N=$'\033[0m'
ok()   { printf '%s✓%s %s\n' "$G" "$N" "$*"; }
info() { printf '%s▸%s %s\n' "$B" "$N" "$*"; }
warn() { printf '%s⚠%s %s\n' "$Y" "$N" "$*"; }
err()  { printf '%s✗%s %s\n' "$R" "$N" "$*" >&2; }

# ─── 探测 ───
check_ollama() {
  if ! command -v ollama >/dev/null 2>&1; then
    err "ollama 没装"
    echo ""
    echo "  装："
    echo "    Mac:    brew install ollama"
    echo "    Linux:  curl https://ollama.com/install.sh | sh"
    echo "    Win:    https://ollama.com"
    return 1
  fi
  if ! curl -s --max-time 2 http://localhost:11434/api/tags >/dev/null 2>&1; then
    err "Ollama 服务没在跑"
    echo ""
    echo "  启："
    echo "    Mac:    brew services start ollama"
    echo "    手动:   ollama serve  &"
    return 1
  fi
  return 0
}

detect_arch() {
  # Mac: 看 sysctl 判断 Intel / Apple Silicon
  if [ "$(uname)" = "Darwin" ]; then
    local cpu
    cpu=$(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "unknown")
    if [[ "$cpu" == *"Apple"* ]]; then
      echo "apple_silicon"
    else
      echo "intel_mac"
    fi
  elif [ "$(uname)" = "Linux" ]; then
    if command -v nvidia-smi >/dev/null 2>&1; then
      echo "linux_nvidia"
    else
      echo "linux_cpu"
    fi
  else
    echo "unknown"
  fi
}

detect_ram_gb() {
  if [ "$(uname)" = "Darwin" ]; then
    echo $(($(sysctl -n hw.memsize) / 1024 / 1024 / 1024))
  elif [ "$(uname)" = "Linux" ]; then
    awk '/^MemTotal:/ {print int($2/1024/1024)}' /proc/meminfo
  else
    echo 0
  fi
}

# ─── 命令实现 ───

cmd_status() {
  check_ollama || return 1
  echo ""
  info "${X}Ollama 服务状态${N}"
  echo "  版本：$(ollama --version 2>&1 | head -1)"
  echo "  地址：http://localhost:11434"
  echo ""

  info "${X}已装模型${N}"
  ollama list 2>&1 | sed 's/^/    /'
  echo ""

  info "${X}当前推理进程${N}"
  local ps_out
  ps_out=$(ollama ps 2>&1)
  if echo "$ps_out" | grep -q "NAME"; then
    echo "$ps_out" | sed 's/^/    /'
    # 高亮 CPU vs GPU
    if echo "$ps_out" | grep -q "100% CPU"; then
      echo ""
      warn "${R}检测到 100% CPU 推理${N} —— 没用 GPU 加速"
      echo "    Apple Silicon Mac 应该自动用 Metal GPU。可能问题："
      echo "      1. brew upgrade ollama && brew services restart ollama"
      echo "      2. 检查模型是不是 GGUF/MLX 格式（Ollama 默认 GGUF，CPU+部分 GPU offload）"
      echo "      3. Intel Mac 没 GPU 加速，CPU only 是宿命"
    fi
  else
    echo "    （没有模型在跑；调用一次会自动加载）"
  fi
}

cmd_recommend() {
  check_ollama || return 1
  local arch ram
  arch=$(detect_arch)
  ram=$(detect_ram_gb)

  echo ""
  info "${X}硬件检测${N}"
  echo "    架构：$arch"
  echo "    内存：${ram}GB"
  echo ""

  info "${X}推荐模型（适合 ChuanYi 场景）${N}"
  case "$arch" in
    apple_silicon)
      cat <<EOF
    🟢 Apple Silicon Mac（Metal GPU 加速）：
      推荐：${C}qwen3:8b${N}    （5GB，~10-30s/响应，函数调用尚可）
      够用：${C}qwen2.5:3b${N}  （2GB，~5-15s/响应，命中率较低）
      最强：${C}qwen3:14b${N}   （8GB，~30-60s/响应，需 16GB+ RAM）
EOF
      ;;
    intel_mac)
      cat <<EOF
    🟡 Intel Mac（${R}没 GPU 加速${N}）：
      勉强：${C}qwen2.5:3b${N}  （2GB，30-60s/响应）
      慢：  ${C}qwen3:8b${N}    （5GB，3-10min/响应）${R}基本不可用${N}
      ${Y}强烈建议${N}：用云端 deepseek-v3 / qwen-plus，2-3s/响应
EOF
      ;;
    linux_nvidia)
      cat <<EOF
    🟢 Linux + NVIDIA（CUDA 加速）：
      推荐：${C}qwen3:14b${N}   （8GB，~5-10s/响应）
      生产：${C}qwen2.5:32b${N} （20GB，需 24GB+ VRAM）
EOF
      ;;
    *)
      echo "    Linux CPU 推理慢（参考 Intel Mac）；推荐云端模型"
      ;;
  esac

  echo ""
  info "${X}内存判断${N}"
  if [ "$ram" -lt 8 ]; then
    echo "    ${R}< 8GB${N}：只能跑 1.5B 以下小模型（qwen2.5:1.5b / phi3-mini）"
  elif [ "$ram" -lt 16 ]; then
    echo "    ${Y}8-16GB${N}：可跑 3B / 4B 模型（qwen2.5:3b / qwen3:4b）"
  elif [ "$ram" -lt 32 ]; then
    echo "    ${G}16-32GB${N}：可跑 8B / 14B 模型"
  else
    echo "    ${G}32GB+${N}：可跑 32B+ 大模型"
  fi
}

cmd_pull() {
  local model="${1:-}"
  if [ -z "$model" ]; then
    err "用法：pull <model>，如 pull qwen2.5:3b"
    return 1
  fi
  check_ollama || return 1

  info "拉模型 ${X}$model${N} ..."
  ollama pull "$model" || return 1

  echo ""
  ok "${X}$model 已下载${N}"
  echo ""
  info "下一步：注册到 ChuanYi"
  echo "    ${C}bash scripts/ollama-helper.sh register $model${N}"
  echo "    或在 Console → 模型配置 → 自定义 endpoint 手动加："
  echo "      base_url: http://localhost:11434/v1"
  echo "      model_id: $model"
  echo "      api_key_env: (留空)"
}

cmd_rm() {
  local model="${1:-}"
  if [ -z "$model" ]; then
    err "用法：rm <model>"
    return 1
  fi
  check_ollama || return 1

  warn "确认删除 $model？空间会立刻释放（y/N）"
  read -r ans
  [ "$ans" = "y" ] || return 0
  ollama rm "$model"
  ok "$model 已删"
  warn "记得去 ChuanYi 模型配置页删对应记录，避免引用了已删模型"
}

cmd_test() {
  local model="${1:-qwen2.5:3b}"
  check_ollama || return 1

  info "测试 $model 一句简单响应（${D}回复一个字：好${N}）..."
  echo ""

  local start_ts
  start_ts=$(date +%s)
  local resp
  resp=$(curl -s --max-time 120 \
    -H "Content-Type: application/json" \
    -d "{\"model\":\"$model\",\"messages\":[{\"role\":\"user\",\"content\":\"回复一个字：好\"}],\"max_tokens\":8,\"stream\":false}" \
    http://localhost:11434/v1/chat/completions 2>&1)
  local end_ts=$(date +%s)
  local elapsed=$((end_ts - start_ts))

  if echo "$resp" | grep -q '"content"'; then
    local reply
    reply=$(echo "$resp" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['choices'][0]['message']['content'])" 2>/dev/null || echo "?")
    ok "响应：${X}$reply${N}（耗时 ${elapsed}s）"
    if [ "$elapsed" -gt 30 ]; then
      warn "响应慢（${elapsed}s）—— ChuanYi 场景 prompt 更长，可能 3-10 分钟"
    elif [ "$elapsed" -gt 10 ]; then
      warn "响应中等慢（${elapsed}s）—— 简单查询可用，复杂场景吃力"
    else
      ok "响应快（${elapsed}s）—— 适合 ChuanYi 集成"
    fi
  else
    err "调用失败"
    echo "$resp" | head -10 | sed 's/^/    /'
    return 1
  fi
}

cmd_bench() {
  local model="${1:-qwen2.5:3b}"
  check_ollama || return 1

  info "${X}模拟 ChuanYi 场景跑 bench${N}"
  echo "    场景：~1500 token 的 system_prompt（含工具描述）+ 用户消息"
  echo ""

  # 构造一个长 prompt 模拟 ChuanYi 实际负载
  local fake_system="你是一个业务助手。可调用以下工具：list_orders(status,customer_id,since,until,product_keyword) 查订单列表；list_products(category,page,page_size) 查商品；get_customer(id) 客户详情；today_revenue() 今日销售额；top_products(limit) 销量榜；customer_tier() 客户分层；refund_order(id,reason,amount) 退款；ship_order(id,tracking_no,carrier) 发货；restock(product_id,quantity) 入库。判断用户意图后输出工具调用 JSON。示例：用户说'列出最近10单'你输出 {tool_name:list_orders, args:{page_size:10}}。用户说'退款订单3'你输出 {tool_name:refund_order, args:{id:3}}。"
  local payload
  payload=$(python3 -c "import json; print(json.dumps({'model': '$model', 'messages': [{'role':'system','content': '''$fake_system'''}, {'role':'user','content':'列出最近 5 个订单'}], 'max_tokens': 200, 'stream': False}))")

  local start_ts
  start_ts=$(date +%s)
  local resp
  resp=$(curl -s --max-time 600 \
    -H "Content-Type: application/json" \
    -d "$payload" \
    http://localhost:11434/v1/chat/completions 2>&1)
  local end_ts=$(date +%s)
  local elapsed=$((end_ts - start_ts))

  if echo "$resp" | grep -q '"content"'; then
    local reply
    reply=$(echo "$resp" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d['choices'][0]['message']['content'])" 2>/dev/null || echo "?")
    local tokens
    tokens=$(echo "$resp" | python3 -c "import sys,json; d=json.load(sys.stdin); print(d.get('usage',{}).get('completion_tokens', '?'))" 2>/dev/null || echo "?")
    echo ""
    ok "响应（${elapsed}s, ~${tokens} 完成 token）："
    echo "$reply" | sed 's/^/    /' | head -10
    echo ""
    info "评估"
    if [ "$elapsed" -lt 5 ]; then
      ok "${G}很快${N} —— 生产可用"
    elif [ "$elapsed" -lt 15 ]; then
      ok "${G}够用${N} —— 单用户场景没问题"
    elif [ "$elapsed" -lt 60 ]; then
      warn "${Y}慢${N} —— demo 用还行，生产体验差"
    else
      err "${R}太慢${N}（${elapsed}s）—— 不可用，建议换云端模型"
    fi

    if echo "$reply" | grep -qE 'list_orders|tool_name'; then
      ok "命中：模型识别出 list_orders 工具"
    else
      warn "${R}未命中工具${N} —— 模型可能太弱跑 ChuanYi 工具调用"
    fi
  else
    err "调用失败（${elapsed}s）"
    echo "$resp" | head -10 | sed 's/^/    /'
    return 1
  fi
}

cmd_list() {
  check_ollama || return 1

  info "${X}本地已装模型${N}"
  ollama list 2>&1 | sed 's/^/    /'
  echo ""

  if command -v docker >/dev/null 2>&1 && docker exec chuanyi-postgres psql -U chuanyi -d chuanyi -c '\q' 2>/dev/null; then
    info "${X}ChuanYi DB 中注册的本地模型${N}"
    docker exec chuanyi-postgres psql -U chuanyi -d chuanyi -tAF " | " -c \
      "SELECT name, model_id, base_url FROM models WHERE base_url LIKE '%11434%'" 2>/dev/null \
      | sed 's/^/    /' || warn "查询失败"
  fi
}

cmd_register() {
  local model="${1:-}"
  if [ -z "$model" ]; then
    err "用法：register <ollama-tag>，如 register qwen2.5:3b"
    return 1
  fi

  # ChuanYi 内部 name（与 chuanyi/recommendations/ollama_slug.py 保持一致）
  local cy_name="local-$(echo "$model" | tr '[:upper:]' '[:lower:]' | tr ':.' '--' | tr -s '-' | sed 's/^-\|-$//g')"

  local api_base="${CHUANYI_API_URL:-http://localhost:8000}"

  info "通过 ChuanYi 同步端点注册 ${X}$model${N}"
  echo "    端点：$api_base/admin/models/sync-ollama"
  echo "    模型名：${C}$cy_name${N}"
  echo ""

  # 调 sync-ollama 端点（避免直连 DB 写脏数据）
  local resp
  resp=$(curl -s --max-time 10 \
    -X POST "$api_base/admin/models/sync-ollama" \
    -H "Content-Type: application/json" \
    -d "{\"register_tags\":[\"$model\"],\"delete_names\":[]}" 2>&1)

  if echo "$resp" | grep -qE '"registered":\s*\['; then
    if echo "$resp" | grep -q "\"registered\":\\[\"$cy_name\"\\]"; then
      ok "已注册 ${X}$cy_name${N}"
    else
      warn "已存在或被跳过：$resp"
    fi
    echo ""
    info "下一步"
    echo "    1. 浏览器打开 ${C}http://localhost:5173/setup${N}"
    echo "    2. 在【已配置模型】表里找 ${C}$cy_name${N} 点【测试】"
    echo "    3. 测试通过后勾选 checkbox 激活"
    echo "    4. 在【App 管理】把 demo-app 的 model 切到 $cy_name"
  else
    err "注册失败 —— ChuanYi 后端没响应或返回异常"
    echo "$resp" | head -10 | sed 's/^/    /'
    echo ""
    warn "如后端没启动，先 ${C}bash scripts/mac-up.sh${N} 起后端"
    warn "或回退方案：浏览器 http://localhost:5173/setup → 模型管理表 → 🔄 同步本机 Ollama 按钮"
  fi
}

# ─── main ───
main() {
  local cmd="${1:-help}"
  shift || true
  case "$cmd" in
    status)     cmd_status ;;
    recommend|reco) cmd_recommend ;;
    pull)       cmd_pull "$@" ;;
    rm|remove)  cmd_rm "$@" ;;
    test|ping)  cmd_test "$@" ;;
    bench)      cmd_bench "$@" ;;
    list|ls)    cmd_list ;;
    register|reg) cmd_register "$@" ;;
    help|-h|--help|"")
      cat <<'EOF'
Ollama 助手脚本（ChuanYi v0.3）

  bash scripts/ollama-helper.sh <command>

命令：
  status           看服务状态 + 已装模型 + 当前推理（CPU/GPU 高亮）
  recommend        看本机硬件推荐合适模型
  pull <model>     拉模型
  rm <model>       删模型释放磁盘
  test <model>     ping 一句"你好"看响应时间
  bench <model>    模拟 ChuanYi 长 prompt 看真实速度 + 工具命中
  list             列已装模型 + 是否在 ChuanYi DB 里注册
  register <model> 生成 SQL 把 Ollama 模型注册到 ChuanYi DB

新人推荐流程（30 秒）：
  bash scripts/ollama-helper.sh recommend
  bash scripts/ollama-helper.sh pull qwen2.5:3b
  bash scripts/ollama-helper.sh bench qwen2.5:3b
  bash scripts/ollama-helper.sh register qwen2.5:3b
EOF
      ;;
    *)
      err "未知命令：$cmd"
      echo "  bash scripts/ollama-helper.sh help"
      return 1
      ;;
  esac
}

main "$@"
