# 传译 ChuanYi - 主服务多阶段构建
#
# Stage 1: 前端构建（Vue 3 控制台）
# Stage 2: 后端构建（依赖安装 + 包构建）
# Stage 3: 运行镜像（轻量）

# ============================================================================
# Stage 1: 前端控制台构建
# ============================================================================
FROM node:20-alpine AS frontend-builder

WORKDIR /build/console

# 启用 corepack 以使用 pnpm
RUN corepack enable

# 拷贝 package.json 先装依赖（Layer 缓存）
COPY chuanyi-console/package.json chuanyi-console/pnpm-lock.yaml* ./
RUN pnpm install --frozen-lockfile || pnpm install

# 拷贝源码并构建
COPY chuanyi-console/ ./
RUN pnpm build

# ============================================================================
# Stage 2: 后端构建
# ============================================================================
FROM python:3.11-slim AS backend-builder

WORKDIR /build

# 系统依赖（构建用）
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    curl \
    && rm -rf /var/lib/apt/lists/*

# 安装 Python 依赖到 venv
RUN python -m venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"

# 拷贝项目元信息（先装依赖，利用 Layer 缓存）
COPY pyproject.toml README.md ./
COPY chuanyi/__init__.py chuanyi/__init__.py
COPY cli/__init__.py cli/__init__.py
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -e .

# 拷贝完整源码
COPY chuanyi/ ./chuanyi/
COPY cli/ ./cli/
COPY migrations/ ./migrations/
COPY alembic.ini ./

# ============================================================================
# Stage 3: 运行镜像
# ============================================================================
FROM python:3.11-slim AS runtime

LABEL maintainer="ChuanYi Team"
LABEL org.opencontainers.image.title="chuanyi"
LABEL org.opencontainers.image.description="给传统系统加对话能力的中间件"
LABEL org.opencontainers.image.source="https://github.com/chuanyi/chuanyi"

# 系统依赖（运行用）
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    libpq5 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd -r -u 1000 -m -s /bin/bash chuanyi

# 拷贝 venv
COPY --from=backend-builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH"
ENV PYTHONUNBUFFERED=1
ENV PYTHONDONTWRITEBYTECODE=1

# 应用目录
WORKDIR /app

# 拷贝后端代码
COPY --from=backend-builder /build/chuanyi /app/chuanyi
COPY --from=backend-builder /build/cli /app/cli
COPY --from=backend-builder /build/migrations /app/migrations
COPY --from=backend-builder /build/alembic.ini /app/alembic.ini

# 拷贝前端 dist
COPY --from=frontend-builder /build/console/dist /app/console-dist

# 配置目录
RUN mkdir -p /etc/chuanyi /var/lib/chuanyi/scripts /var/log/chuanyi && \
    chown -R chuanyi:chuanyi /var/lib/chuanyi /var/log/chuanyi

USER chuanyi

EXPOSE 8000 8001

# 健康检查
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD curl -f http://localhost:8000/healthz || exit 1

# 启动命令（默认）。生产可用 gunicorn / supervisor 等
CMD ["uvicorn", "chuanyi.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8000", \
     "--workers", "4", \
     "--no-access-log"]
