# -*- coding: utf-8 -*-
"""1968 复现用种子数据：本单没有「建课程/建记录」的 HTTP 端点，验收要跑完整链路
必须先有学院侧数据。此脚本把数据直接写进 PG，并把 id 落到 /tmp/seed1968.json。

用法：DATABASE_URL=postgresql+psycopg://... python3 tools/seed_demo.py
幂等：每次先清空本单四张表再插入，可反复执行。
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
from datetime import datetime, timezone

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from sqlalchemy import create_engine, delete
from sqlalchemy.orm import Session

from academy.models import (
    AcademySession,
    Course,
    LearningRecord,
    MemberContact,
    SyncedTagLink,
    Base,
)

CHECK_A = datetime(2026, 11, 20, 9, 30, tzinfo=timezone.utc)
CHECK_B = datetime(2026, 12, 1, 9, 30, tzinfo=timezone.utc)


def main() -> None:
    url = os.environ["DATABASE_URL"]
    engine = create_engine(url, future=True)
    with Session(engine) as db:
        for table in (SyncedTagLink, LearningRecord, AcademySession, Course, MemberContact):
            db.execute(delete(table))

        db.add_all([
            MemberContact(id="c_m1", company_id="co_1", name="会员甲", personalization_enabled=True),
            MemberContact(id="c_m2", company_id="co_1", name="会员乙", personalization_enabled=False),
            Course(id="k_a", course_no="ACAD-A", name="课A",
                   track_tags=["T_TRACK_A"], interest_tags=["T_INT_1"]),
            Course(id="k_b", course_no="ACAD-B", name="课B",
                   track_tags=["T_TRACK_A"], interest_tags=["T_INT_2"]),
            AcademySession(id="s_a", course_id="k_a", period="2026 冬季一期", checkin_at=CHECK_A),
            AcademySession(id="s_b", course_id="k_b", period="2026 冬季二期", checkin_at=CHECK_B),
            LearningRecord(id="r_a1", session_id="s_a", member_company_id="co_1",
                           contact_id="c_m1", status="registered", checkin_at=CHECK_A),
            LearningRecord(id="r_b1", session_id="s_b", member_company_id="co_1",
                           contact_id="c_m1", status="registered", checkin_at=CHECK_B),
            LearningRecord(id="r_a2", session_id="s_a", member_company_id="co_1",
                           contact_id="c_m2", status="registered", checkin_at=CHECK_A),
        ])
        db.commit()

    ids = {"r_a1": "r_a1", "r_b1": "r_b1", "r_a2": "r_a2", "c_m1": "c_m1",
           "c_m2": "c_m2", "k_a": "k_a", "k_b": "k_b",
           "check_a": CHECK_A.isoformat(), "check_b": CHECK_B.isoformat()}
    with open("/tmp/seed1968.json", "w", encoding="utf-8") as fh:
        json.dump(ids, fh, ensure_ascii=False, indent=1)
    print(json.dumps(ids, ensure_ascii=False))


if __name__ == "__main__":
    main()
