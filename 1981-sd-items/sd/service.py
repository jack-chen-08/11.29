"""业务服务层：状态流转与代录。

小程序端（S3-MINI）不直连 HTTP，改为调用本模块的 create_from_member()；
这样会员端的入参校验与员工端共用同一套，不会出现两套写入口径。
"""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy.orm import Session

from .errors import NotFound
from .models import SdItem
from .schemas import ContactRef, ItemCreate, ItemPatch, MemberPayload
from .state_machine import ItemAction, ItemStatus, next_status


def get_item(db: Session, item_id: str) -> SdItem:
    row = db.get(SdItem, item_id)
    if row is None or row.deleted_at is not None:
        raise NotFound(item_id)
    return row


def create_item(db: Session, payload: ItemCreate, actor: str, org_id: str, site_id: str) -> SdItem:
    row = SdItem(
        **payload.model_dump(),
        status=ItemStatus.draft.value,
        published_by_type="staff",
        source_channel="staff",
        created_by=actor,
        org_id=org_id,
        site_id=site_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def create_from_member(db: Session, contact: ContactRef, payload: MemberPayload) -> SdItem:
    """会员在小程序里发布：落库即为草稿，发布人类型记为 member。

    工单要求：published_by_type=member 且 status=draft —— 会员提交不直接进审核，
    需员工（或自动规则）确认后再 submit。
    """
    row = SdItem(
        **payload.model_dump(),
        status=ItemStatus.draft.value,
        published_by_type="member",
        source_channel="member_miniapp",
        publisher_company_id=contact.company_id,
        publisher_contact_id=contact.contact_id,
        created_by=contact.contact_id,
        org_id=contact.org_id,
        site_id=contact.site_id,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def patch_item(db: Session, item_id: str, patch: ItemPatch, actor: str) -> SdItem:
    row = get_item(db, item_id)
    # 只有草稿与待审核可编辑；已公示的改动必须走下架/重发，避免公示内容被静默篡改
    if row.status not in (ItemStatus.draft.value, ItemStatus.pending_review.value):
        from .errors import InvalidTransition

        raise InvalidTransition(row.status, "patch")
    for field, value in patch.model_dump(exclude_unset=True).items():
        setattr(row, field, value)
    row.created_by = row.created_by or actor
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def transition(db: Session, item_id: str, action: ItemAction, actor: str, reason: str | None = None) -> SdItem:
    row = get_item(db, item_id)
    target = next_status(row.status, action.value)
    if action in (ItemAction.close, ItemAction.expire):
        if not reason or not reason.strip():
            from .errors import InvalidTransition

            raise InvalidTransition(row.status, "close_without_reason")
        row.closed_reason = reason.strip()
        row.closed_at = datetime.now(timezone.utc)
    row.status = target.value
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def set_connecting(db: Session, item_id: str) -> SdItem:
    """由「生成商机」事件调用。"""
    return transition(db, item_id, ItemAction.mark_connecting, actor="system:event")


def set_deal(db: Session, item_id: str) -> SdItem:
    """由「商机成交结项」事件调用。"""
    return transition(db, item_id, ItemAction.mark_deal, actor="system:event")
