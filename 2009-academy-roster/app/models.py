"""数据模型。

平台统一约定：业务表统一含 id(UUID)、org_id、site_id、created_at、created_by、
updated_at、deleted_at（软删除）；金额以「分」存整数（本单无金额字段）。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from .db import Base


class OrgScopedMixin:
    """业务表统一主键与审计列。"""

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    org_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    site_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )


# 报名状态常量（与活动模块报名状态一一对应）
ENROLL_REGISTERED = "registered"       # 有效报名
ENROLL_WAITLIST = "waitlist"           # 候补
ENROLL_PENDING_REVIEW = "pending_review"  # 待审核
ENROLL_CANCELLED = "cancelled"         # 已取消（不计入有效报名）

ALL_ENROLL_STATUSES = (
    ENROLL_REGISTERED,
    ENROLL_WAITLIST,
    ENROLL_PENDING_REVIEW,
    ENROLL_CANCELLED,
)


class AcadSession(OrgScopedMixin, Base):
    """课期。"""

    __tablename__ = "acad_session"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    starts_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    ends_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    __table_args__ = (Index("ix_acad_session_org", "org_id", "site_id"),)


class CrmMember(OrgScopedMixin, Base):
    """会员主档（来自 S2-CRM，本单只读引用）。"""

    __tablename__ = "crm_member"

    name: Mapped[str] = mapped_column(String(100), nullable=False)
    company_short_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    member_level: Mapped[str | None] = mapped_column(String(50), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True)
    # 负责会员经理（S2-IAM 的 user id），数据范围过滤的依据
    owner_manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    __table_args__ = (Index("ix_crm_member_org", "org_id", "site_id"),)


class AcadEnrollment(OrgScopedMixin, Base):
    """课期报名记录。

    member_id 为空表示非会员报名：此时姓名与企业名取报名时自填值。
    """

    __tablename__ = "acad_enrollment"

    session_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True),
        ForeignKey("acad_session.id", ondelete="CASCADE"),
        nullable=False,
    )
    member_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("crm_member.id", ondelete="SET NULL"), nullable=True
    )

    # 报名时留存的姓名/企业与手机号（会员也保留快照，避免主档变更影响历史）
    applicant_name: Mapped[str] = mapped_column(String(100), nullable=False)
    applicant_company: Mapped[str | None] = mapped_column(String(120), nullable=True)
    applicant_phone: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # 报名来源（小程序 / 后台代报 / 渠道推送等）
    source: Mapped[str] = mapped_column(String(40), nullable=False)
    # 本地报名状态
    enroll_status: Mapped[str] = mapped_column(String(32), nullable=False)
    # 活动模块侧报名记录 id，用于批量校准
    external_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    # 最近一次与活动模块校准后确认的状态
    last_synced_state: Mapped[str | None] = mapped_column(String(32), nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    signed_in_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    learning_status: Mapped[str | None] = mapped_column(String(40), nullable=True)
    benefit_deducted: Mapped[bool] = mapped_column(
        Boolean, nullable=False, server_default="false"
    )
    # 负责会员经理；非会员报名沿用承接人的 id，保证数据范围可过滤
    owner_manager_id: Mapped[uuid.UUID | None] = mapped_column(
        UUID(as_uuid=True), nullable=True
    )

    __table_args__ = (
        Index("ix_acad_enrollment_session", "org_id", "session_id", "deleted_at"),
        Index("ix_acad_enrollment_owner", "org_id", "owner_manager_id"),
        UniqueConstraint(
            "org_id", "session_id", "external_id", name="uq_acad_enrollment_external"
        ),
    )


class AcadAuditLog(OrgScopedMixin, Base):
    """审计日志落地表（S2-AUDIT 的本地实现）。

    生产环境对接 S2-AUDIT 服务时，写入口径与字段保持一致即可平移。
    """

    __tablename__ = "acad_audit_log"

    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    actor_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_type: Mapped[str] = mapped_column(String(60), nullable=False)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), nullable=True)
    detail: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    request_ip: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)

    __table_args__ = (
        Index("ix_acad_audit_org_action", "org_id", "action", "created_at"),
        Index("ix_acad_audit_target", "target_type", "target_id"),
    )
