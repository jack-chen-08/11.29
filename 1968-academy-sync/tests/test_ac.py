"""AC1–AC4 与边界。"""
from __future__ import annotations

from datetime import timedelta, timezone

from academy import runtime
from academy.db import SessionLocal
from academy.models import LearningRecord, SyncedTagLink
from academy.sync import LearningProfileSync
from academy.schemas import noop  # noqa: F401  (占位导入，见 schemas.py)
from tests.conftest import CHECKIN


def test_ac1_one_interaction_and_two_tag_links(client, seed):
    ids = seed()
    res = client.post("/api/academy/records/%s/complete" % ids["record"])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["status"] == "completed"
    assert sorted(body["tags_created"]) == ["ai_vision", "mfg_smart"]

    crm = runtime.crm
    assert len(crm.interactions) == 1
    assert len(crm.tag_links) == 2
    assert len(crm.ops("create_interaction")) == 1
    assert len(crm.ops("create_tag_link")) == 2


def test_interaction_fields_match_spec(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    itc = list(runtime.crm.interactions.values())[0]
    assert itc.type == "活动"
    assert itc.channel == "系统生成"
    assert itc.company_id == "c_demo_001"
    assert itc.contact_id == "ct_demo_001"
    occurred = itc.occurred_at if itc.occurred_at.tzinfo else itc.occurred_at.replace(tzinfo=timezone.utc)
    assert occurred == CHECKIN
    assert itc.summary == "参加学院课程：智能制造与产线改造实务（2026 冬季一期）"
    assert itc.related_object["type"] == "academy_session"
    assert itc.related_object["id"] == ids["session"]


def test_tag_link_fields_match_spec(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    want_until = (CHECKIN + timedelta(days=365)).date()
    for link in runtime.crm.tag_links.values():
        assert link.source == "行为"
        assert link.confidence == 1.0
        assert link.review_status == "已确认"
        assert link.evidence == "完成课程 ACAD-2026-007"
        assert link.valid_until == want_until
    company_link = [l for l in runtime.crm.tag_links.values() if l.target_type == "company"][0]
    contact_link = [l for l in runtime.crm.tag_links.values() if l.target_type == "contact"][0]
    assert (company_link.target_id, company_link.tag_code, company_link.tag_kind) == ("c_demo_001", "mfg_smart", "track")
    assert (contact_link.target_id, contact_link.tag_code, contact_link.tag_kind) == ("ct_demo_001", "ai_vision", "interest")


def test_ac2_second_course_only_extends_valid_until(client, seed):
    first = seed(course_no="ACAD-2026-007", track_tags=("mfg_smart",), interest_tags=())
    second = seed(
        course_no="ACAD-2027-002",
        name="产线数据采集进阶",
        track_tags=("mfg_smart",),
        interest_tags=(),
        checkin_at=CHECKIN + timedelta(days=40),
    )
    client.post("/api/academy/records/%s/complete" % first["record"])
    client.post("/api/academy/records/%s/complete" % second["record"])

    crm = runtime.crm
    assert len(crm.tag_links) == 1, "同一标签不能重复创建"
    link = list(crm.tag_links.values())[0]
    assert link.valid_until == (CHECKIN + timedelta(days=40) + timedelta(days=365)).date()
    assert len(crm.ops("create_tag_link")) == 1
    assert len(crm.ops("extend_tag_link")) == 1
    assert sorted(link.source_course_nos) == ["ACAD-2026-007", "ACAD-2027-002"]


def test_ac3_personalization_off_no_tag_link(client, seed):
    ids = seed(personalization=False)
    res = client.post("/api/academy/records/%s/complete" % ids["record"])
    assert res.status_code == 200
    assert res.json()["tags_skipped"] is True
    assert len(runtime.crm.interactions) == 1, "关闭个性化仍要写互动记录"
    assert runtime.crm.tag_links == {}
    assert runtime.crm.ops("create_tag_link") == []


def test_ac4_revoke_reverts_interaction_and_tags(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    assert len(runtime.crm.tag_links) == 2

    res = client.post("/api/academy/records/%s/revoke" % ids["record"])
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["revoked"] is True
    assert sorted(body["tags_deleted"]) == ["ai_vision", "mfg_smart"]

    itc = list(runtime.crm.interactions.values())[0]
    assert itc.reversed is True
    assert runtime.crm.tag_links == {}
    assert len(runtime.crm.ops("revoke_interaction")) == 1
    assert len(runtime.crm.ops("delete_tag_link")) == 2


def test_revoke_keeps_tag_shared_with_other_course(client, seed):
    first = seed(course_no="ACAD-2026-007", track_tags=("mfg_smart",), interest_tags=())
    second = seed(course_no="ACAD-2026-009", name="产线诊断", track_tags=("mfg_smart",), interest_tags=())
    client.post("/api/academy/records/%s/complete" % first["record"])
    client.post("/api/academy/records/%s/complete" % second["record"])

    res = client.post("/api/academy/records/%s/revoke" % first["record"])
    assert res.json()["tags_detached"] == ["mfg_smart"]
    link = list(runtime.crm.tag_links.values())[0]
    assert link.source_course_nos == ["ACAD-2026-009"], "另一门课仍在使用，标签不能删"


def test_complete_is_idempotent(client, seed):
    ids = seed()
    first = client.post("/api/academy/records/%s/complete" % ids["record"]).json()
    second = client.post("/api/academy/records/%s/complete" % ids["record"])
    assert second.status_code == 200
    assert second.json()["status"] == "already_synced"
    assert second.json()["interaction_id"] == first["interaction_id"]
    assert len(runtime.crm.interactions) == 1


def test_resume_after_local_commit_failure(client, seed, db):
    """CRM 已写、本地 profile_synced_at 未落（模拟提交失败）→ 重放不重复写互动记录。"""
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    rec = db.get(LearningRecord, ids["record"])
    rec.profile_synced_at = None          # 模拟本地提交丢失
    db.commit()
    before = len(runtime.crm.interactions)
    res = client.post("/api/academy/records/%s/complete" % ids["record"])
    assert res.status_code == 200
    assert len(runtime.crm.interactions) == before, "不能写出第二条互动记录"
    assert res.json()["interaction_id"].startswith("itc_")


def test_profile_synced_at_backfilled(client, seed):
    ids = seed()
    assert client.get("/api/academy/records/%s" % ids["record"]).json()["profile_synced_at"] is None
    client.post("/api/academy/records/%s/complete" % ids["record"])
    body = client.get("/api/academy/records/%s" % ids["record"]).json()
    assert body["profile_synced_at"] is not None
    assert body["crm_interaction_id"].startswith("itc_")


def test_complete_after_revoke_rejected(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    client.post("/api/academy/records/%s/revoke" % ids["record"])
    res = client.post("/api/academy/records/%s/complete" % ids["record"])
    assert res.status_code == 409


def test_revoke_without_sync_is_noop(client, seed):
    ids = seed()
    res = client.post("/api/academy/records/%s/revoke" % ids["record"])
    assert res.status_code == 200
    assert res.json()["revoked"] is False
    assert runtime.crm.calls == []


def test_revoke_twice_no_extra_calls(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    client.post("/api/academy/records/%s/revoke" % ids["record"])
    before = len(runtime.crm.calls)
    client.post("/api/academy/records/%s/revoke" % ids["record"])
    assert len(runtime.crm.calls) == before


def test_missing_checkin_rejected(client, seed):
    ids = seed(checkin_at=None)
    res = client.post("/api/academy/records/%s/complete" % ids["record"])
    assert res.status_code == 409
    assert runtime.crm.interactions == {}


def test_unknown_record_404(client):
    assert client.post("/api/academy/records/nope/complete").status_code == 404


def test_local_tag_rows_mirror_crm(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    with SessionLocal() as s:
        rows = s.query(SyncedTagLink).filter(SyncedTagLink.deleted_at.is_(None)).all()
        assert len(rows) == 2
        assert all(r.source_course_nos == ["ACAD-2026-007"] for r in rows)
    client.post("/api/academy/records/%s/revoke" % ids["record"])
    with SessionLocal() as s:
        rows = s.query(SyncedTagLink).filter(SyncedTagLink.deleted_at.is_(None)).all()
        assert rows == []


def test_crm_state_endpoint(client, seed):
    ids = seed()
    client.post("/api/academy/records/%s/complete" % ids["record"])
    body = client.get("/api/academy/crm/state").json()
    assert len(body["interactions"]) == 1
    assert len(body["tag_links"]) == 2
    assert [c["op"] for c in body["calls"]].count("create_tag_link") == 2


def test_service_layer_direct_call(seed):
    ids = seed()
    with SessionLocal() as s:
        out = LearningProfileSync(s, runtime.crm).complete(ids["record"])
    assert out["status"] == "completed"
    assert len(runtime.crm.tag_links) == 2
