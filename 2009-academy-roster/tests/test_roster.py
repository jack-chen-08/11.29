"""三条验收标准的用例 + 关键边界。

AC1 会员经理数据范围；AC2 查看手机号明文写审计日志；AC3 出勤率 10 报名 7 签到 = 70.0。
"""
from __future__ import annotations

import pytest
from conftest import (
    ADMIN_ID,
    MANAGER_A_ID,
    MANAGER_B_ID,
    OPERATOR_ID,
    ORG_ID,
    OTHER_ORG_ID,
)
from sqlalchemy import func, select

from app.db import SessionLocal
from app.models import AcadAuditLog, AcadEnrollment

ROSTER = "/api/admin/academy/sessions/{sid}/roster"
SUMMARY = "/api/admin/academy/sessions/{sid}/roster/summary"
REVEAL = "/api/admin/academy/sessions/{sid}/roster/{eid}/reveal-mobile"


def _audit_count() -> int:
    db = SessionLocal()
    try:
        return db.scalar(select(func.count()).select_from(AcadAuditLog)) or 0
    finally:
        db.close()


# ---------------------------------------------------------------- AC1 数据范围


def test_ac1_member_manager_sees_only_own_members(client, seeded, headers, activity):
    """AC1：会员经理请求时只返回本人负责会员的行。"""
    resp = client.get(
        ROSTER.format(sid=seeded["session_id"]),
        headers=headers(MANAGER_A_ID, ["member_manager"], "王海"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["scoped_to_own_members"] is True
    assert body["total"] == 9  # 6 有效 + 1 非会员 + 2 候补
    assert len(body["items"]) == 9
    assert {item["owner_manager_name"] for item in body["items"]} == {"王海"}

    names = {item["name"] for item in body["items"]}
    # 李静名下的会员与非会员一个都不该出现
    assert "会员07" not in names
    assert "刘待审" not in names


def test_ac1_member_manager_summary_also_scoped(client, seeded, headers, activity):
    """数据范围对统计接口同样生效。"""
    resp = client.get(
        SUMMARY.format(sid=seeded["session_id"]),
        headers=headers(MANAGER_A_ID, ["member_manager"], "王海"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["scoped_to_own_members"] is True
    assert body["registered_count"] == 7  # 6 会员 + 1 非会员，均为王海承接
    assert body["waitlist_count"] == 2
    assert body["pending_review_count"] == 0


def test_admin_sees_all_rows(client, seeded, headers, activity):
    resp = client.get(
        ROSTER.format(sid=seeded["session_id"]),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["scoped_to_own_members"] is False
    assert body["total"] == 13
    assert {item["owner_manager_name"] for item in body["items"]} == {"王海", "李静"}


# ------------------------------------------------------------ AC2 审计日志留痕


def test_ac2_reveal_mobile_writes_audit_log(client, seeded, headers, activity):
    """AC2：调用 reveal-mobile 后审计日志新增一条查看手机号明文记录。"""
    assert _audit_count() == 0

    eid = seeded["enrollments"]["a_reg_0"]
    resp = client.post(
        REVEAL.format(sid=seeded["session_id"], eid=eid),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["mobile"] == "13800001001"  # 返回明文
    assert body["enrollment_id"] == eid

    assert _audit_count() == 1
    db = SessionLocal()
    try:
        log = db.scalar(select(AcadAuditLog))
        assert log is not None
        assert log.action == "academy.roster.mobile.reveal"
        assert log.target_type == "acad_enrollment"
        assert str(log.target_id) == eid
        assert str(log.actor_id) == ADMIN_ID
        assert log.detail["field"] == "applicant_phone"
        # 审计里不落明文手机号
        assert "13800001001" not in str(log.detail)
    finally:
        db.close()

    # 每次调用都新增一条
    client.post(
        REVEAL.format(sid=seeded["session_id"], eid=eid),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    assert _audit_count() == 2


def test_ac2_reveal_denied_without_permission(client, seeded, headers, activity):
    """没有手机号明文权限的角色被拒，且不产生审计记录。"""
    resp = client.post(
        REVEAL.format(sid=seeded["session_id"], eid=seeded["enrollments"]["a_reg_0"]),
        headers=headers(OPERATOR_ID, ["academy_operator"], "运营"),
    )
    assert resp.status_code == 403
    assert _audit_count() == 0


def test_reveal_without_phone_returns_404(client, seeded, headers, activity):
    db = SessionLocal()
    try:
        row = db.get(AcadEnrollment, seeded["enrollments"]["a_nonmember"])
        row.applicant_phone = None
        db.commit()
    finally:
        db.close()

    resp = client.post(
        REVEAL.format(sid=seeded["session_id"], eid=seeded["enrollments"]["a_nonmember"]),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    assert resp.status_code == 404
    assert _audit_count() == 0


# ------------------------------------------------------------- AC3 出勤率计算


def test_ac3_attendance_rate_is_70(client, seeded, headers, activity):
    """AC3：10 条有效报名、7 条签到时出勤率返回 70.0。"""
    resp = client.get(
        SUMMARY.format(sid=seeded["session_id"]),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()

    assert body["registered_count"] == 10
    assert body["signed_in_count"] == 7
    assert body["attendance_rate"] == 70.0
    # 保留 1 位小数：序列化后必须带 .0
    assert str(body["attendance_rate"]).endswith(".0")


def test_summary_breakdown(client, seeded, headers, activity):
    resp = client.get(
        SUMMARY.format(sid=seeded["session_id"]),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    body = resp.json()
    assert body["waitlist_count"] == 2
    assert body["pending_review_count"] == 1
    assert body["non_member_count"] == 1


def test_summary_empty_session_returns_zero(client, headers, activity):
    """无报名时出勤率为 0.0，不抛除零错误。"""
    from app.db import SessionLocal
    from app.models import AcadSession

    db = SessionLocal()
    try:
        row = AcadSession(org_id=ORG_ID, site_id="22222222-2222-2222-2222-222222222222", title="空课期")
        db.add(row)
        db.commit()
        sid = str(row.id)
    finally:
        db.close()

    resp = client.get(
        SUMMARY.format(sid=sid), headers=headers(ADMIN_ID, ["academy_admin"], "管理员")
    )
    assert resp.status_code == 200
    assert resp.json()["attendance_rate"] == 0.0


# ------------------------------------------------------------------ 行字段口径


def test_non_member_row_is_marked(client, seeded, headers, activity):
    resp = client.get(
        ROSTER.format(sid=seeded["session_id"]),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
        params={"is_member": "false"},
    )
    body = resp.json()
    # 非会员共 2 条：1 条有效报名 + 1 条待审核
    assert body["total"] == 2
    row = next(r for r in body["items"] if r["name"] == "张外部")
    assert row["is_member"] is False
    assert row["member_badge"] == "非会员"
    assert row["company_short"] == "外部科技（自填）"
    assert row["member_level"] is None
    assert all(r["member_badge"] == "非会员" for r in body["items"])


def test_mobile_only_tail_is_exposed(client, seeded, headers, activity):
    resp = client.get(
        ROSTER.format(sid=seeded["session_id"]),
        headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
    )
    for row in resp.json()["items"]:
        tail = row["mobile_tail"]
        if tail is not None:
            assert len(tail) == 4
            assert tail.isdigit()
    by_name = {r["name"]: r for r in resp.json()["items"]}
    assert by_name["会员01"]["mobile_tail"] == "1001"
    assert by_name["张外部"]["mobile_tail"] == "9009"


def test_filters_and_sort(client, seeded, headers, activity):
    h = headers(ADMIN_ID, ["academy_admin"], "管理员")
    sid = seeded["session_id"]

    signed = client.get(ROSTER.format(sid=sid), headers=h, params={"signed_in": "true"})
    assert signed.json()["total"] == 7

    waitlist = client.get(
        ROSTER.format(sid=sid), headers=h, params={"enroll_status": "waitlist"}
    )
    assert waitlist.json()["total"] == 2

    both = client.get(
        ROSTER.format(sid=sid),
        headers=h,
        params=[("enroll_status", "registered"), ("enroll_status", "waitlist")],
    )
    assert both.json()["total"] == 12

    asc = client.get(
        ROSTER.format(sid=sid),
        headers=h,
        params={"sort": "signed_in_at", "order": "asc", "signed_in": "true"},
    )
    times = [r["signed_in_at"] for r in asc.json()["items"]]
    assert times == sorted(times)
    # 未签到行排在已签到之后（nulls last）
    desc = client.get(
        ROSTER.format(sid=sid), headers=h, params={"sort": "signed_in_at", "order": "desc"}
    )
    tail = desc.json()["items"][-1]
    assert tail["signed_in_at"] is None


def test_cross_org_session_is_404(client, seeded, headers, activity):
    h = headers(ADMIN_ID, ["academy_admin"], "管理员")
    h["X-Principal-Org"] = OTHER_ORG_ID
    resp = client.get(ROSTER.format(sid=seeded["session_id"]), headers=h)
    assert resp.status_code == 404


# ------------------------------------------------------- 活动模块批量状态校准


def test_activity_batch_sync_updates_status(client, seeded, headers, activity):
    """打开名单时用活动模块批量接口校准；校准结果覆盖本地状态。"""
    activity.set_overrides({"ext-a_reg_0": "waitlist"})
    h = headers(ADMIN_ID, ["academy_admin"], "管理员")
    sid = seeded["session_id"]

    resp = client.get(ROSTER.format(sid=sid), headers=h)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["synced_at"] is not None

    # 批量接口被调用，且一次性带了全部外部 id
    assert len(activity.calls) == 1
    assert "ext-a_reg_0" in activity.calls[0]["external_ids"]
    assert str(activity.calls[0]["session_id"]) == sid

    by_key = {r["enrollment_id"]: r for r in body["items"]}
    target = by_key[seeded["enrollments"]["a_reg_0"]]
    assert target["enroll_status"] == "waitlist"

    # 状态变更后统计同步变化：有效报名 10 -> 9
    summary = client.get(SUMMARY.format(sid=sid), headers=h).json()
    assert summary["registered_count"] == 9
    assert summary["waitlist_count"] == 3


def test_activity_failure_degrades_to_local(client, seeded, headers, monkeypatch):
    """活动模块抖动时降级用本地状态，名单仍可打开。"""
    from app.activity import get_activity_client

    class Broken:
        def fetch_batch_states(self, org_id, session_id, external_ids):
            raise RuntimeError("活动模块超时")

    app_override = Broken()
    from app.main import app

    app.dependency_overrides[get_activity_client] = lambda: app_override
    try:
        resp = client.get(
            ROSTER.format(sid=seeded["session_id"]),
            headers=headers(ADMIN_ID, ["academy_admin"], "管理员"),
        )
    finally:
        app.dependency_overrides.pop(get_activity_client, None)

    assert resp.status_code == 200
    assert resp.json()["total"] == 13
    assert resp.json()["synced_at"] is None
