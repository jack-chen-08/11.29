"""接口出入参模型。"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class RosterRow(BaseModel):
    enrollment_id: uuid.UUID
    name: str
    company_short: str
    is_member: bool
    member_badge: str | None = Field(
        default=None, description="非会员时返回「非会员」标记"
    )
    member_level: str | None = None
    source: str
    enroll_status: str
    signed_in_at: datetime | None = None
    learning_status: str | None = None
    benefit_deducted: bool
    owner_manager_name: str | None = None
    mobile_tail: str | None = Field(
        default=None, description="手机号后 4 位；无手机号时为空"
    )


class RosterResponse(BaseModel):
    session_id: uuid.UUID
    items: list[RosterRow]
    total: int
    page: int
    page_size: int
    synced_at: datetime | None = Field(
        default=None, description="本次打开名单时与活动模块批量校准的时间"
    )
    scoped_to_own_members: bool


class RosterSummary(BaseModel):
    session_id: uuid.UUID
    registered_count: int = Field(description="有效报名数")
    waitlist_count: int = Field(description="候补数")
    pending_review_count: int = Field(description="待审核数")
    signed_in_count: int = Field(description="有效报名中已签到数")
    attendance_rate: float = Field(description="签到数 ÷ 有效报名数，百分比保留 1 位小数")
    non_member_count: int = Field(description="有效报名中非会员数")
    scoped_to_own_members: bool


class RevealMobileResponse(BaseModel):
    enrollment_id: uuid.UUID
    name: str
    mobile: str
    audit_log_id: uuid.UUID
    revealed_at: datetime
