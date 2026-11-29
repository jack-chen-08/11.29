"""学院侧表结构。CRM 侧（互动记录、标签）本单不落库，走 CRM 接口（mock 先行）。"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Boolean, Date, DateTime, Integer, String, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class Course(Base):
    """课程：挂两类标签 —— 赛道（写给企业）与兴趣话题（写给联系人）。"""

    __tablename__ = "academy_course"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)
    course_no: Mapped[str] = mapped_column(String(32), unique=True)   # 如 ACAD-2026-007
    name: Mapped[str] = mapped_column(String(120))
    track_tags: Mapped[list] = mapped_column(JSON, default=list)        # 赛道标签 code
    interest_tags: Mapped[list] = mapped_column(JSON, default=list)     # 兴趣话题标签 code
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class AcademySession(Base):
    """期次：一门课开若干期，签到时间落在期次上。"""

    __tablename__ = "academy_session"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)
    course_id: Mapped[str] = mapped_column(String(36), index=True)
    period: Mapped[str] = mapped_column(String(64))                     # 如「2026 冬季一期」
    checkin_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class LearningRecord(Base):
    """学习记录：本单只处理 completed → 写入档案，撤销时回退。"""

    __tablename__ = "academy_learning_record"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)
    session_id: Mapped[str] = mapped_column(String(36), index=True)
    member_company_id: Mapped[str] = mapped_column(String(36), index=True)
    contact_id: Mapped[str] = mapped_column(String(36), index=True)
    status: Mapped[str] = mapped_column(String(16), default="registered", index=True)  # registered|completed|revoked
    checkin_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    profile_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    crm_interaction_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class MemberContact(Base):
    """会员联系人（S2-CRM 的只读投影，本单只关心个性化开关与企业归属）。"""

    __tablename__ = "academy_member_contact"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)
    company_id: Mapped[str] = mapped_column(String(36), index=True)
    name: Mapped[str] = mapped_column(String(64))
    personalization_enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class SyncedTagLink(Base):
    """本地留痕：把写进 CRM 的 tag_link 记下来，撤销时据此回退（CRM 侧是权威副本）。"""

    __tablename__ = "academy_synced_tag_link"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)
    crm_tag_link_id: Mapped[str] = mapped_column(String(64), index=True)
    target_type: Mapped[str] = mapped_column(String(16))     # company | contact
    target_id: Mapped[str] = mapped_column(String(36), index=True)
    tag_code: Mapped[str] = mapped_column(String(64), index=True)
    tag_kind: Mapped[str] = mapped_column(String(16))        # track | interest
    valid_until: Mapped[date] = mapped_column(Date)
    source_course_nos: Mapped[list] = mapped_column(JSON, default=list)
    record_id: Mapped[str | None] = mapped_column(String(36), index=True, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
