"""筛选、分页、软删除与数据范围。"""
from __future__ import annotations

from tests.conftest import EDITOR


def _seed(client):
    rows = [
        {"kind": "demand", "title": "求购注塑机", "description": "锁模力 300T", "demand_type": "equipment_purchase",
         "industry": "mfg", "publisher_company_id": "c_001", "valid_until": "2026-12-01"},
        {"kind": "supply", "title": "供应模具加工", "description": "五轴加工中心", "demand_type": "capacity",
         "industry": "mfg", "publisher_company_id": "c_002", "valid_until": "2026-12-20"},
        {"kind": "demand", "title": "求购原材料 PP", "description": "月需 20 吨", "demand_type": "material",
         "industry": "chem", "publisher_company_id": "c_003", "valid_until": "2027-03-01"},
    ]
    ids = []
    for r in rows:
        res = client.post("/api/sd/items", json=r, headers=EDITOR)
        assert res.status_code == 201, res.text
        ids.append(res.json()["id"])
    return ids


def test_filter_by_kind_and_status(client):
    _seed(client)
    res = client.get("/api/sd/items", params={"kind": "supply"}, headers=EDITOR)
    assert res.status_code == 200
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["title"] == "供应模具加工"

    res = client.get("/api/sd/items", params={"status": "draft"}, headers=EDITOR)
    assert res.json()["total"] == 3
    res = client.get("/api/sd/items", params={"status": "published"}, headers=EDITOR)
    assert res.json()["total"] == 0


def test_filter_by_demand_type_industry_company(client):
    _seed(client)
    for params, want in (
        ({"demand_type": "material"}, 1),
        ({"industry": "mfg"}, 2),
        ({"publisher_company_id": "c_002"}, 1),
        ({"demand_type": "material", "industry": "chem"}, 1),
    ):
        res = client.get("/api/sd/items", params=params, headers=EDITOR)
        assert res.json()["total"] == want, params


def test_keyword_hits_title_and_description(client):
    _seed(client)
    assert client.get("/api/sd/items", params={"q": "注塑"}, headers=EDITOR).json()["total"] == 1
    assert client.get("/api/sd/items", params={"q": "五轴"}, headers=EDITOR).json()["total"] == 1
    assert client.get("/api/sd/items", params={"q": "不存在的词"}, headers=EDITOR).json()["total"] == 0


def test_valid_until_range(client):
    _seed(client)
    res = client.get(
        "/api/sd/items", params={"valid_from": "2026-12-01", "valid_to": "2026-12-31"}, headers=EDITOR
    )
    assert res.json()["total"] == 2


def test_pagination_shape(client):
    _seed(client)
    res = client.get("/api/sd/items", params={"page": 2, "size": 2}, headers=EDITOR)
    body = res.json()
    assert (body["page"], body["size"], body["total"]) == (2, 2, 3)
    assert len(body["items"]) == 1
    assert body["items"][0]["title"] in {"求购注塑机", "供应模具加工", "求购原材料 PP"}


def test_member_sees_only_own_company(client):
    _seed(client)
    res = client.get(
        "/api/sd/items", headers={"X-Roles": "member_frontend", "X-Actor-Id": "u_f", "X-Company-Id": "c_002"}
    )
    body = res.json()
    assert body["total"] == 1
    assert body["items"][0]["publisher_company_id"] == "c_002"


def test_soft_deleted_item_404(client, make_item):
    item = make_item("draft")
    assert client.delete("/api/sd/items/%s" % item["id"], headers=EDITOR).status_code == 204
    assert client.get("/api/sd/items/%s" % item["id"], headers=EDITOR).status_code == 404


def test_patch_only_in_draft_or_pending(client, make_item):
    item = make_item("draft")
    res = client.patch("/api/sd/items/%s" % item["id"], json={"title": "新标题"}, headers=EDITOR)
    assert res.status_code == 200
    assert res.json()["title"] == "新标题"

    published = make_item("published")
    res = client.patch("/api/sd/items/%s" % published["id"], json={"title": "偷改"}, headers=EDITOR)
    assert res.status_code == 409
