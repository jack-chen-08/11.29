"""LearningProfileSync：learning record 变 completed 后写入 CRM 会员档案。

三个动作，对应工单三段要求：
1. complete()  —— 写互动记录 + 按课程标签写行为标签 + 回填 profile_synced_at；
2. revoke()    —— 签到撤销：撤互动记录，撤只由该课程产生的标签；
3. 个性化关闭 —— 仍写互动记录，但不写标签（在 complete() 内按开关分支）。
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .crm_mock import CrmMock
from .models import AcademySession, Course, LearningRecord, MemberContact, SyncedTagLink

VALID_DAYS = 365


class SyncError(Exception):
    """前置条件不满足（记录不存在、未签到、状态不符）。"""


class LearningProfileSync:
    def __init__(self, db: Session, crm: CrmMock) -> None:
        self.db = db
        self.crm = crm

    # ---------- 内部 ----------
    def _load(self, record_id: str) -> tuple[LearningRecord, AcademySession, Course, MemberContact]:
        rec = self.db.get(LearningRecord, record_id)
        if rec is None or rec.deleted_at is not None:
            raise SyncError("学习记录不存在")
        session = self.db.get(AcademySession, rec.session_id)
        if session is None:
            raise SyncError("期次不存在")
        course = self.db.get(Course, session.course_id)
        if course is None or course.deleted_at is not None:
            raise SyncError("课程不存在")
        member = self.db.get(MemberContact, rec.contact_id)
        if member is None:
            raise SyncError("会员联系人不存在")
        return rec, session, course, member

    def _write_tag(
        self,
        target_type: str,
        target_id: str,
        tag_code: str,
        tag_kind: str,
        evidence: str,
        valid_until,
        course_no: str,
        record_id: str | None = None,
    ) -> str:
        link, action = self.crm.upsert_tag_link(
            target_type=target_type,
            target_id=target_id,
            tag_code=tag_code,
            tag_kind=tag_kind,
            evidence=evidence,
            valid_until=valid_until,
            course_no=course_no,
        )
        local = self.db.scalar(
            select(SyncedTagLink).where(
                SyncedTagLink.crm_tag_link_id == link.id, SyncedTagLink.deleted_at.is_(None)
            )
        )
        if local is None:
            local = SyncedTagLink(
                crm_tag_link_id=link.id,
                target_type=target_type,
                target_id=target_id,
                tag_code=tag_code,
                tag_kind=tag_kind,
                valid_until=link.valid_until,
                source_course_nos=list(link.source_course_nos),
                record_id=record_id,
            )
            self.db.add(local)
        else:
            local.valid_until = link.valid_until
            local.source_course_nos = list(link.source_course_nos)
        return action

    # ---------- 对外 ----------
    def complete(self, record_id: str) -> dict:
        rec, session, course, member = self._load(record_id)
        if rec.status == "revoked":
            raise SyncError("记录已撤销，不能再次写入档案")
        if rec.profile_synced_at is not None:
            return {"record_id": rec.id, "status": "already_synced", "interaction_id": rec.crm_interaction_id}

        occurred_at = rec.checkin_at or session.checkin_at
        if occurred_at is None:
            raise SyncError("缺少签到时间，无法确定互动发生时间")

        summary = "参加学院课程：%s（%s）" % (course.name, session.period)
        # 断点续传：CRM 已写成功但本地提交失败时，重放沿用原互动记录，避免档案里出现两条
        itc = None
        if rec.crm_interaction_id and rec.crm_interaction_id in self.crm.interactions:
            itc = self.crm.interactions[rec.crm_interaction_id]
        if itc is None:
            itc = self.crm.create_interaction(
            company_id=rec.member_company_id,
            contact_id=rec.contact_id,
            occurred_at=occurred_at,
            summary=summary,
                related_object={"type": "academy_session", "id": session.id, "course_no": course.course_no},
            )
        rec.crm_interaction_id = itc.id
        rec.status = "completed"
        rec.completed_at = rec.completed_at or datetime.now(timezone.utc)

        evidence = "完成课程 %s" % course.course_no
        valid_until = (occurred_at + timedelta(days=VALID_DAYS)).date()
        created, extended = [], []
        # 关闭个性化推荐：只写互动记录，不写行为标签
        if member.personalization_enabled:
            for code in course.track_tags or []:
                action = self._write_tag("company", rec.member_company_id, code, "track",
                                         evidence, valid_until, course.course_no, rec.id)
                (created if action == "created" else extended).append(code)
            for code in course.interest_tags or []:
                action = self._write_tag("contact", rec.contact_id, code, "interest",
                                         evidence, valid_until, course.course_no, rec.id)
                (created if action == "created" else extended).append(code)

        rec.profile_synced_at = datetime.now(timezone.utc)
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        return {
            "record_id": rec.id,
            "status": rec.status,
            "interaction_id": itc.id,
            "tags_created": created,
            "tags_extended": extended,
            "tags_skipped": not member.personalization_enabled,
            "profile_synced_at": rec.profile_synced_at.isoformat(),
        }

    def revoke(self, record_id: str) -> dict:
        rec, _session, course, _member = self._load(record_id)
        if rec.status == "revoked":
            return {"record_id": rec.id, "status": "already_revoked", "revoked": False}
        if rec.crm_interaction_id is None:
            return {"record_id": rec.id, "status": "not_synced", "revoked": False}

        self.crm.revoke_interaction(rec.crm_interaction_id)

        rows = self.db.scalars(
            select(SyncedTagLink).where(SyncedTagLink.deleted_at.is_(None))
        ).all()
        deleted, detached = [], []
        for row in rows:
            if course.course_no not in (row.source_course_nos or []):
                continue
            action = self.crm.remove_course_from_tag_link(row.crm_tag_link_id, course.course_no)
            live = self.crm.tag_links.get(row.crm_tag_link_id)
            row.source_course_nos = list(live.source_course_nos) if live else []
            if action == "deleted":
                row.deleted_at = datetime.now(timezone.utc)
                deleted.append(row.tag_code)
            else:
                detached.append(row.tag_code)
            self.db.add(row)

        rec.status = "revoked"
        rec.profile_synced_at = None
        self.db.add(rec)
        self.db.commit()
        return {
            "record_id": rec.id,
            "status": rec.status,
            "revoked": True,
            "interaction_id": rec.crm_interaction_id,
            "tags_deleted": deleted,
            "tags_detached": detached,
        }
