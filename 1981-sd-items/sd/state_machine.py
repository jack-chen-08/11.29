"""供需条目状态机。

    draft -> pending_review -> published -> connecting -> deal
      ^            |              |           |
      |            +-- withdraw --+           +--> closed
      +-- reject ---+           published --> closed（到期或手动）

- draft         草稿（员工代录或会员提交前）
- pending_review 待审核（已提交，未公示）
- published     已公示（可被匹配）
- connecting    匹配中（生成商机时由事件自动设置）
- deal          已成交（商机结项时设置，终态）
- closed        已关闭（published / connecting 可关闭，终态）

**任何未在下方表中登记的流转一律 InvalidTransition → 409。**
"""
from __future__ import annotations

from enum import Enum

from .errors import InvalidTransition


class ItemStatus(str, Enum):
    draft = "draft"
    pending_review = "pending_review"
    published = "published"
    connecting = "connecting"
    deal = "deal"
    closed = "closed"


class ItemAction(str, Enum):
    submit = "submit"
    withdraw = "withdraw"
    reject = "reject"
    publish = "publish"
    mark_connecting = "mark_connecting"
    mark_deal = "mark_deal"
    close = "close"
    expire = "expire"


#: action -> {from_status: to_status}
TRANSITIONS: dict[ItemAction, dict[ItemStatus, ItemStatus]] = {
    ItemAction.submit: {ItemStatus.draft: ItemStatus.pending_review},
    ItemAction.withdraw: {ItemStatus.pending_review: ItemStatus.draft},
    ItemAction.reject: {ItemStatus.pending_review: ItemStatus.draft},
    ItemAction.publish: {ItemStatus.pending_review: ItemStatus.published},
    ItemAction.mark_connecting: {ItemStatus.published: ItemStatus.connecting},
    ItemAction.mark_deal: {ItemStatus.connecting: ItemStatus.deal},
    ItemAction.close: {
        ItemStatus.published: ItemStatus.closed,
        ItemStatus.connecting: ItemStatus.closed,
    },
    ItemAction.expire: {ItemStatus.published: ItemStatus.closed},
}

#: 终态：任何动作都不允许
TERMINAL = {ItemStatus.deal, ItemStatus.closed}


def next_status(current: str, action: str) -> ItemStatus:
    """返回目标状态；非法流转抛 InvalidTransition（API 层转 409）。"""
    try:
        cur = ItemStatus(current)
        act = ItemAction(action)
    except ValueError as exc:
        raise InvalidTransition(current, action) from exc
    targets = TRANSITIONS.get(act, {})
    if cur in TERMINAL or cur not in targets:
        raise InvalidTransition(cur.value, act.value)
    return targets[cur]


def allowed_actions(current: str) -> list[str]:
    """当前状态下可执行的动作（前端按钮置灰用）。"""
    try:
        cur = ItemStatus(current)
    except ValueError:
        return []
    if cur in TERMINAL:
        return []
    return [act.value for act, targets in TRANSITIONS.items() if cur in targets]
