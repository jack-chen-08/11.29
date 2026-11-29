"""审计日志写入（S2-AUDIT 的本地实现）。

对接点：生产环境把 write_audit 内部改为调用 S2-AUDIT 的
POST /internal/v1/audit/events，字段对应关系在 README 中列明。
调用方负责提交事务：审计记录与业务操作在同一事务里落库，避免「看到了但没留痕」。
"""
from __future__ import annotations

import uuid

from sqlalchemy.orm import Session

from .models import AcadAuditLog

ACTION_REVEAL_MOBILE = "academy.roster.mobile.reveal"


def write_audit(
    session: Session,
    *,
    org_id: uuid.UUID,
    site_id: uuid.UUID | None,
    actor_id: uuid.UUID | None,
    actor_name: str | None,
    action: str,
    target_type: str,
    target_id: uuid.UUID | None,
    detail: dict | None = None,
    request_ip: str | None = None,
    user_agent: str | None = None,
) -> AcadAuditLog:
    record = AcadAuditLog(
        org_id=org_id,
        site_id=site_id,
        actor_id=actor_id,
        actor_name=actor_name,
        action=action,
        target_type=target_type,
        target_id=target_id,
        detail=detail,
        request_ip=request_ip,
        user_agent=user_agent,
    )
    session.add(record)
    session.flush()
    return record
