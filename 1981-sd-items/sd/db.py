"""数据库连接。目标库 PostgreSQL 16（pgvector），连接串只从环境变量 DATABASE_URL 读取。"""
from __future__ import annotations

import os

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.environ.get("DATABASE_URL", "")
if not DATABASE_URL:
    raise RuntimeError(
        "DATABASE_URL 未设置：本服务目标库为 PostgreSQL 16，建表走 Alembic 迁移，不再提供 SQLite 回落"
    )

engine = create_engine(DATABASE_URL, future=True, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


def init_db() -> None:
    """仅当 AUTO_CREATE=1 时按模型建表（本地一次性临时库）；正常启动与测试都由 Alembic 迁移建表。"""
    if os.environ.get("AUTO_CREATE", "0") != "1":
        return
    from .models import Base

    Base.metadata.create_all(engine)
