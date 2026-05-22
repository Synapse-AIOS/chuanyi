"""Alembic 迁移环境配置（异步版）。"""

from __future__ import annotations

import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import pool
from sqlalchemy.engine import Connection
from sqlalchemy.ext.asyncio import async_engine_from_config

from chuanyi.settings import get_settings
from chuanyi.storage.models.base import Base

# Alembic Config 对象
config = context.config

# Logging（用 alembic.ini 中的配置）
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# 注入 DATABASE_URL（按 chuanyi.yaml）
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.storage.postgres.build_url())

# Metadata（让 alembic --autogenerate 知道全部模型）
target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Offline 模式（生成 SQL 文件，不连数据库）。"""
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    """Online 模式（连数据库执行迁移）。"""
    connectable = async_engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)

    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    asyncio.run(run_migrations_online())
