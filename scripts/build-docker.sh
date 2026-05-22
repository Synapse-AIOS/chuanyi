#!/bin/bash
# scripts/build-docker.sh
# 构建本地 Docker 镜像。
#
# 用法：
#   ./scripts/build-docker.sh                  # 构建 latest
#   ./scripts/build-docker.sh v1.0.0           # 构建指定版本
#   ./scripts/build-docker.sh v1.0.0 push      # 构建并推送

set -euo pipefail

VERSION="${1:-latest}"
ACTION="${2:-build}"
REGISTRY="${REGISTRY:-chuanyi}"
IMAGE_NAME="${REGISTRY}/chuanyi"

cd "$(dirname "$0")/.."

echo "🔨 构建 ${IMAGE_NAME}:${VERSION}..."

docker build \
    --build-arg VERSION="${VERSION}" \
    --tag "${IMAGE_NAME}:${VERSION}" \
    --tag "${IMAGE_NAME}:latest" \
    --file Dockerfile \
    .

echo "✅ 构建完成：${IMAGE_NAME}:${VERSION}"

if [[ "${ACTION}" == "push" ]]; then
    echo "📤 推送到 registry..."
    docker push "${IMAGE_NAME}:${VERSION}"
    docker push "${IMAGE_NAME}:latest"
    echo "✅ 推送完成"
fi
