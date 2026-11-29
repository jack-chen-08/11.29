"""Alembic 运行环境。

数据库地址优先取 alembic.ini 的 sqlalchemy.url（由命令行 -x 或调用方注入），
否则取环境变量 DATABASE_URL；两者都没有则直接报错，不做任何隐式默认。
"""
from __future__ import annotations

import os
import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

_url = config.get_main_option("sqlalchemy.url") or os.environ.get("DATABASE_URL")
if not _url:
    raise RuntimeError("未提供数据库地址：请设置 DATABASE_URL 或 alembic -x url=...")
config.set_main_option("sqlalchemy.url", _url)

# app.db 在导入时读取 DATABASE_URL，这里确保一致
os.environ.setdefault("DATABASE_URL", _url)

from app import models  # noqa: F401,E402  确保模型注册到 metadata
from app.db import Base  # noqa: E402

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=_url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    section = config.get_section(config.config_ini_section, {})
    connectable = engine_from_config(
        section, prefix="sqlalchemy.", poolclass=pool.NullPool
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
