"""测试夹具。

要点：
1. 数据库是真实 PostgreSQL 16，建表只走 Alembic 迁移（不调用 create_all）；
2. 每个用例前 TRUNCATE，用例之间互不影响；
3. 身份通过请求头注入（APP_ENV=test 下由 S2-IAM 桩解析）；
4. 活动模块批量接口用 MockActivityClient，可在用例里改 overrides 模拟状态漂移。
"""
from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

TEST_DB_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+psycopg://academy:academy_dev_pw@127.0.0.1:5433/academy",
)
os.environ["DATABASE_URL"] = TEST_DB_URL
os.environ["APP_ENV"] = "test"
os.environ.setdefault("ACTIVITY_CLIENT", "mock")

# 固定 UUID，方便断言与排错
ORG_ID = "11111111-1111-1111-1111-111111111111"
OTHER_ORG_ID = "11111111-1111-1111-1111-999999999999"
SITE_ID = "22222222-2222-2222-2222-222222222222"
MANAGER_A_ID = "33333333-3333-3333-3333-333333333333"
MANAGER_B_ID = "44444444-4444-4444-4444-444444444444"
ADMIN_ID = "55555555-5555-5555-5555-555555555555"
OPERATOR_ID = "66666666-6666-6666-6666-666666666666"

os.environ["IAM_USER_NAMES"] = json.dumps(
    {MANAGER_A_ID: "王海", MANAGER_B_ID: "李静"}, ensure_ascii=False
)

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import text  # noqa: E402

from app.activity import MockActivityClient, get_activity_client  # noqa: E402
from app.db import SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def migrated() -> None:
    """整轮测试只跑一次迁移，把表建出来。"""
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "alembic"))
    cfg.set_main_option("sqlalchemy.url", TEST_DB_URL)
    command.upgrade(cfg, "head")


@pytest.fixture(autouse=True)
def db_clean(migrated):
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE acad_audit_log, acad_enrollment, crm_member, acad_session "
                "RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def activity():
    """活动模块批量接口 mock；用例可改 overrides 制造状态漂移。"""
    mock = MockActivityClient()
    app.dependency_overrides[get_activity_client] = lambda: mock
    yield mock
    app.dependency_overrides.pop(get_activity_client, None)


@pytest.fixture()
def headers():
    def _make(user_id: str, roles: list[str], name: str = "") -> dict[str, str]:
        from urllib.parse import quote

        return {
            "X-Principal-Id": user_id,
            "X-Principal-Org": ORG_ID,
            "X-Principal-Site": SITE_ID,
            "X-Principal-Name": quote(name),
            "X-Principal-Roles": ",".join(roles),
        }

    return _make


@pytest.fixture()
def seeded():
    """造一批报名数据。

    有效报名 10 条（registered），其中 7 条已签到、1 条为非会员；
    另有候补 2 条、待审核 1 条，共 13 条。

    归属：会员经理「王海」9 条（6 条有效 + 1 条非会员有效 + 2 条候补），
         会员经理「李静」4 条（3 条有效 + 1 条待审核）。
    """
    from app.models import AcadEnrollment, AcadSession, CrmMember

    db = SessionLocal()
    now = datetime.now(timezone.utc)

    session_row = AcadSession(
        org_id=ORG_ID, site_id=SITE_ID, title="11 月会员开放日", starts_at=now
    )
    db.add(session_row)
    db.flush()

    # 11 名会员：王海 6 名、李静 5 名
    members: list[CrmMember] = []
    for idx in range(1, 7):
        members.append(
            CrmMember(
                org_id=ORG_ID,
                site_id=SITE_ID,
                name=f"会员{idx:02d}",
                company_short_name=f"会员企业{idx:02d}",
                member_level="金牌" if idx <= 3 else "银牌",
                phone=f"1380000100{idx}",
                owner_manager_id=MANAGER_A_ID if idx <= 6 else MANAGER_B_ID,
            )
        )
    for idx in range(7, 12):
        members.append(
            CrmMember(
                org_id=ORG_ID,
                site_id=SITE_ID,
                name=f"会员{idx:02d}",
                company_short_name=f"会员企业{idx:02d}",
                member_level="标准",
                phone=f"138000010{idx:02d}",
                owner_manager_id=MANAGER_B_ID,
            )
        )
    db.add_all(members)
    db.flush()

    enrollments: list[AcadEnrollment] = []
    key_map: dict[str, AcadEnrollment] = {}

    def add(
        key: str,
        *,
        member: CrmMember | None,
        status: str,
        signed_in: bool,
        manager: str,
        minutes_ago: int,
        name: str | None = None,
        company: str | None = None,
        phone: str | None = None,
        source: str = "mini_program",
        benefit: bool = True,
    ) -> None:
        row = AcadEnrollment(
            org_id=ORG_ID,
            site_id=SITE_ID,
            session_id=session_row.id,
            member_id=member.id if member else None,
            applicant_name=name or (member.name if member else "访客"),
            applicant_company=company or (member.company_short_name if member else None),
            applicant_phone=phone,
            source=source,
            enroll_status=status,
            external_id=f"ext-{key}",
            last_synced_state=status,
            signed_in_at=(now - timedelta(minutes=minutes_ago)) if signed_in else None,
            learning_status="已观看回放" if signed_in else "未开始",
            benefit_deducted=benefit,
            owner_manager_id=manager,
            created_at=now - timedelta(minutes=minutes_ago + 60),
        )
        db.add(row)
        key_map[key] = row
        enrollments.append(row)

    # 王海名下 6 条有效报名，其中 4 条签到
    for i in range(6):
        add(
            f"a_reg_{i}",
            member=members[i],
            status="registered",
            signed_in=i < 4,
            manager=MANAGER_A_ID,
            minutes_ago=10 + i,
        )
    # 王海名下 1 条非会员有效报名（未签到）
    add(
        "a_nonmember",
        member=None,
        status="registered",
        signed_in=False,
        manager=MANAGER_A_ID,
        minutes_ago=30,
        name="张外部",
        company="外部科技（自填）",
        phone="13900009009",
        source="manual_backfill",
        benefit=False,
    )
    # 王海名下 2 条候补
    for i in range(2):
        add(
            f"a_wait_{i}",
            member=members[1],
            status="waitlist",
            signed_in=False,
            manager=MANAGER_A_ID,
            minutes_ago=40 + i,
        )
    # 李静名下 3 条有效报名，全部签到
    for i in range(3):
        add(
            f"b_reg_{i}",
            member=members[6 + i],
            status="registered",
            signed_in=True,
            manager=MANAGER_B_ID,
            minutes_ago=20 + i,
        )
    # 李静名下 1 条待审核
    add(
        "b_pending",
        member=None,
        status="pending_review",
        signed_in=False,
        manager=MANAGER_B_ID,
        minutes_ago=50,
        name="刘待审",
        company="待审企业",
        phone="13700007007",
    )

    db.commit()
    result = {
        "session_id": str(session_row.id),
        "enrollments": {k: str(v.id) for k, v in key_map.items()},
        "registered": 10,
        "signed_in": 7,
        "waitlist": 2,
        "pending": 1,
        "total": 13,
    }
    db.close()
    return result
