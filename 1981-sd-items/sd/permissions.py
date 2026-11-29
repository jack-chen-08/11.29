"""权限判定（S2-IAM 桩）。

真实对接点：网关校验令牌后注入 X-Actor-Id / X-Roles / X-Company-Id；
本单只依赖三条语义：
1. 运营专员 / 会员经理 / 商机经理可代录与编辑；
2. 前台会员账号（member_frontend）调编辑接口一律 403；
3. 会员只能读自己企业的条目（读接口的数据范围，见 api.list_items）。
"""
from __future__ import annotations

from .errors import Forbidden

EDITOR_ROLES = {"ops_specialist", "member_manager", "opportunity_manager"}
MEMBER_ROLE = "member_frontend"


def parse_roles(header: str | None) -> set[str]:
    if not header:
        return set()
    return {r.strip() for r in header.split(",") if r.strip()}


def require_editor(roles: set[str]) -> str:
    """返回生效角色；不是编辑角色则 403（前台会员账号命中这里）。"""
    if MEMBER_ROLE in roles and not (roles & EDITOR_ROLES):
        raise Forbidden("前台会员账号不能编辑供需条目")
    hit = roles & EDITOR_ROLES
    if not hit:
        raise Forbidden("当前账号无供需条目编辑权限")
    return sorted(hit)[0]


def can_read(roles: set[str], actor_company: str | None, item_company: str | None) -> bool:
    if roles & EDITOR_ROLES:
        return True
    if MEMBER_ROLE in roles:
        return bool(actor_company) and actor_company == item_company
    return True  # 未声明角色时按只读放行（匿名浏览已公示条目）
