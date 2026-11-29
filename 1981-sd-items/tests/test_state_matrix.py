"""AC1：非法状态流转一律 409（6 状态 × 6 接口动作 全矩阵）。"""
from __future__ import annotations

import pytest

from sd.state_machine import TRANSITIONS, ItemAction, ItemStatus
from tests.conftest import EDITOR, EVENT

STATUSES = [s.value for s in ItemStatus]
ACTIONS = ["submit", "withdraw", "publish", "mark_connecting", "mark_deal", "close", "reject", "expire"]
ACTION_ENUM = {
    "submit": ItemAction.submit,
    "withdraw": ItemAction.withdraw,
    "publish": ItemAction.publish,
    "mark_connecting": ItemAction.mark_connecting,
    "mark_deal": ItemAction.mark_deal,
    "close": ItemAction.close,
    "reject": ItemAction.reject,
    "expire": ItemAction.expire,
}


def _expected(status: str, action: str) -> str | None:
    targets = TRANSITIONS.get(ACTION_ENUM[action], {})
    target = targets.get(ItemStatus(status))
    return target.value if target else None


@pytest.mark.parametrize("status", STATUSES)
@pytest.mark.parametrize("action", ACTIONS)
def test_transition_matrix(client, make_item, status, action):
    item = make_item(status)
    kwargs = {"json": {"reason": "需求已线下解决"}} if action == "close" else {}
    segment = action[len("mark_"):] if action.startswith("mark_") else action
    headers = EVENT if action.startswith("mark_") else EDITOR
    res = client.post("/api/sd/items/%s/%s" % (item["id"], segment), headers=headers, **kwargs)
    want = _expected(status, action)
    if want is None:
        assert res.status_code == 409, "%s -> %s 应 409，实得 %s %s" % (status, action, res.status_code, res.text)
        body = res.json()
        assert body["code"] == "invalid_transition"
        assert body["current_status"] == status
        assert body["action"] == action
        # 409 里带上当前状态可走的动作，前端据此置灰按钮
        assert (body["allowed_actions"] == []) == (status in ("deal", "closed"))
    else:
        assert res.status_code == 200, res.text
        assert res.json()["status"] == want


def test_event_endpoints_need_internal_token(client, make_item):
    published = make_item("published")
    for path in ("connecting", "deal"):
        res = client.post("/api/sd/items/%s/%s" % (published["id"], path), headers=EDITOR)
        assert res.status_code == 403, path
        assert res.json()["code"] == "forbidden"
    # 令牌正确但状态不对 -> 409（说明令牌只放行鉴权，不绕过状态机）
    res = client.post("/api/sd/items/%s/deal" % published["id"], headers=EVENT)
    assert res.status_code == 409


def test_terminal_states_have_no_actions(client, make_item):
    for status in ("deal", "closed"):
        item = make_item(status)
        assert item["allowed_actions"] == []


def test_unknown_status_rejected_by_machine():
    from sd.errors import InvalidTransition
    from sd.state_machine import next_status

    with pytest.raises(InvalidTransition):
        next_status("nope", "submit")
    with pytest.raises(InvalidTransition):
        next_status("draft", "teleport")


def test_reject_and_expire_have_http_endpoints(client, make_item):
    pending = make_item("pending_review")
    res = client.post("/api/sd/items/%s/reject" % pending["id"], headers=EDITOR)
    assert (res.status_code, res.json()["status"]) == (200, "draft")

    published = make_item("published")
    res = client.post("/api/sd/items/%s/expire" % published["id"], headers=EDITOR)
    assert (res.status_code, res.json()["status"]) == (200, "closed")
    assert res.json()["closed_reason"] == "有效期已过，系统自动关闭"

    draft = make_item("draft")
    assert client.post("/api/sd/items/%s/reject" % draft["id"], headers=EDITOR).status_code == 409
    assert client.post("/api/sd/items/%s/expire" % draft["id"], headers=EDITOR).status_code == 409


@pytest.mark.parametrize("action", ["reject", "expire"])
def test_non_http_transitions_follow_same_table(action):
    from sd.errors import InvalidTransition
    from sd.state_machine import next_status

    assert next_status("pending_review" if action == "reject" else "published", action).value in (
        "draft",
        "closed",
    )
    with pytest.raises(InvalidTransition):
        next_status("deal", action)
