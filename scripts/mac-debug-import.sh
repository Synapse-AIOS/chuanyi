#!/usr/bin/env bash
# 自检脚本：导入 OpenAPI 报 500 时一次性排查
#
# 用法：bash scripts/mac-debug-import.sh
#
# 把全部输出复制贴给 Claude

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_ROOT"

# 加载 venv + .env
[ -d ".venv" ] && source .venv/bin/activate 2>/dev/null
if [ -f ".env" ]; then
  set -a; source .env 2>/dev/null; set +a
fi

GREEN='\033[0;32m'
RED='\033[0;31m'
YELLOW='\033[1;33m'
NC='\033[0m'
ok()   { echo -e "${GREEN}[ OK ]${NC} $1"; }
fail() { echo -e "${RED}[FAIL]${NC} $1"; }
warn() { echo -e "${YELLOW}[WARN]${NC} $1"; }

echo "════════════════════════════════════════════════════════"
echo "  ChuanYi 导入 OpenAPI 失败排查"
echo "  时间：$(date)"
echo "════════════════════════════════════════════════════════"
echo ""

# ─── 1. 后端在跑吗 ──────────────────────────────────
echo "▶ 1. 后端 :8000 健康检查"
if curl -sf -o /dev/null -m 3 http://localhost:8000/healthz; then
  ok "后端 OK"
  curl -s http://localhost:8000/healthz
  echo ""
else
  fail "后端连不上 http://localhost:8000"
  echo "  → 在另一个终端跑：bash scripts/mac-up.sh"
fi
echo ""

# ─── 2. mock-server 在跑吗 ──────────────────────────
echo "▶ 2. Mock Server :9100 可达性"
if curl -sf -o /dev/null -m 3 http://localhost:9100/openapi.yaml; then
  ok "Mock Server OK"
else
  fail "Mock Server 连不上 http://localhost:9100"
  echo "  → 在另一个终端跑：chuanyi mock-server"
fi
echo ""

# ─── 3. 拿到 OpenAPI 的前 30 行 ─────────────────────
echo "▶ 3. OpenAPI YAML 内容（前 30 行）"
if curl -sf -m 3 http://localhost:9100/openapi.yaml 2>/dev/null | head -30; then
  ok "YAML 已获取"
else
  fail "拉不到 OpenAPI"
fi
echo ""

# ─── 4. 后端 PARSE 端点直接打 ───────────────────────
echo "▶ 4. 后端 /admin/openapi/parse 直接调（看真错误）"
RESP=$(curl -s -w "\nHTTP_STATUS:%{http_code}" -m 15 \
  -X POST http://localhost:8000/admin/openapi/parse \
  -H 'Content-Type: application/json' \
  -d '{
    "source_type": "openapi_url",
    "source_url": "http://localhost:9100/openapi.yaml",
    "timeout_seconds": 10
  }' 2>&1)
echo "$RESP"
echo ""

STATUS=$(echo "$RESP" | grep -oE 'HTTP_STATUS:[0-9]+' | cut -d: -f2)
if [ "$STATUS" = "200" ]; then
  ok "Parse 端点工作正常！前端 500 可能是另一个问题（缓存？Cookie？）"
elif [ "$STATUS" = "400" ]; then
  warn "400 = 业务错误，看上面 detail.message"
elif [ "$STATUS" = "500" ]; then
  fail "Parse 端点真的 500，需要看后端日志 traceback"
else
  fail "未知状态：$STATUS"
fi
echo ""

# ─── 5. python 直接调 parse_openapi（绕过 HTTP） ────
echo "▶ 5. Python 直接调 parse_openapi（跳过网络层）"
python3 - <<'PY' 2>&1 || true
import sys
sys.path.insert(0, '.')
import urllib.request

try:
    with urllib.request.urlopen('http://localhost:9100/openapi.yaml', timeout=3) as r:
        raw = r.read().decode('utf-8')
except Exception as e:
    print(f"[FAIL] 拉 yaml 失败：{e}")
    sys.exit(1)

print(f"YAML 长度：{len(raw)} 字符")

try:
    from chuanyi.registry.openapi_parser import parse_openapi
    result = parse_openapi(raw)
    print(f"[OK] 解析成功：{len(result.tools)} 个工具")
    print(f"     warnings: {len(result.warnings)}")
    print(f"     errors:   {len(result.errors)}")
    if result.errors:
        for e in result.errors[:5]:
            print(f"     ✗ {e.level}: {e.message}")
    if result.warnings:
        for w in result.warnings[:5]:
            print(f"     ~ {w.level}: {w.message}")
except Exception as e:
    import traceback
    print(f"[FAIL] 解析抛异常：{type(e).__name__}: {e}")
    traceback.print_exc()
PY
echo ""

# ─── 6. 后端日志最近 50 行 ──────────────────────────
echo "▶ 6. 后端日志的最近错误（如果有 docker logs）"
if docker logs chuanyi-postgres &>/dev/null 2>&1; then
  echo "(postgres 没问题，跳)"
fi
echo "  ⚠ uvicorn 后端是前台跑的，看 mac-up.sh 终端的红字 traceback。"
echo "    重点找时间戳约 $(date '+%H:%M') 附近的 ERROR / Exception 行。"
echo ""

echo "════════════════════════════════════════════════════════"
echo "  排查完毕。把上面整段输出复制贴回来。"
echo "════════════════════════════════════════════════════════"
