"""测试夹具：被测 schema 由 Alembic 迁移在真实 PostgreSQL 16 上建出，用例之间清表。"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
TEST_URL = os.environ.get("TEST_DATABASE_URL", "")
if not TEST_URL:
    raise RuntimeError(
        "TEST_DATABASE_URL 未设置：测试必须在 PostgreSQL 16 上跑，"
        "例 postgresql+psycopg://app:app@127.0.0.1:5432/app_test"
    )
os.environ["DATABASE_URL"] = TEST_URL
os.environ["INTERNAL_EVENT_TOKEN"] = "test-internal-token"
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from sd.db import SessionLocal, engine  # noqa: E402
from sd.main import app  # noqa: E402
from sd.models import Base, SdItem  # noqa: E402

EDITOR = {"X-Roles": "ops_specialist", "X-Actor-Id": "u_ops", "X-Company-Id": "c_001"}
FRONT = {"X-Roles": "member_frontend", "X-Actor-Id": "u_front", "X-Company-Id": "c_001"}
EVENT = {"X-Internal-Token": "test-internal-token", "X-Actor-Id": "svc_match"}

PAYLOAD = {
    "kind": "demand",
    "title": "求购两轴数控车床",
    "description": "精度 IT7，交期 60 天",
    "demand_type": "equipment_purchase",
    "industry": "mfg",
    "tags": ["数控", "车床"],
    "publisher_company_id": "c_001",
    "valid_until": "2026-12-31",
    "budget_cents": 1200000,
}


def _reset_and_migrate() -> None:
    """downgrade base → upgrade head：被测表只由交付的迁移脚本建出，不走 create_all。"""
    from alembic import command
    from alembic.config import Config

    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    cfg.set_main_option("sqlalchemy.url", TEST_URL.replace("%", "%%"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")


@pytest.fixture(scope="session", autouse=True)
def _schema():
    _reset_and_migrate()


@pytest.fixture(autouse=True)
def _clean_tables():
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def db_session():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def make_item(client):
    """建一条条目并把它强制改成指定状态（只用于造用例前置）。"""

    def _make(status: str = "draft", **overrides):
        body = dict(PAYLOAD)
        body.update(overrides)
        res = client.post("/api/sd/items", json=body, headers=EDITOR)
        assert res.status_code == 201, res.text
        item = res.json()
        if status != "draft":
            with SessionLocal() as s:
                row = s.get(SdItem, item["id"])
                row.status = status
                s.commit()
            item = client.get("/api/sd/items/%s" % item["id"], headers=EDITOR).json()
        return item

    return _make
