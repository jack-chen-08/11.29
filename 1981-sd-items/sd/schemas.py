"""请求/响应模型。"""
from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class ItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    kind: Literal["demand", "supply"]
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    demand_type: str | None = None
    industry: str | None = None
    tags: list[str] = Field(default_factory=list)
    publisher_company_id: str | None = None
    publisher_contact_id: str | None = None
    valid_until: date | None = None
    budget_cents: int | None = Field(default=None, ge=0)


class ItemPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    demand_type: str | None = None
    industry: str | None = None
    tags: list[str] | None = None
    valid_until: date | None = None
    budget_cents: int | None = Field(default=None, ge=0)

    @model_validator(mode="after")
    def _at_least_one(self) -> "ItemPatch":
        if not self.model_fields_set:
            raise ValueError("至少要改一个字段")
        return self


class CloseRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _not_blank(self) -> "CloseRequest":
        if not self.reason.strip():
            raise ValueError("关闭原因不能为空白")
        return self


class MemberPayload(BaseModel):
    """小程序（S3-MINI）提交给服务函数的载荷。"""

    model_config = ConfigDict(extra="forbid")

    kind: Literal["demand", "supply"]
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None
    demand_type: str | None = None
    industry: str | None = None
    tags: list[str] = Field(default_factory=list)
    valid_until: date | None = None


class ContactRef(BaseModel):
    """create_from_member 的 contact 参数（S2-CRM 联系人）。"""

    model_config = ConfigDict(extra="forbid")

    contact_id: str
    company_id: str
    org_id: str = "org_demo"
    site_id: str = "site_demo"
