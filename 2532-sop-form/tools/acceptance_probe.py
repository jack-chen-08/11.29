# -*- coding: utf-8 -*-
"""验收探针：以买方视角走 HTTP，逐条比对「期望 vs 实际」。

用法：python3 tools/acceptance_probe.py http://127.0.0.1:8051
输出：每条一行 PASS/FAIL + 实际响应摘要；有 FAIL 时退出码 1。
覆盖：AC1 十种字段、AC2 字典、AC3 错误体形状、R1 非有限数、R2/R3 不适用约束、R4 租户隔离、R5 重复提交。
"""
from __future__ import annotations

import json
import sys

import requests

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8051").rstrip("/") + "/api/sop"
ROWS = []


def call(method, path, body=None, raw=None, headers=None):
    h = {"Content-Type": "application/json", "X-Org-Id": "org_a"}
    h.update(headers or {})
    if raw is not None:
        return requests.request(method, BASE + path, data=raw, headers=h, timeout=10)
    return requests.request(method, BASE + path, json=body, headers=h, timeout=10)


def check(tag, resp, want_status=None, want_code=None, want_valid=None, extra=None):
    ok = True
    why = []
    if want_status is not None and resp.status_code != want_status:
        ok = False
        why.append("status=%s want %s" % (resp.status_code, want_status))
    try:
        body = resp.json()
    except Exception:
        body = None
    if want_valid is not None:
        got = (body or {}).get("valid")
        if got != want_valid:
            ok = False
            why.append("valid=%r want %r" % (got, want_valid))
    if want_code is not None:
        codes = [e.get("code") for e in ((body or {}).get("errors") or []) if isinstance(e, dict)]
        if want_code not in codes:
            ok = False
            why.append("codes=%s want %s" % (codes, want_code))
    if extra:
        ok2, why2 = extra(resp, body)
        ok = ok and ok2
        why.extend(why2)
    ROWS.append((ok, tag, "; ".join(why) or "ok"))
    return body


FORM = {
    "form": {
        "form_code": "probe_form", "version": 1, "title": "验收探针表单",
        "fields": [
            {"key": "name", "type": "text", "label": "名称", "required": True, "maxLength": 8},
            {"key": "memo", "type": "textarea", "label": "备注", "min": 2, "max": 5},
            {"key": "amount", "type": "number", "label": "金额（分）", "min": 0, "max": 100},
            {"key": "due", "type": "date", "label": "日期"},
            {"key": "at", "type": "datetime", "label": "时间"},
            {"key": "industry", "type": "select", "label": "行业",
             "options_source": {"kind": "taxonomy", "dict_code": "industry"}},
            {"key": "tags", "type": "multiselect", "label": "兴趣",
             "options_source": {"kind": "static", "options": [
                 {"value": "ai", "label": "人工智能"},
                 {"value": "old", "label": "旧标签", "disabled": True}]}},
            {"key": "file", "type": "attachment", "label": "附件"},
            {"key": "company", "type": "object_ref", "label": "企业", "object_type": "company"},
            {"key": "ok", "type": "boolean", "label": "确认"},
        ],
    },
    "org_id": "org_a", "site_id": "site_a",
}


def main() -> int:
    check("建表(org_a)", call("POST", "/forms", FORM), want_status=201)
    fid = call("GET", "/forms?form_code=probe_form").json()["items"][0]["id"]
    iid = call("POST", "/instances", {"form_id": fid, "org_id": "org_a", "site_id": "site_a"}).json()["id"]

    def val(payload, headers=None):
        return call("POST", "/instances/%s/validate" % iid, {"payload": payload}, headers=headers)

    # AC1：十种类型 —— 合法
    check("AC1 text 合法", val({"name": "abc"}), want_valid=True)
    check("AC1 textarea 合法", val({"name": "a", "memo": "ab"}), want_valid=True)
    check("AC1 number 合法(整数)", val({"name": "a", "amount": 10}), want_valid=True)
    check("AC1 date 合法", val({"name": "a", "due": "2026-01-01"}), want_valid=True)
    check("AC1 datetime 合法", val({"name": "a", "at": "2026-01-01T09:30:00+08:00"}), want_valid=True)
    check("AC1 select 合法", val({"name": "a", "industry": "mfg"}), want_valid=True)
    check("AC1 multiselect 合法", val({"name": "a", "tags": ["ai"]}), want_valid=True)
    check("AC1 object_ref 合法", val({"name": "a", "company": "c_001"}), want_valid=True)
    check("AC1 boolean 合法", val({"name": "a", "ok": True}), want_valid=True)
    # AC1：十种类型 —— 非法
    check("AC1 text 非法(缺必填)", val({}), want_code="required")
    check("AC1 text 非法(超长)", val({"name": "abcdefghi"}), want_code="too_long")
    check("AC1 textarea 非法(过短)", val({"name": "a", "memo": "x"}), want_code="too_short")
    check("AC1 number 非法(字符串)", val({"name": "a", "amount": "10"}), want_code="invalid_type")
    check("AC1 number 非法(超界)", val({"name": "a", "amount": 101}), want_code="above_max")
    check("AC1 date 非法(不存在)", val({"name": "a", "due": "2026-02-30"}), want_code="invalid_format")
    check("AC1 datetime 非法", val({"name": "a", "at": "yesterday"}), want_code="invalid_format")
    check("AC1 select 非法(字典外)", val({"name": "a", "industry": "nope"}), want_code="not_in_dictionary")
    check("AC1 multiselect 非法(重复)", val({"name": "a", "tags": ["ai", "ai"]}), want_code="duplicate_value")
    check("AC1 boolean 非法(字符串)", val({"name": "a", "ok": "true"}), want_code="invalid_type")
    check("AC1 附件 非法(不存在)", val({"name": "a", "file": "att-x.pdf"}), want_code="invalid_reference")
    check("AC1 引用 非法(不存在)", val({"name": "a", "company": "c_999"}), want_code="not_found")
    check("AC1 引用 非法(不可见)", val({"name": "a", "company": "c_hidden_only"}, {"X-Actor-Id": "u_demo"}),
          want_code="not_visible")

    # AC2：字典外 / 已停用
    check("AC2 字典外", val({"name": "a", "industry": "zzz"}), want_code="not_in_dictionary")
    check("AC2 已停用", val({"name": "a", "industry": "mining"}), want_code="option_disabled")

    # AC3：错误体形状（三条键、无多余）
    def shape(resp, body):
        errs = (body or {}).get("errors")
        if not isinstance(errs, list) or not errs:
            return False, ["errors 缺失"]
        for e in errs:
            if set(e.keys()) != {"field", "code", "message"}:
                return False, ["键=%s" % sorted(e.keys())]
            if not isinstance(e.get("field"), str) or not e["field"]:
                return False, ["field 为空"]
        return True, []

    check("AC3 字段错误三键", val({"name": "abcdefghi"}), want_status=422, extra=shape)
    check("AC3 请求体类型错误也走三键", call("POST", "/instances/%s/validate" % iid, raw='{"payload":"x"}'),
          want_status=422, extra=shape)

    # R1：非有限浮点不得 500
    check("R1 NaN 校验被拒", call("POST", "/instances/%s/validate" % iid,
                                  raw='{"payload":{"name":"a","amount":NaN}}'), want_status=422)
    check("R1 NaN 提交被拒(非 500)", call("POST", "/instances/%s/submit" % iid,
                                          raw='{"payload":{"name":"a","amount":NaN}}'), want_status=422)
    check("R1 Infinity 被拒", call("POST", "/instances/%s/submit" % iid,
                                   raw='{"payload":{"name":"a","amount":Infinity}}'), want_status=422)

    # R2/R3：不适用约束应在定义层被拒
    check("R2 date 带 min/max 被拒", call("POST", "/forms", {
        "form": {"form_code": "probe_date", "version": 1, "title": "日期界",
                 "fields": [{"key": "d", "type": "date", "label": "日期", "min": 20260101, "max": 20261231}]}}),
        want_status=422)
    check("R3 boolean 带 min 被拒", call("POST", "/forms", {
        "form": {"form_code": "probe_bool", "version": 1, "title": "布尔界",
                 "fields": [{"key": "b", "type": "boolean", "label": "确认", "min": 1}]}}),
        want_status=422)

    # R4：租户隔离（同 code/version 另一 org 可建；列表按 org 过滤）
    check("R4 org_b 可建同 code/version", call("POST", "/forms", {**FORM, "org_id": "org_b", "site_id": "site_b"}),
          want_status=201)
    r = call("GET", "/forms?form_code=probe_form", headers={"X-Org-Id": "org_b"})
    def only_b(resp, body):
        items = (body or {}).get("items") or []
        ids = {i.get("id") for i in items}
        return (fid not in ids and len(items) == 1), ["org_b 看到 %d 条，含 org_a 的=%s" % (len(items), fid in ids)]

    check("R4 列表按 org 过滤", r, want_status=200, extra=only_b)

    # R5：提交幂等
    check("R5 首次提交", call("POST", "/instances/%s/submit" % iid, {"payload": {"name": "a"}}), want_status=201)
    check("R5 二次提交 409", call("POST", "/instances/%s/submit" % iid, {"payload": {"name": "b"}}),
          want_status=409)

    print("%-34s %s" % ("用例", "结果"))
    fails = 0
    for ok, tag, why in ROWS:
        if not ok:
            fails += 1
        print("%-34s %s  %s" % (tag, "PASS" if ok else "FAIL", why if not ok else ""))
    print("\n合计 %d 条，FAIL=%d" % (len(ROWS), fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
