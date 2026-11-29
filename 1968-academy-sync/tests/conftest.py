"""夹具：真实 PostgreSQL 16 + 每例重置 CRM mock；被测 schema 由 Alembic 迁移建出。"""
from __future__ import annotations

import os
import sys
from datetime import datetime, timedelta, timezone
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
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from academy import runtime  # noqa: E402
from academy.db import SessionLocal, engine  # noqa: E402
from academy.models import AcademySession, Course, LearningRecord, MemberContact, Base  # noqa: E402
from academy.main import app  # noqa: E402

CHECKIN = datetime(2026, 11, 20, 9, 30, tzinfo=timezone.utc)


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
def _clean():
    runtime.reset_crm()
    yield
    with engine.begin() as conn:
        for table in reversed(Base.metadata.sorted_tables):
            conn.execute(table.delete())


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture
def db():
    s = SessionLocal()
    try:
        yield s
    finally:
        s.close()


@pytest.fixture
def seed(db):
    """一门「挂 2 个标签」的课：1 个赛道标签（写企业）+ 1 个兴趣话题（写联系人）。"""

    def _seed(
        course_no="ACAD-2026-007",
        name="智能制造与产线改造实务",
        track_tags=("mfg_smart",),
        interest_tags=("ai_vision",),
        personalization=True,
        checkin_at=CHECKIN,
        status="registered",
    ):
        course = Course(
            course_no=course_no,
            name=name,
            track_tags=list(track_tags),
            interest_tags=list(interest_tags),
        )
        db.add(course)
        db.flush()
        session = AcademySession(
            course_id=course.id, period="2026 冬季一期", checkin_at=checkin_at
        )
        db.add(session)
        db.flush()
        member = MemberContact(
            id="ct_demo_001", company_id="c_demo_001", name="李工（虚构）",
            personalization_enabled=personalization,
        )
        if db.get(MemberContact, member.id) is None:
            db.add(member)
        record = LearningRecord(
            session_id=session.id,
            member_company_id="c_demo_001",
            contact_id="ct_demo_001",
            status=status,
            checkin_at=checkin_at,
        )
        db.add(record)
        db.commit()
        return {"course": course.id, "session": session.id, "record": record.id, "member": member.id}

    return _seed
