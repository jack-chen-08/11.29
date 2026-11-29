# -*- coding: utf-8 -*-
"""1981 验收探针：买方视角走 HTTP，逐条比对期望。

覆盖：AC1（48 格状态流转矩阵 409）、AC2（close 无原因 422）、AC3（member 直建 draft/member）、
AC4（前台账号 403）、以及自审项（NaN 入参、分页上限、404、跨租户列表、错误体形状）。

用法：python3 tools/acceptance_probe.py [http://127.0.0.1:8056] [internal_token]
"""
from __future__ import annotations

import json
import os
import sys

import requests

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8056").rstrip("/") + "/api/sd"
TOKEN = os.getenv("PROBE_TOKEN") or "tok1981"
ROWS = []

EDITOR = {"X-Roles": "ops_specialist", "X-Actor-Id": "u_ops", "X-Org-Id": "org_a"}
FRONT = {"X-Roles": "member_frontend", "X-Actor-Id": "u_front", "X-Company-Id": "co_1", "X-Org-Id": "org_a"}


def call(method, path, body=None, raw=None, headers=None):
    h = {"Content-Type": "application/json", **EDITOR}
    h.update(headers or {})
    if raw is not None:
        return requests.request(method, BASE + path, data=raw, headers=h, timeout=10)
    return requests.request(method, BASE + path, json=body, headers=h, timeout=10)


def check(tag, resp, want, extra=None):
    ok = resp.status_code == want
    why = [] if ok else ["status=%s want %s body=%s" % (resp.status_code, want, resp.text[:120])]
    if extra:
        ok2, why2 = extra(resp)
        ok = ok and ok2
        why.extend(why2)
    ROWS.append((ok, tag, "; ".join(why) or "ok"))


ITEM = {"kind": "demand", "title": "探针条目", "description": "自审", "industry": "mfg",
        "tags": ["t1"], "budget_cents": 10000}


def build(status):
    """造一个处于指定状态的条目，返回 id。"""
    iid = call("POST", "/items", ITEM).json()["id"]
    if status == "draft":
        return iid
    call("POST", "/items/%s/submit" % iid)
    if status == "pending_review":
        return iid
    call("POST", "/items/%s/publish" % iid)
    if status == "published":
        return iid
    if status == "closed":
        call("POST", "/items/%s/close" % iid, {"reason": "手工关闭"})
        return iid
    r = call("POST", "/items/%s/connecting" % iid, {}, headers={"X-Internal-Token": TOKEN})
    assert r.status_code == 200, r.text
    if status == "connecting":
        return iid
    r = call("POST", "/items/%s/deal" % iid, {}, headers={"X-Internal-Token": TOKEN})
    assert r.status_code == 200, r.text
    return iid


#: action -> 合法来源状态（与 sd/state_machine.py 一致）
LEGAL = {
    "submit": {"draft"},
    "withdraw": {"pending_review"},
    "reject": {"pending_review"},
    "publish": {"pending_review"},
    "connecting": {"published"},
    "deal": {"connecting"},
    "close": {"published", "connecting"},
    "expire": {"published"},
}
STATUSES = ["draft", "pending_review", "published", "connecting", "deal", "closed"]
PATH = {"connecting": "/items/%s/connecting", "deal": "/items/%s/deal"}


def main() -> int:
    # AC1：48 格矩阵
    for st in STATUSES:
        for act, legal_from in LEGAL.items():
            iid = build(st)
            path = PATH.get(act, "/items/%s/" + act) % iid
            body = {"reason": "矩阵关闭"} if act == "close" else ({} if act in PATH else None)
            hdr = {"X-Internal-Token": TOKEN} if act in PATH else None
            want = 200 if st in legal_from else 409
            r = call("POST", path, body, headers=hdr)
            extra = None
            if want == 409:
                def has_code(resp):
                    b = resp.json() if resp.content else {}
                    return (b.get("code") == "invalid_transition"), ["code=%s" % b.get("code")]
                extra = has_code
            check("AC1 %s→%s %s" % (st, act, "合法" if want == 200 else "应 409"), r, want, extra)

    # AC2：close 原因必填
    iid = build("published")
    check("AC2 close 无原因 422", call("POST", "/items/%s/close" % iid, {}), 422)
    check("AC2 close 空原因 422", call("POST", "/items/%s/close" % iid, {"reason": ""}), 422)

    # AC3：会员直建
    member_item = {k: v for k, v in ITEM.items() if k != "budget_cents"}
    r = call("POST", "/items/member", member_item,
             headers={"X-Roles": "member_frontend", "X-Company-Id": "co_1"})
    check("AC3 会员直建 201", r, 201)
    def member_shape(resp):
        b = resp.json()
        return (b.get("status") == "draft" and b.get("published_by_type") == "member"), \
               ["status=%s type=%s" % (b.get("status"), b.get("published_by_type"))]
    check("AC3 会员直建 draft+member", r, 201, member_shape)

    # AC4：前台账号 403
    iid = build("draft")
    check("AC4 前台编辑 403", call("PATCH", "/items/%s" % iid, {"title": "改"}, headers=FRONT), 403)
    check("AC4 前台新建 403", call("POST", "/items", ITEM, headers=FRONT), 403)
    check("AC4 前台流转 403", call("POST", "/items/%s/submit" % iid, headers=FRONT), 403)

    # 自审项
    check("S1 未知条目 404", call("GET", "/items/nope"), 404)
    check("S2 分页上限 422", call("GET", "/items?size=1000"), 422)
    check("S3 空 PATCH 422", call("PATCH", "/items/%s" % iid, {}), 422)
    check("S4 NaN 预算 422", call("POST", "/items", raw=json.dumps({**ITEM, "budget_cents": float("nan")})), 422)
    r = call("POST", "/items", ITEM, headers={"X-Org-Id": "org_b"})
    check("S5 org_b 建条目 201", r, 201)
    b_id = r.json()["id"]
    def only_a(resp):
        ids = [i["id"] for i in resp.json().get("items", [])]
        return (b_id not in ids), ["org_a 列表含 org_b 条目 %s" % b_id]
    check("S6 列表按 org 隔离", call("GET", "/items?size=100", headers={"X-Org-Id": "org_a"}), 200, only_a)

    print("%-46s %s" % ("用例", "结果"))
    fails = 0
    for ok, tag, why in ROWS:
        if not ok:
            fails += 1
        print("%-46s %s  %s" % (tag, "PASS" if ok else "FAIL", why if not ok else ""))
    print("\n合计 %d 条，FAIL=%d" % (len(ROWS), fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
