"""启动配置加载（ADR-0012）。

按 docs/v4/11-基础设施与部署.md §2 定义：
- 启动配置走 chuanyi.yaml + 环境变量
- 业务配置走数据库 + UI（不在本模块）

加载优先级：
1. 环境变量 CHUANYI_CONFIG_PATH 指定的文件
2. ./chuanyi.yaml
3. /etc/chuanyi/chuanyi.yaml
4. 抛 FileNotFoundError

env 变量插值：YAML 中 ${VAR_NAME} 或 ${VAR_NAME:-default} 会被替换。
"""

from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field

# ============================================================================
# 子配置模型（与 chuanyi.example.yaml 对应）
# ============================================================================


class ServerSettings(BaseModel):
    host: str = "0.0.0.0"
    port: int = 8000
    workers: int = 4
    request_timeout_seconds: int = 300


class ConsoleAuthBootstrap(BaseModel):
    username: str = "admin"
    password_env: str = "BOOTSTRAP_ADMIN_PASSWORD"


class ConsoleAuth(BaseModel):
    type: Literal["basic", "oauth"] = "basic"
    bootstrap_admin: ConsoleAuthBootstrap = Field(default_factory=ConsoleAuthBootstrap)


class ConsoleSettings(BaseModel):
    enabled: bool = True
    port: int = 8001
    static_dir: str = "/app/console-dist"
    auth: ConsoleAuth = Field(default_factory=ConsoleAuth)


class PostgresSettings(BaseModel):
    url_env: str = "DATABASE_URL"
    host: str = "postgres"
    port: int = 5432
    user: str = "chuanyi"
    password_env: str = "DB_PASSWORD"
    database: str = "chuanyi"
    pool_size: int = 10
    max_overflow: int = 20
    pool_recycle_seconds: int = 3600

    def build_url(self) -> str:
        """优先用 url_env 指定的环境变量，否则按字段拼装。"""
        url = os.getenv(self.url_env)
        if url:
            return url
        password = os.getenv(self.password_env, "")
        return (
            f"postgresql+asyncpg://{self.user}:{password}"
            f"@{self.host}:{self.port}/{self.database}"
        )


class RedisSettings(BaseModel):
    url: str = "redis://redis:6379/0"
    pool_size: int = 50


class StorageSettings(BaseModel):
    postgres: PostgresSettings = Field(default_factory=PostgresSettings)
    redis: RedisSettings = Field(default_factory=RedisSettings)


class SecuritySettings(BaseModel):
    encryption_key_env: str = "ENCRYPTION_KEY"
    jwt_secret_env: str = "JWT_SECRET"
    api_key_min_length: int = 32
    max_request_body_bytes: int = 1_048_576
    max_message_chars: int = 8000
    allow_delete_tools: bool = False


class LoggingSettings(BaseModel):
    level: Literal["debug", "info", "warning", "error"] = "info"
    format: Literal["json", "console"] = "json"
    output: Literal["stdout", "file"] = "stdout"


class MetricsSettings(BaseModel):
    enabled: bool = True
    path: str = "/metrics"
    namespace: str = "chuanyi"


class TracingSettings(BaseModel):
    enabled: bool = False
    exporter: Literal["otlp", "jaeger", "console"] = "otlp"
    endpoint_env: str = "OTEL_ENDPOINT"
    sample_rate: float = 0.1


class AuditSettings(BaseModel):
    enabled: bool = True
    backend: Literal["postgres"] = "postgres"
    retention_days: int = 90


class FeedbackSettings(BaseModel):
    retention_days: int = 365
    pii_masking_level: Literal["strict", "moderate", "none"] = "moderate"


class ObservabilitySettings(BaseModel):
    metrics: MetricsSettings = Field(default_factory=MetricsSettings)
    tracing: TracingSettings = Field(default_factory=TracingSettings)
    audit: AuditSettings = Field(default_factory=AuditSettings)
    feedback: FeedbackSettings = Field(default_factory=FeedbackSettings)


class CorsSettings(BaseModel):
    enabled: bool = True
    allow_origins: list[str] = Field(default_factory=list)
    allow_credentials: bool = True


class RateLimitSettings(BaseModel):
    enabled: bool = True
    per_user_qps: int = 10
    per_app_qps: int = 100
    per_ip_qps: int = 50


class SessionsSettings(BaseModel):
    backend: Literal["redis"] = "redis"
    ttl_hours: int = 24
    max_messages_per_session: int = 50


class FeaturesSettings(BaseModel):
    insights_enabled: bool = True
    advisor_enabled: bool = False
    custom_python_enabled: bool = False


class DevSettings(BaseModel):
    reload: bool = False
    debug: bool = False
    prompt_logging: bool = False


class Settings(BaseModel):
    """根配置对象。"""

    server: ServerSettings = Field(default_factory=ServerSettings)
    console: ConsoleSettings = Field(default_factory=ConsoleSettings)
    storage: StorageSettings = Field(default_factory=StorageSettings)
    security: SecuritySettings = Field(default_factory=SecuritySettings)
    logging: LoggingSettings = Field(default_factory=LoggingSettings)
    observability: ObservabilitySettings = Field(default_factory=ObservabilitySettings)
    cors: CorsSettings = Field(default_factory=CorsSettings)
    rate_limit: RateLimitSettings = Field(default_factory=RateLimitSettings)
    sessions: SessionsSettings = Field(default_factory=SessionsSettings)
    features: FeaturesSettings = Field(default_factory=FeaturesSettings)
    dev: DevSettings = Field(default_factory=DevSettings)
    # bootstrap / tool_executor / healthcheck 等留给后续 Phase 加


# ============================================================================
# 加载 + env 插值
# ============================================================================

# ${VAR}  或 ${VAR:-default}
ENV_VAR_PATTERN = re.compile(r"\$\{([A-Z_][A-Z0-9_]*)(?::-(.*?))?\}")


def _interpolate_env(value: Any) -> Any:
    """递归替换字符串里的 ${VAR} / ${VAR:-default}。"""
    if isinstance(value, str):

        def replace(match: re.Match[str]) -> str:
            var_name = match.group(1)
            default = match.group(2) or ""
            return os.getenv(var_name, default)

        return ENV_VAR_PATTERN.sub(replace, value)
    if isinstance(value, list):
        return [_interpolate_env(v) for v in value]
    if isinstance(value, dict):
        return {k: _interpolate_env(v) for k, v in value.items()}
    return value


def _find_config_path() -> Path | None:
    """按优先级查找配置文件。找不到返回 None（让 load_settings 回退默认）。"""
    # 1. 环境变量指定
    if env_path := os.getenv("CHUANYI_CONFIG_PATH"):
        path = Path(env_path)
        if path.exists():
            return path
        raise FileNotFoundError(f"CHUANYI_CONFIG_PATH 指定但不存在: {env_path}")

    # 2. 当前目录
    cwd_path = Path.cwd() / "chuanyi.yaml"
    if cwd_path.exists():
        return cwd_path

    # 3. 向上递归找（最多 5 层）—— 让 cli 不在项目根也能跑
    here = Path.cwd().resolve()
    for parent in [here, *list(here.parents)[:5]]:
        candidate = parent / "chuanyi.yaml"
        if candidate.exists():
            return candidate
        # 同时认 example 作为开发兜底
        example_candidate = parent / "chuanyi.example.yaml"
        if example_candidate.exists() and (parent / "pyproject.toml").exists():
            # 项目根（含 pyproject.toml）的 example
            return example_candidate

    # 4. /etc/chuanyi/
    etc_path = Path("/etc/chuanyi/chuanyi.yaml")
    if etc_path.exists():
        return etc_path

    # 找不到 → 返回 None，让上层用默认 Settings()
    return None


def load_settings(path: Path | None = None) -> Settings:
    """从指定路径或自动发现路径加载配置。

    找不到 yaml 时回退到默认 Settings()（仅靠 .env / 环境变量驱动）。
    这种"开发期 zero-config"很关键 —— 让 chuanyi tool test、install-local-model
    这种命令不强求 cwd 在项目根。
    """
    config_path = path if path is not None else _find_config_path()
    if config_path is None:
        # 完全无 yaml：用默认值（Settings 各字段都有合理默认）
        return Settings()
    raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"配置文件根必须是 mapping，实际：{type(raw).__name__}")
    interpolated = _interpolate_env(raw)
    return Settings.model_validate(interpolated)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """单例化的配置访问器。

    第一次调用时加载，后续返回缓存。
    Reload 时调用 get_settings.cache_clear() 然后重新调用。
    """
    return load_settings()
