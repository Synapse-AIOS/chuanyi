#!/usr/bin/env python3
"""重新解析 + 导入 LittleMart OpenAPI 到 ChuanYi DB。

被 scripts/reimport-littlemart.sh 调用。也可以直接：
    python3 scripts/_reimport_littlemart.py
"""

from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

CHUANYI = os.environ.get("CHUANYI_API", "http://localhost:8000")
LITTLEMART = os.environ.get("LITTLEMART_URL", "http://localhost:9100")
APP_NAME = os.environ.get("APP_NAME", "demo-app")
TOOLSET_NAME = os.environ.get("TOOLSET_NAME", "service-9100")

# v0.4.3：强制本地地址绕过系统代理（用户开 Clash/Surge 时本地服务会被拦 502）
# 这里在 import urllib 之前/之后都设：urllib 启动时读 env，每次新建 ProxyHandler 也会再读
_existing_no_proxy = os.environ.get("NO_PROXY", "")
_required = {"localhost", "127.0.0.1", "::1"}
_have = {x.strip() for x in _existing_no_proxy.split(",") if x.strip()}
_merged = _have | _required
os.environ["NO_PROXY"] = ",".join(sorted(_merged))
os.environ["no_proxy"] = os.environ["NO_PROXY"]

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEV_KEY_FILE = PROJECT_ROOT / "data" / ".dev_key"


def post_json(url: str, body: dict, headers: dict) -> dict:
    """POST JSON, return parsed JSON. Raise on HTTP error。"""
    data = json.dumps(body).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json", **headers},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        body_text = e.read().decode("utf-8", errors="replace")
        try:
            body_json = json.loads(body_text)
        except Exception:
            body_json = body_text
        raise SystemExit(f"❌ HTTP {e.code} 调 {url}\n{json.dumps(body_json, ensure_ascii=False, indent=2)}") from e
    except urllib.error.URLError as e:
        raise SystemExit(f"❌ 连不上 {url} — {e.reason}\n（确认 ChuanYi 后端起着？端口 {urlparse(url).port}）") from e


def main() -> int:
    if not DEV_KEY_FILE.exists():
        print(f"❌ 找不到 dev key: {DEV_KEY_FILE}", file=sys.stderr)
        print("   先跑过 chuanyi bootstrap 才会生成。", file=sys.stderr)
        return 1
    key = DEV_KEY_FILE.read_text(encoding="utf-8").strip()
    auth = {"Authorization": f"Bearer {key}"}

    # ─── Step 1：parse（拉 OpenAPI + 解析） ───
    print(f"▶ 1/2 解析 {LITTLEMART}/openapi.json ...")
    parsed = post_json(
        f"{CHUANYI}/admin/openapi/parse",
        {"source_type": "openapi_url", "source_url": f"{LITTLEMART}/openapi.json"},
        auth,
    )

    raw = parsed.get("raw_content")
    if not raw:
        print("❌ parse 响应里没有 raw_content：")
        print(json.dumps(parsed, ensure_ascii=False, indent=2))
        return 1

    n_tools = len(parsed.get("tools", []))
    warns = parsed.get("warnings", []) or []
    errs = parsed.get("errors", []) or []
    print(f"   parse OK：{n_tools} 个工具 / {len(warns)} warning / {len(errs)} error")
    # 工具数 < 5 时打详细的 warning，方便定位是哪条规则把工具吞掉了
    if n_tools < 5 and warns:
        print("   ↓ 前 10 条 warning：")
        for w in warns[:10]:
            print(f"     [{w.get('level','?')}] {w.get('message','')}")
    if errs:
        print("   ↓ errors：")
        for e in errs[:10]:
            print(f"     [{e.get('level','?')}] {e.get('message','')}")

    # ─── Step 2：import（覆盖到 DB） ───
    print(f"▶ 2/2 导入到 toolset_name={TOOLSET_NAME}, app_name={APP_NAME} ...")
    result = post_json(
        f"{CHUANYI}/admin/openapi/import",
        {
            "app_name": APP_NAME,
            "toolset_name": TOOLSET_NAME,
            "raw_content": raw,
            "source_type": "openapi_url",
            "source_url": f"{LITTLEMART}/openapi.json",
            "base_url": LITTLEMART,
        },
        auth,
    )

    print(json.dumps(result, ensure_ascii=False, indent=2))

    # ─── Step 3：抽样看新解析出来的 mode 分布 ───
    toolset_id = result.get("toolset_id")
    if toolset_id:
        try:
            req = urllib.request.Request(
                f"{CHUANYI}/admin/apps/{APP_NAME}/toolsets/{toolset_id}/tools",
                headers=auth,
            )
            with urllib.request.urlopen(req, timeout=10) as resp:
                tools = json.loads(resp.read().decode("utf-8"))
            from collections import Counter

            modes = Counter(t.get("semantic_mode", "?") for t in tools)
            print(f"\n▶ 工具 mode 分布: {dict(modes)}")
            print("   样本（前 6 条）：")
            for t in tools[:6]:
                print(f"     {t.get('method', '?'):6s} {t.get('path', '?'):32s} -> {t.get('semantic_mode', '?')}")
            if modes.get("inline", 0) >= 5:
                print("\n✅ inline 模式工具 ≥ 5 个，前缀兼容修复已生效。")
            elif modes.get("link", 0) == sum(modes.values()):
                print(
                    "\n⚠ 全部还是 link —— 后端可能没用到新 parser。\n"
                    "  确认 mac-up.sh 已重启（uvicorn --reload 默认会自动重载，但本次改的是 import 路径上的代码，最稳妥是手动重启）。",
                )
        except Exception as e:  # noqa: BLE001
            print(f"   （抽样查 mode 失败，不影响导入：{e}）")

    print("\n试试在 LittleMart AI 助手里问「今天卖了多少？」")
    return 0


if __name__ == "__main__":
    sys.exit(main())
