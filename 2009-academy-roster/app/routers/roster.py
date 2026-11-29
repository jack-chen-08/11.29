"""学院课期报名名单与出勤统计接口。

三个端点：
  GET  /api/admin/academy/sessions/{sid}/roster            名单（筛选/排序/分页）
  GET  /api/admin/academy/sessions/{sid}/roster/summary     出勤统计
  POST /api/admin/academy/sessions/{sid}/roster/{eid}/reveal-mobile  查看手机号明文

数据范围：会员经理只看到本人负责会员的行；管理员/运营看全量。
名单每次打开都会用活动模块批量接口校准报名状态，校准失败降级为本地数据，不阻断名单。
"""
from __future__ import annotations

import logging
import uuid
from datetime import datetime, timezone
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from ..activity import ActivityClient, get_activity_client
from ..audit import ACTION_REVEAL_MOBILE, write_audit
from ..db import get_session
from ..models import AcadEnrollment, AcadSession, CrmMember
from ..schemas import RevealMobileResponse, RosterResponse, RosterRow, RosterSummary
from ..security import (
    PERM_ROSTER_MOBILE_READ,
    PERM_ROSTER_READ,
    CurrentPrincipal,
    Principal,
    require,
    resolve_display_names,
)

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/admin/academy/sessions/{session_id}/roster",
    tags=["学院-课期名单"],
)

SessionDep = Annotated[Session, Depends(get_session)]
ActivityDep = Annotated[ActivityClient, Depends(get_activity_client)]


def _get_session_or_404(db: Session, principal: Principal, session_id: uuid.UUID) -> AcadSession:
    row = db.scalar(
        select(AcadSession).where(
            AcadSession.id == session_id,
            AcadSession.org_id == principal.org_id,
            AcadSession.deleted_at.is_(None),
        )
    )
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="课期不存在")
    if principal.site_id is not None and row.site_id is not None:
        if row.site_id != principal.site_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="课期不存在")
    return row


def _scoped_enrollment_query(
    principal: Principal, session_id: uuid.UUID
) -> Select[Any]:
    """数据范围过滤：组织 + 未删除 + 会员经理只看本人负责的行。"""
    stmt = select(AcadEnrollment).where(
        AcadEnrollment.org_id == principal.org_id,
        AcadEnrollment.session_id == session_id,
        AcadEnrollment.deleted_at.is_(None),
    )
    if principal.scoped_to_own_members:
        stmt = stmt.where(AcadEnrollment.owner_manager_id == principal.user_id)
    return stmt


def _sync_with_activity(
    db: Session,
    principal: Principal,
    session_id: uuid.UUID,
    client: ActivityClient,
) -> datetime | None:
    """打开名单时用活动模块批量接口校准 last_synced_state。

    校准失败只记录日志并降级（名单照常可看），不因外部模块抖动导致整页不可用。
    """
    rows = db.scalars(_scoped_enrollment_query(principal, session_id)).all()
    by_external = {r.external_id: r for r in rows if r.external_id}
    if not by_external:
        return None

    try:
        states = client.fetch_batch_states(
            principal.org_id, session_id, list(by_external.keys())
        )
    except Exception:  # noqa: BLE001 - 外部模块异常一律降级
        logger.warning("活动模块批量校准失败，本次使用本地报名状态", exc_info=True)
        db.rollback()
        return None

    now = datetime.now(timezone.utc)
    touched = False
    for external_id, state in states.items():
        enrollment = by_external.get(external_id)
        if enrollment is None or not state:
            continue
        if enrollment.enroll_status != state or enrollment.last_synced_state != state:
            enrollment.enroll_status = state
            enrollment.last_synced_state = state
            touched = True
        enrollment.last_synced_at = now
        touched = True

    if touched:
        db.commit()
    return now


def _apply_filters(
    stmt: Select[Any],
    enroll_status: list[str] | None,
    is_member: bool | None,
    signed_in: bool | None,
) -> Select[Any]:
    if enroll_status:
        stmt = stmt.where(AcadEnrollment.enroll_status.in_(enroll_status))
    if is_member is True:
        stmt = stmt.where(AcadEnrollment.member_id.is_not(None))
    elif is_member is False:
        stmt = stmt.where(AcadEnrollment.member_id.is_(None))
    if signed_in is True:
        stmt = stmt.where(AcadEnrollment.signed_in_at.is_not(None))
    elif signed_in is False:
        stmt = stmt.where(AcadEnrollment.signed_in_at.is_(None))
    return stmt


def _apply_sort(
    stmt: Select[Any],
    sort: str,
    order: str,
) -> Select[Any]:
    column = (
        AcadEnrollment.signed_in_at if sort == "signed_in_at" else AcadEnrollment.created_at
    )
    if order == "asc":
        return stmt.order_by(column.asc().nullslast(), AcadEnrollment.id.asc())
    return stmt.order_by(column.desc().nullslast(), AcadEnrollment.id.desc())


def _mobile_tail(phone: str | None) -> str | None:
    if not phone:
        return None
    digits = "".join(ch for ch in phone if ch.isdigit())
    if len(digits) < 4:
        return digits or None
    return digits[-4:]


def _build_rows(db: Session, enrollments: list[AcadEnrollment]) -> list[RosterRow]:
    member_ids = {e.member_id for e in enrollments if e.member_id}
    members: dict[uuid.UUID, CrmMember] = {}
    if member_ids:
        members = {
            m.id: m
            for m in db.scalars(select(CrmMember).where(CrmMember.id.in_(member_ids))).all()
        }

    manager_ids = {e.owner_manager_id for e in enrollments if e.owner_manager_id}
    manager_names = resolve_display_names(manager_ids)

    rows: list[RosterRow] = []
    for e in enrollments:
        member = members.get(e.member_id) if e.member_id else None
        is_member = member is not None

        company_short = (
            (member.company_short_name if member else None)
            or e.applicant_company
            or "—"
        )
        phone = (member.phone if member else None) or e.applicant_phone

        rows.append(
            RosterRow(
                enrollment_id=e.id,
                name=e.applicant_name,
                company_short=company_short,
                is_member=is_member,
                member_badge=None if is_member else "非会员",
                member_level=member.member_level if member else None,
                source=e.source,
                enroll_status=e.enroll_status,
                signed_in_at=e.signed_in_at,
                learning_status=e.learning_status,
                benefit_deducted=bool(e.benefit_deducted),
                owner_manager_name=(
                    manager_names.get(e.owner_manager_id)
                    if e.owner_manager_id is not None
                    else None
                ),
                mobile_tail=_mobile_tail(phone),
            )
        )
    return rows


@router.get("", response_model=RosterResponse, summary="课期报名名单")
def list_roster(
    session_id: uuid.UUID,
    db: SessionDep,
    principal: CurrentPrincipal,
    activity: ActivityDep,
    enroll_status: Annotated[list[str] | None, Query(description="报名状态，可重复")] = None,
    is_member: Annotated[bool | None, Query(description="是否会员")] = None,
    signed_in: Annotated[bool | None, Query(description="是否已签到")] = None,
    sort: Annotated[Literal["created_at", "signed_in_at"], Query()] = "created_at",
    order: Annotated[Literal["asc", "desc"], Query()] = "desc",
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=200)] = 20,
) -> RosterResponse:
    require(principal, PERM_ROSTER_READ)
    _get_session_or_404(db, principal, session_id)

    synced_at = _sync_with_activity(db, principal, session_id, activity)

    base = _apply_filters(
        _scoped_enrollment_query(principal, session_id), enroll_status, is_member, signed_in
    )
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0

    stmt = _apply_sort(base, sort, order).offset((page - 1) * page_size).limit(page_size)
    enrollments = list(db.scalars(stmt).all())

    return RosterResponse(
        session_id=session_id,
        items=_build_rows(db, enrollments),
        total=int(total),
        page=page,
        page_size=page_size,
        synced_at=synced_at,
        scoped_to_own_members=principal.scoped_to_own_members,
    )


@router.get("/summary", response_model=RosterSummary, summary="课期出勤统计")
def roster_summary(
    session_id: uuid.UUID,
    db: SessionDep,
    principal: CurrentPrincipal,
    activity: ActivityDep,
) -> RosterSummary:
    require(principal, PERM_ROSTER_READ)
    _get_session_or_404(db, principal, session_id)

    _sync_with_activity(db, principal, session_id, activity)

    enrollments = list(db.scalars(_scoped_enrollment_query(principal, session_id)).all())

    registered = [e for e in enrollments if e.enroll_status == "registered"]
    waitlist = [e for e in enrollments if e.enroll_status == "waitlist"]
    pending = [e for e in enrollments if e.enroll_status == "pending_review"]
    signed_in = [e for e in registered if e.signed_in_at is not None]
    non_member = [e for e in registered if e.member_id is None]

    if registered:
        rate = round(len(signed_in) / len(registered) * 100, 1)
    else:
        rate = 0.0

    return RosterSummary(
        session_id=session_id,
        registered_count=len(registered),
        waitlist_count=len(waitlist),
        pending_review_count=len(pending),
        signed_in_count=len(signed_in),
        attendance_rate=rate,
        non_member_count=len(non_member),
        scoped_to_own_members=principal.scoped_to_own_members,
    )


@router.post(
    "/{enrollment_id}/reveal-mobile",
    response_model=RevealMobileResponse,
    summary="查看报名手机号明文（写审计日志）",
)
def reveal_mobile(
    session_id: uuid.UUID,
    enrollment_id: uuid.UUID,
    request: Request,
    db: SessionDep,
    principal: CurrentPrincipal,
) -> RevealMobileResponse:
    require(principal, PERM_ROSTER_MOBILE_READ)
    _get_session_or_404(db, principal, session_id)

    enrollment = db.scalar(
        _scoped_enrollment_query(principal, session_id).where(
            AcadEnrollment.id == enrollment_id
        )
    )
    if enrollment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="报名记录不存在")

    member = (
        db.scalar(select(CrmMember).where(CrmMember.id == enrollment.member_id))
        if enrollment.member_id
        else None
    )
    mobile = (member.phone if member else None) or enrollment.applicant_phone
    if not mobile:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="该报名记录没有登记手机号"
        )

    audit = write_audit(
        db,
        org_id=principal.org_id,
        site_id=enrollment.site_id,
        actor_id=principal.user_id,
        actor_name=principal.display_name,
        action=ACTION_REVEAL_MOBILE,
        target_type="acad_enrollment",
        target_id=enrollment.id,
        detail={
            "session_id": str(session_id),
            "field": "applicant_phone",
            "reason": "roster_reveal",
        },
        request_ip=request.client.host if request.client else None,
        user_agent=request.headers.get("user-agent"),
    )
    # 审计与业务返回同事务提交：留痕失败则本次查看不成立
    db.commit()

    return RevealMobileResponse(
        enrollment_id=enrollment.id,
        name=enrollment.applicant_name,
        mobile=mobile,
        audit_log_id=audit.id,
        revealed_at=audit.created_at or datetime.now(timezone.utc),
    )
