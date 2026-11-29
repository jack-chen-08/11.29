"""HTTP 入口。真实系统里「学习记录变 completed」由学院服务发事件，这里同时提供手工触发口，
便于联调与验收复现。"""
from __future__ import annotations

from fastapi import APIRouter, Depends, Header, HTTPException
from sqlalchemy.orm import Session

from . import runtime
from .db import get_session
from .models import LearningRecord
from .sync import LearningProfileSync, SyncError

router = APIRouter(prefix="/api/academy", tags=["academy-sync"])


def _record(db: Session, record_id: str, org_id: str = "org_demo") -> LearningRecord:
    rec = db.get(LearningRecord, record_id)
    # 租户隔离：跨 org 一律按「不存在」处理，避免探测他人记录是否存在
    if rec is None or rec.org_id != org_id:
        raise HTTPException(status_code=404, detail="学习记录不存在")
    return rec


@router.post("/records/{record_id}/complete")
def complete(record_id: str, x_org_id: str = Header(default="org_demo", alias="X-Org-Id"),
        db: Session = Depends(get_session)):
    _record(db, record_id, x_org_id)
    try:
        return LearningProfileSync(db, runtime.crm).complete(record_id)
    except SyncError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/records/{record_id}/revoke")
def revoke(record_id: str, x_org_id: str = Header(default="org_demo", alias="X-Org-Id"),
        db: Session = Depends(get_session)):
    _record(db, record_id, x_org_id)
    try:
        return LearningProfileSync(db, runtime.crm).revoke(record_id)
    except SyncError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.get("/records/{record_id}")
def read(record_id: str, x_org_id: str = Header(default="org_demo", alias="X-Org-Id"),
        db: Session = Depends(get_session)):
    rec = _record(db, record_id, x_org_id)
    return {
        "id": rec.id,
        "status": rec.status,
        "checkin_at": rec.checkin_at.isoformat() if rec.checkin_at else None,
        "profile_synced_at": rec.profile_synced_at.isoformat() if rec.profile_synced_at else None,
        "crm_interaction_id": rec.crm_interaction_id,
    }


@router.get("/crm/state")
def crm_state():
    """调试用：直接看 mock 里的互动记录、标签关系与调用流水。"""
    return {
        "interactions": [
            {
                "id": i.id,
                "type": i.type,
                "channel": i.channel,
                "company_id": i.company_id,
                "contact_id": i.contact_id,
                "occurred_at": i.occurred_at.isoformat(),
                "summary": i.summary,
                "related_object": i.related_object,
                "reversed": i.reversed,
            }
            for i in runtime.crm.interactions.values()
        ],
        "tag_links": [
            {
                "id": t.id,
                "target_type": t.target_type,
                "target_id": t.target_id,
                "tag_code": t.tag_code,
                "tag_kind": t.tag_kind,
                "source": t.source,
                "confidence": t.confidence,
                "evidence": t.evidence,
                "review_status": t.review_status,
                "valid_until": t.valid_until.isoformat(),
                "source_course_nos": t.source_course_nos,
            }
            for t in runtime.crm.tag_links.values()
        ],
        "calls": runtime.crm.calls,
    }
