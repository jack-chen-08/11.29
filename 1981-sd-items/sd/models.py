"""供需条目表。业务表统一字段见工单《统一技术约定》。"""
from __future__ import annotations

import uuid
from datetime import date, datetime

from sqlalchemy import JSON, Date, DateTime, Integer, String, Text, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def _uuid() -> str:
    return str(uuid.uuid4())


class Base(DeclarativeBase):
    pass


class SdItem(Base):
    __tablename__ = "sd_item"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    org_id: Mapped[str] = mapped_column(String(64), default="org_demo", index=True)
    site_id: Mapped[str] = mapped_column(String(64), default="site_demo", index=True)

    kind: Mapped[str] = mapped_column(String(16), index=True)          # demand | supply
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    demand_type: Mapped[str | None] = mapped_column(String(64), index=True)
    industry: Mapped[str | None] = mapped_column(String(64), index=True)
    tags: Mapped[list] = mapped_column(JSON, default=list)

    publisher_company_id: Mapped[str | None] = mapped_column(String(36), index=True)
    publisher_contact_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    published_by_type: Mapped[str] = mapped_column(String(16), default="staff")  # staff | member
    source_channel: Mapped[str] = mapped_column(String(16), default="staff")

    status: Mapped[str] = mapped_column(String(24), default="draft", index=True)
    valid_until: Mapped[date | None] = mapped_column(Date, nullable=True)
    budget_cents: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 金额以「分」存

    closed_reason: Mapped[str | None] = mapped_column(String(200), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    created_by: Mapped[str | None] = mapped_column(String(64), nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
