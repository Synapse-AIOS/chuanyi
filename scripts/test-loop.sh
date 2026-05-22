#!/usr/bin/env bash
# ============================================================================
# 端到端闭环测试 —— 验证 ChuanYi + LittleMart 全链路无写死数据
#
# 用法：bash scripts/test-loop.sh
#   bash scripts/test-loop.sh "库存少于 100 的商品"  # 自定义问题
#
# 跑完会逐步打印 6 个环节的真实数据，方便快速定位每一步是否符合预期。
# ============================================================================

set -o pipefail
# 不开 set -u —— Mac 自带 bash 3.2 对某些表达式过敏

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PROMPT="${1:-库存少于 100 的商品}"

C_RESET='\033[0m'; C_BLUE='\033[1;34m'; C_GREEN='\033[1;32m'
C_YELLOW='\033[1;33m'; C_RED='\033[1;31m'; C_DIM='\033[2m'

step() { echo -e "\n${C_BLUE}━━━ $1 ━━━${C_RESET}"; }
ok()   { echo -e "${C_GREEN}✓${C_RESET} $1"; }
warn() { echo -e "${C_YELLOW}⚠${C_RESET} $1"; }
err()  { echo -e "${C_RED}✗${C_RESET} $1"; }

KEY=$(cat "$PROJECT_ROOT/data/.dev_key")
SESSION="loop-test-$(date +%s)"

# ------------------------------------------------------------------
step "[1] 直接查 SQLite DB（绕过所有应用层）"
# ------------------------------------------------------------------
DB="$PROJECT_ROOT/demos/littlemart/data.db"
echo "DB 路径: $DB"
echo ""
sqlite3 "$DB" <<EOF
.headers on
.mode column
SELECT 'stock <= 100' AS filter, COUNT(*) AS total FROM products WHERE stock <= 100
UNION ALL
SELECT 'stock <= 10',  COUNT(*) FROM products WHERE stock <= 10
UNION ALL
SELECT 'stock = 0',    COUNT(*) FROM products WHERE stock = 0;
EOF

# ------------------------------------------------------------------
step "[2] 调 LittleMart API（HTTP，每次实查 DB）"
# ------------------------------------------------------------------
echo "GET http://localhost:9100/inventory/low-stock?threshold=100"
TOTAL_API=$(curl -s "http://localhost:9100/inventory/low-stock?threshold=100" \
  | python3 -c "import sys, json; r = json.load(sys.stdin); print(r.get('total', 'ERROR'))" 2>/dev/null)
echo "API 返回 total = ${TOTAL_API:-空}"
echo "期望: 同上面 [1] 中 stock <= 100 那行"

# ------------------------------------------------------------------
step "[3] 检查 ChuanYi DB 里 tool 配置（LLM 看到的 schema）"
# ------------------------------------------------------------------
echo "检查 description 是否含 threshold 提示语..."
DB_DESC=$(docker exec chuanyi-postgres psql -U chuanyi -tA -c \
  "SELECT description FROM tools WHERE path = '/inventory/low-stock';" 2>&1)
if echo "$DB_DESC" | grep -q "用户说"; then
  ok "DB 里 description 含 LLM 提示语"
else
  warn "DB 里 description 不含 LLM 提示语 —— 需要重跑 reimport-littlemart.sh"
fi
echo ""
echo "${C_DIM}${DB_DESC:0:200}...${C_RESET}"

# ------------------------------------------------------------------
step "[4] 发一条聊天给 ChuanYi（让真实 LLM 处理）"
# ------------------------------------------------------------------
echo "Prompt: \"$PROMPT\""
echo "Session: $SESSION"
echo ""
echo "调用 /v1/chat 流式接收，提取 action..."
RESP_FILE="/tmp/loop-test-$$.txt"
curl -s -N -X POST "http://localhost:8000/v1/chat" \
  -H "Authorization: Bearer $KEY" \
  -H "Content-Type: application/json" \
  -d "{\"app\":\"demo-app\",\"session_id\":\"$SESSION\",\"message\":\"$PROMPT\",\"user_context\":{\"user_id\":\"loop-test\"},\"options\":{\"stream\":true}}" \
  > "$RESP_FILE" 2>&1

# 提取 action 数据
python3 << PYEOF
import re, json, sys
content = open("$RESP_FILE").read()
# SSE: event: action / data: {...}
actions = []
text_parts = []
buf = ""
for block in content.split("\n\n"):
    ev, dat = "", ""
    for ln in block.split("\n"):
        if ln.startswith("event:"): ev = ln[6:].strip()
        elif ln.startswith("data:"): dat += ln[5:].strip()
    if not ev: continue
    try:
        data = json.loads(dat)
        if ev == "action": actions.append(data)
        elif ev == "text" and data.get("content"): text_parts.append(data["content"])
    except Exception: pass

print(f"流里收到 action 数: {len(actions)}")
print(f"流里收到 text 总长: {sum(len(t) for t in text_parts)} 字符")
print()
if actions:
    a = actions[0]
    cfg = a.get("config", {})
    pag = cfg.get("pagination") or {}
    print(f"{'─'*60}")
    print(f"Action 类型 : {a.get('type')}.{a.get('subtype')}")
    print(f"标题        : {a.get('title')}")
    print(f"trace_id    : {a.get('trace_id')}")
    print(f"渲染行数    : {len(cfg.get('rows') or [])}")
    print(f"pagination  : page={pag.get('page')} size={pag.get('page_size')} total={pag.get('total')}")
    vm = a.get("view_more")
    if vm:
        print(f"view_more   : label={vm.get('label')!r}")
        print(f"              url={vm.get('url')}")
    print()
    print(f"前 3 行真实数据（来自 DB）:")
    for r in (cfg.get("rows") or [])[:3]:
        print(f"  - {r.get('sku')} | {r.get('name')} | stock={r.get('stock')}")
else:
    print("⚠ 没拿到 action，看 SSE 原始流：")
    print(content[:500])
PYEOF

# ------------------------------------------------------------------
step "[5] 看 ChuanYi tool_calls 表 —— LLM 真传给 API 的参数"
# ------------------------------------------------------------------
echo "查最近 1 条 low_stock 调用（用 [4] 这次的 trace_id）..."
sleep 1  # 等数据库 flush
docker exec chuanyi-postgres psql -U chuanyi -c \
  "SELECT
     left(trace_id, 16) AS trace_prefix,
     arguments::text AS llm_args,
     CASE WHEN external_url IS NULL OR external_url = '' THEN '<空>' ELSE external_url END AS external_url,
     status,
     created_at
   FROM tool_calls
   WHERE tool_name='low_stock' AND session_id='$SESSION'
   ORDER BY created_at DESC LIMIT 1;" 2>&1 | grep -v "^$" | head -8

# ------------------------------------------------------------------
step "[6] 回环对账"
# ------------------------------------------------------------------
LLM_ARGS=$(docker exec chuanyi-postgres psql -U chuanyi -tA -c \
  "SELECT arguments::text FROM tool_calls WHERE tool_name='low_stock' ORDER BY created_at DESC LIMIT 1;" 2>/dev/null)
echo "LLM 实际传的 args: $LLM_ARGS"

THRESHOLD=$(echo "$LLM_ARGS" | python3 -c "
import sys, json
try:
    d = json.loads(sys.stdin.read().strip())
    print(d.get('threshold', 'NO_THRESHOLD'))
except: print('PARSE_ERROR')
" 2>/dev/null)

echo ""
echo "用户问的: \"$PROMPT\""
echo "用户期望 threshold = 100（从 prompt 字面意思）"
echo "LLM 实际 threshold = $THRESHOLD"
echo ""

if [ "$THRESHOLD" = "100" ]; then
  ok "LLM 把 100 正确提取了 —— Tool Calling 准确"
elif [ "$THRESHOLD" = "10" ]; then
  err "LLM 用了默认值 10，没读用户消息里的 100"
  echo "    可能原因："
  echo "    - DeepSeek 工具参数提取偶尔偷懒"
  echo "    - system_prompt few-shot 示例 LLM 没看进去"
  echo "    建议: 换 GPT-4o / Claude，或在 prompt 里加更强提示"
else
  warn "LLM 传的不是预期的 100 或 10：$THRESHOLD"
fi

rm -f "$RESP_FILE"
echo ""
echo -e "${C_DIM}━━━ 所有步骤跑完 ━━━${C_RESET}"
