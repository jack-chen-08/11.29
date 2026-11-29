"""HTTP 接口层（S3-MATCH-002）。

错误码约定：
- 409 非法状态流转（编码 invalid_transition，附 current_status / action）
- 422 入参不合法（含「关闭未填原因」）
- 403 角色无权限（前台会员账号调编辑接口）
- 404 条目不存在或已软删除
"""
from __future__ import annotations

import os
from datetime import date

from fastapi import APIRouter, Depends, Header, Query, Response, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .db import get_session
from .errors import Forbidden, InvalidTransition, NotFound
from .models import SdItem
from .permissions import can_read, parse_roles, require_editor
from .schemas import CloseRequest, ContactRef, ItemCreate, ItemPatch, MemberPayload
from .service import create_from_member, create_item, get_item, patch_item, transition
from .state_machine import ItemAction, allowed_actions

router = APIRouter(prefix="/api/sd", tags=["sd-items"])

#: 事件入口令牌：商机服务与定时任务持有，普通编辑角色不能推进 connecting / deal
INTERNAL_EVENT_TOKEN = os.environ.get("INTERNAL_EVENT_TOKEN", "")


def require_internal(x_internal_token: str | None = Header(default=None, alias="X-Internal-Token")) -> None:
    if not INTERNAL_EVENT_TOKEN or x_internal_token != INTERNAL_EVENT_TOKEN:
        raise Forbidden("事件入口需内部令牌（X-Internal-Token）")


def ctx(
    x_roles: str | None = Header(default=None, alias="X-Roles"),
    x_actor_id: str | None = Header(default=None, alias="X-Actor-Id"),
    x_company_id: str | None = Header(default=None, alias="X-Company-Id"),
    x_org_id: str = Header(default="org_demo", alias="X-Org-Id"),
    x_site_id: str = Header(default="site_demo", alias="X-Site-Id"),
) -> dict:
    return {
        "roles": parse_roles(x_roles),
        "actor": x_actor_id or "anonymous",
        "company": x_company_id,
        "org_id": x_org_id,
        "site_id": x_site_id,
    }


def out(row: SdItem) -> dict:
    return {
        "id": row.id,
        "kind": row.kind,
        "title": row.title,
        "description": row.description,
        "demand_type": row.demand_type,
        "industry": row.industry,
        "tags": row.tags or [],
        "publisher_company_id": row.publisher_company_id,
        "publisher_contact_id": row.publisher_contact_id,
        "published_by_type": row.published_by_type,
        "source_channel": row.source_channel,
        "status": row.status,
        "valid_until": row.valid_until.isoformat() if row.valid_until else None,
        "budget_cents": row.budget_cents,
        "closed_reason": row.closed_reason,
        "allowed_actions": allowed_actions(row.status),
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "created_by": row.created_by,
    }


@router.post("/items", status_code=status.HTTP_201_CREATED)
def create(payload: ItemCreate, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    actor = require_editor(c["roles"])
    row = create_item(db, payload, actor=c["actor"], org_id=c["org_id"], site_id=c["site_id"])
    return out(row)


@router.post("/items/member", status_code=status.HTTP_201_CREATED)
def create_member(payload: MemberPayload, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    """小程序入参落到服务函数（S3-MINI 亦可不走 HTTP 直调 create_from_member）。"""
    if not c["company"]:
        raise Forbidden("缺少 X-Company-Id：会员身份不完整")
    contact = ContactRef(
        contact_id=c["actor"],
        company_id=c["company"],
        org_id=c["org_id"],
        site_id=c["site_id"],
    )
    row = create_from_member(db, contact, payload)
    return out(row)


@router.get("/items")
def list_items(
    kind: str | None = None,
    item_status: str | None = Query(default=None, alias="status"),
    demand_type: str | None = None,
    industry: str | None = None,
    publisher_company_id: str | None = None,
    valid_from: date | None = None,
    valid_to: date | None = None,
    q: str | None = None,
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    c: dict = Depends(ctx),
    db: Session = Depends(get_session),
):
    stmt = select(SdItem).where(SdItem.deleted_at.is_(None))
    # 租户隔离：只返回本 org 的条目
    stmt = stmt.where(SdItem.org_id == c["org_id"])
    # 会员只看自己企业的条目
    if c["company"] and not (c["roles"] - {"member_frontend"}):
        stmt = stmt.where(SdItem.publisher_company_id == c["company"])
    if kind:
        stmt = stmt.where(SdItem.kind == kind)
    if item_status:
        stmt = stmt.where(SdItem.status == item_status)
    if demand_type:
        stmt = stmt.where(SdItem.demand_type == demand_type)
    if industry:
        stmt = stmt.where(SdItem.industry == industry)
    if publisher_company_id:
        stmt = stmt.where(SdItem.publisher_company_id == publisher_company_id)
    if valid_from:
        stmt = stmt.where(SdItem.valid_until >= valid_from)
    if valid_to:
        stmt = stmt.where(SdItem.valid_until <= valid_to)
    if q:
        like = "%" + q.strip() + "%"
        stmt = stmt.where(SdItem.title.like(like) | SdItem.description.like(like))

    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(SdItem.created_at.desc(), SdItem.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    return {
        "items": [out(r) for r in rows if can_read(c["roles"], c["company"], r.publisher_company_id)],
        "total": total,
        "page": page,
        "size": size,
    }


@router.get("/items/{item_id}")
def detail(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    row = get_item(db, item_id)
    if not can_read(c["roles"], c["company"], row.publisher_company_id):
        raise Forbidden("无权查看该条目")
    return out(row)


@router.patch("/items/{item_id}")
def patch(item_id: str, payload: ItemPatch, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    require_editor(c["roles"])
    return out(patch_item(db, item_id, payload, actor=c["actor"]))


def _act(item_id: str, action: ItemAction, c: dict, db: Session, reason: str | None = None):
    require_editor(c["roles"])
    return out(transition(db, item_id, action, actor=c["actor"], reason=reason))


@router.post("/items/{item_id}/submit")
def submit(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    return _act(item_id, ItemAction.submit, c, db)


@router.post("/items/{item_id}/withdraw")
def withdraw(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    return _act(item_id, ItemAction.withdraw, c, db)


@router.post("/items/{item_id}/publish")
def publish(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    return _act(item_id, ItemAction.publish, c, db)


@router.post("/items/{item_id}/reject")
def reject(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    """审核驳回：pending_review -> draft，退回发起人补材料。"""
    return _act(item_id, ItemAction.reject, c, db)


@router.post("/items/{item_id}/expire")
def expire(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    """到期自动关闭：published -> closed，由定时任务调用（closed_reason 记 expired）。"""
    return _act(item_id, ItemAction.expire, c, db, reason="有效期已过，系统自动关闭")


@router.post("/items/{item_id}/close")
def close(
    item_id: str,
    payload: CloseRequest,
    c: dict = Depends(ctx),
    db: Session = Depends(get_session),
):
    return _act(item_id, ItemAction.close, c, db, reason=payload.reason)


@router.post("/items/{item_id}/connecting")
def connecting(
    item_id: str,
    _: None = Depends(require_internal),
    db: Session = Depends(get_session),
):
    """事件驱动入口：生成商机时由 S3-MATCH 内部调用，凭 X-Internal-Token。"""
    return out(transition(db, item_id, ItemAction.mark_connecting, actor="system:match"))


@router.post("/items/{item_id}/deal")
def deal(
    item_id: str,
    _: None = Depends(require_internal),
    db: Session = Depends(get_session),
):
    """事件驱动入口：商机成交结项时调用，凭 X-Internal-Token。"""
    return out(transition(db, item_id, ItemAction.mark_deal, actor="system:match"))


@router.delete("/items/{item_id}", status_code=204)
def soft_delete(item_id: str, c: dict = Depends(ctx), db: Session = Depends(get_session)):
    from datetime import datetime, timezone

    require_editor(c["roles"])
    row = get_item(db, item_id)
    if row.status not in ("draft", "pending_review"):
        raise InvalidTransition(row.status, "delete")
    row.deleted_at = datetime.now(timezone.utc)
    db.add(row)
    db.commit()
    return Response(status_code=204)
