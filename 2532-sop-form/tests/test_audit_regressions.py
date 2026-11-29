# -*- coding: utf-8 -*-
"""买方视角自审（2026-11-30）发现的 6 类问题的回归用例。

对应 docs/evidence/audit_probe_before.txt 里的 FAIL 行，修完后必须全绿。
"""
from __future__ import annotations

import copy
import uuid

import pytest
from fastapi.testclient import TestClient

from sop.main import app

ORG_A = {"X-Org-Id": "org_a"}
ORG_B = {"X-Org-Id": "org_b"}

FORM = {
    "form": {
        "form_code": "audit_form", "version": 1, "title": "回归表单",
        "fields": [
            {"key": "name", "type": "text", "label": "名称", "required": True},
            {"key": "amount", "type": "number", "label": "金额（分）", "min": 0, "max": 100},
            {"key": "due", "type": "date", "label": "日期"},
        ],
    },
    "org_id": "org_a", "site_id": "site_a",
}


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def seeded(client):
    form = copy.deepcopy(FORM)
    form["form"]["form_code"] = "audit_%s" % uuid.uuid4().hex[:8]
    r = client.post("/api/sop/forms", json=form, headers=ORG_A)
    assert r.status_code == 201, r.text
    form_id = r.json()["id"]
    r = client.post("/api/sop/instances",
                    json={"form_id": form_id, "org_id": "org_a", "site_id": "site_a"}, headers=ORG_A)
    assert r.status_code == 201, r.text
    return {"form_id": form_id, "inst": r.json()["id"], "code": form["form"]["form_code"], "form": form}


def test_nan_rejected_not_500(client, seeded):
    r = client.post("/api/sop/instances/%s/validate" % seeded["inst"],
                    content='{"payload":{"name":"a","amount":NaN}}',
                    headers={"Content-Type": "application/json", **ORG_A})
    assert r.status_code == 422
    assert r.json()["errors"][0]["code"] == "invalid_format"


def test_infinity_submit_rejected_not_500(client, seeded):
    r = client.post("/api/sop/instances/%s/submit" % seeded["inst"],
                    content='{"payload":{"name":"a","amount":Infinity}}',
                    headers={"Content-Type": "application/json", **ORG_A})
    assert r.status_code == 422
    assert r.json()["valid"] is False


@pytest.mark.parametrize("raw", ['{"payload":"x"}', '{"payload":[1,2]}'])
def test_body_type_error_uses_field_code_message(client, seeded, raw):
    r = client.post("/api/sop/instances/%s/validate" % seeded["inst"], content=raw,
                    headers={"Content-Type": "application/json", **ORG_A})
    assert r.status_code == 422
    errs = r.json()["errors"]
    assert errs and set(errs[0]) == {"field", "code", "message"}
    assert errs[0]["field"]


@pytest.mark.parametrize("field", [
    {"key": "d", "type": "date", "label": "日期", "min": 20260101, "max": 20261231},
    {"key": "b", "type": "boolean", "label": "确认", "min": 1},
    {"key": "s", "type": "select", "label": "行业", "max": 3,
     "options_source": {"kind": "taxonomy", "dict_code": "industry"}},
])
def test_inapplicable_min_max_rejected_at_definition(client, field):
    r = client.post("/api/sop/forms", json={
        "form": {"form_code": "bad_%s" % uuid.uuid4().hex[:8], "version": 1, "title": "不该建成",
                 "fields": [field]}}, headers=ORG_A)
    assert r.status_code == 422


def test_org_isolation_same_code_and_version(client, seeded):
    form_b = copy.deepcopy(seeded["form"])
    form_b.update({"org_id": "org_b", "site_id": "site_b"})
    r = client.post("/api/sop/forms", json=form_b, headers=ORG_B)
    assert r.status_code == 201, "另一租户应能建同 code+version"
    a = client.get("/api/sop/forms?form_code=%s" % seeded["code"], headers=ORG_A).json()["items"]
    b = client.get("/api/sop/forms?form_code=%s" % seeded["code"], headers=ORG_B).json()["items"]
    assert len(a) == 1 and len(b) == 1
    assert a[0]["id"] != b[0]["id"]


def test_instance_cannot_cross_org(client, seeded):
    r = client.post("/api/sop/instances",
                    json={"form_id": seeded["form_id"], "org_id": "org_b"}, headers=ORG_B)
    assert r.status_code == 404


def test_duplicate_submit_conflicts(client, seeded):
    first = client.post("/api/sop/instances/%s/submit" % seeded["inst"],
                        json={"payload": {"name": "a"}}, headers=ORG_A)
    assert first.status_code == 201
    second = client.post("/api/sop/instances/%s/submit" % seeded["inst"],
                         json={"payload": {"name": "b"}}, headers=ORG_A)
    assert second.status_code == 409
