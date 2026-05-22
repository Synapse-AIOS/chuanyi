#!/usr/bin/env bash
# 重新解析 + 导入 LittleMart OpenAPI（让 x-cy-* 前缀兼容修复生效）
#
# 用法: bash scripts/reimport-littlemart.sh

set -euo pipefail

PROJECT_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

# 全部交给 Python，避免 shell 嵌大 JSON 时的转义灾难
exec python3 "$PROJECT_ROOT/scripts/_reimport_littlemart.py" "$@"
