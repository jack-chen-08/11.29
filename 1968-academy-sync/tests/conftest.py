"""夹具：独立 SQLite + 每例重置 CRM mock。"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone

import pytest

DB_PATH = "/tmp/academy_test_%s.db" % uuid.uuid4().hex[:8]
os.environ["DATABASE_URL"] = "sqlite:///" + DB_PATH

from fastapi.testclient import TestClient  # noqa: E402

from academy import runtime  # noqa: E402
from academy.db import SessionLocal, engine, init_db  # noqa: E402
from academy.models import AcademySession, Course, LearningRecord, MemberContact, Base  # noqa: E402
from academy.main import app  # noqa: E402

CHECKIN = datetime(2026, 11, 20, 9, 30, tzinfo=timezone.utc)


@pytest.fixture(scope="session", autouse=True)
def _schema():
    init_db()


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
