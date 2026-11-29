"""身份、角色与数据范围（S2-IAM 桩）。

对接点：生产环境 get_principal 改为解析 S2-IAM 签发的 JWT 并调用其
 introspection 接口取角色与数据范围；下面的 Principal 结构与权限编码保持不变。
本单在 test/dev 环境允许用请求头注入调用者，便于接口测试与联调。
"""
from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from typing import Annotated
from urllib.parse import unquote as _unquote

from fastapi import Depends, Header, HTTPException, status

from .config import load_settings

# 权限编码
PERM_ROSTER_READ = "academy.roster:read"
PERM_ROSTER_MOBILE_READ = "academy.roster.mobile:read"

ROLE_ACADEMY_ADMIN = "academy_admin"
ROLE_ACADEMY_OPERATOR = "academy_operator"
ROLE_MEMBER_MANAGER = "member_manager"

# 角色 -> 权限
ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    ROLE_ACADEMY_ADMIN: frozenset({PERM_ROSTER_READ, PERM_ROSTER_MOBILE_READ}),
    ROLE_ACADEMY_OPERATOR: frozenset({PERM_ROSTER_READ}),
    ROLE_MEMBER_MANAGER: frozenset({PERM_ROSTER_READ}),
}


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    display_name: str
    org_id: uuid.UUID
    site_id: uuid.UUID | None
    roles: frozenset[str] = field(default_factory=frozenset)
    permissions: frozenset[str] = field(default_factory=frozenset)

    @property
    def scoped_to_own_members(self) -> bool:
        """会员经理只看本人负责的会员；管理员与运营不受限。"""
        if ROLE_ACADEMY_ADMIN in self.roles or ROLE_ACADEMY_OPERATOR in self.roles:
            return False
        return ROLE_MEMBER_MANAGER in self.roles

    def has(self, permission: str) -> bool:
        return permission in self.permissions


def _build(
    user_id: str, name: str, org_id: str, site_id: str | None, roles: list[str]
) -> Principal:
    try:
        uid = uuid.UUID(user_id)
        oid = uuid.UUID(org_id)
        sid = uuid.UUID(site_id) if site_id else None
    except (ValueError, AttributeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="调用者标识不是合法 UUID"
        ) from exc

    perms: set[str] = set()
    for role in roles:
        perms |= ROLE_PERMISSIONS.get(role, frozenset())
    return Principal(
        user_id=uid,
        display_name=name,
        org_id=oid,
        site_id=sid,
        roles=frozenset(roles),
        permissions=frozenset(perms),
    )


def get_principal(
    x_principal_id: Annotated[str | None, Header(alias="X-Principal-Id")] = None,
    x_principal_org: Annotated[str | None, Header(alias="X-Principal-Org")] = None,
    x_principal_site: Annotated[str | None, Header(alias="X-Principal-Site")] = None,
    x_principal_name: Annotated[str | None, Header(alias="X-Principal-Name")] = None,
    x_principal_roles: Annotated[str | None, Header(alias="X-Principal-Roles")] = None,
) -> Principal:
    settings = load_settings()
    if not settings.allow_debug_principal:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="当前环境不接受请求头身份，请由 S2-IAM 网关注入调用者。",
        )

    if not x_principal_id or not x_principal_org:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少调用者身份"
        )

    roles = [r.strip() for r in (x_principal_roles or "").split(",") if r.strip()]
    # 显示名允许百分号编码传入（HTTP 头只支持 ASCII），服务端解码还原
    display_name = _unquote(x_principal_name or "")
    return _build(
        user_id=x_principal_id,
        name=display_name,
        org_id=x_principal_org,
        site_id=x_principal_site,
        roles=roles,
    )


CurrentPrincipal = Annotated[Principal, Depends(get_principal)]


def resolve_display_names(user_ids: set[uuid.UUID]) -> dict[uuid.UUID, str]:
    """解析用户显示名（S2-IAM 桩）。

    对接点：生产环境改为调用 S2-IAM 的批量用户查询。
    本地/测试通过环境变量 IAM_USER_NAMES（JSON：{"<uuid>": "<姓名>"}）提供。
    """
    import json
    import os

    if not user_ids:
        return {}
    raw = os.environ.get("IAM_USER_NAMES", "").strip()
    if not raw:
        return {}
    try:
        mapping = json.loads(raw)
    except json.JSONDecodeError:
        return {}
    out: dict[uuid.UUID, str] = {}
    for key, name in mapping.items():
        try:
            parsed = uuid.UUID(key)
        except (ValueError, AttributeError):
            continue
        if parsed in user_ids and name:
            out[parsed] = str(name)
    return out


def require(principal: Principal, permission: str) -> None:
    if not principal.has(permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"缺少权限：{permission}",
        )
