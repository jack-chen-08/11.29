"""AC2 / AC3 / AC4。"""
from __future__ import annotations

import pytest

from sd.schemas import ContactRef, MemberPayload
from tests.conftest import EDITOR, FRONT


def test_ac2_close_without_reason_422(client, make_item):
    item = make_item("published")
    for body in ({}, {"reason": ""}, {"reason": "   "}):
        res = client.post("/api/sd/items/%s/close" % item["id"], json=body, headers=EDITOR)
        assert res.status_code == 422, "%r 应 422，实得 %s %s" % (body, res.status_code, res.text)
    res = client.post(
        "/api/sd/items/%s/close" % item["id"], json={"reason": "需求已线下解决"}, headers=EDITOR
    )
    assert res.status_code == 200
    assert res.json()["status"] == "closed"
    assert res.json()["closed_reason"] == "需求已线下解决"


def test_ac3_create_from_member_is_member_and_draft(client):
    res = client.post(
        "/api/sd/items/member",
        json={"kind": "supply", "title": "供应 CNC 加工服务", "industry": "mfg"},
        headers={"X-Roles": "member_frontend", "X-Actor-Id": "u_front", "X-Company-Id": "c_009"},
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["published_by_type"] == "member"
    assert body["status"] == "draft"
    assert body["publisher_company_id"] == "c_009"
    assert body["source_channel"] == "member_miniapp"


def test_ac3_service_function_direct(db_session, client):
    """小程序不走 HTTP 时直调服务函数，结果与接口一致。"""
    from sd.service import create_from_member, get_item

    contact = ContactRef(contact_id="u_m1", company_id="c_077")
    payload = MemberPayload(kind="demand", title="求购注塑模具", industry="mfg")
    row = create_from_member(db_session, contact, payload)
    assert row.published_by_type == "member"
    assert row.status == "draft"
    assert row.publisher_contact_id == "u_m1"
    assert get_item(db_session, row.id).id == row.id


@pytest.mark.parametrize(
    "method,path_suffix,kwargs",
    [
        ("post", "", {"json": {"kind": "demand", "title": "x"}}),
        ("patch", "", {"json": {"title": "改标题"}}),
        ("post", "/submit", {}),
        ("post", "/close", {"json": {"reason": "x"}}),
    ],
)
def test_ac4_front_account_gets_403(client, make_item, method, path_suffix, kwargs):
    item = make_item("published")
    if path_suffix:
        path = "/api/sd/items/%s%s" % (item["id"], path_suffix)
    elif method == "patch":
        path = "/api/sd/items/%s" % item["id"]
    else:
        path = "/api/sd/items"
    res = getattr(client, method)(path, headers=FRONT, **kwargs)
    assert res.status_code == 403, res.text
    assert res.json()["code"] == "forbidden"


def test_ac4_editor_without_role_403(client):
    res = client.post("/api/sd/items", json={"kind": "demand", "title": "x"}, headers={"X-Actor-Id": "u_x"})
    assert res.status_code == 403
