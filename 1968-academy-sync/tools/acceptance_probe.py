# -*- coding: utf-8 -*-
"""1968 验收探针：买方视角走 HTTP，逐条比对 AC。

覆盖：
- AC1 完成 1 门挂 2 个标签的课程 → CRM 收到 1 条互动 + 2 条标签
- AC2 同一标签第二次命中只更新 valid_until（不新增 tag_link）
- AC3 关闭个性化推荐的会员不产生 tag_link 写入
- AC4 撤销签到后互动被撤销，仅本课产生的标签被删
- 边界：重复完成 409、重复撤销 409、未知记录 404、记录状态可查
前提：先跑 tools/seed_demo.py（id 落在 /tmp/seed1968.json）。
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime, timedelta

import requests

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8057").rstrip("/") + "/api/academy"
IDS = json.load(open("/tmp/seed1968.json", encoding="utf-8"))
ROWS = []


def state():
    return requests.get(BASE + "/crm/state", timeout=10).json()


def post(path, body=None):
    return requests.post(BASE + path, json=body or {}, timeout=10)


def get(path):
    return requests.get(BASE + path, timeout=10)


def check(tag, cond, why=""):
    ROWS.append((bool(cond), tag, why))


def links(st):
    return {t["tag_code"]: t for t in st["tag_links"]}


def main() -> int:
    st0 = state()
    n_int0, n_link0 = len(st0["interactions"]), len(st0["tag_links"])
    check("基线：种子后无互动无标签", n_int0 == 0 and n_link0 == 0,
          "interactions=%d links=%d" % (n_int0, n_link0))

    # AC1：完成课A（挂 2 个标签）
    r = post("/records/%s/complete" % IDS["r_a1"])
    check("AC1 complete 返回 200", r.status_code == 200, "status=%s %s" % (r.status_code, r.text[:100]))
    st = state()
    check("AC1 互动记录 1 条", len(st["interactions"]) == 1, "got %d" % len(st["interactions"]))
    ls = links(st)
    check("AC1 标签写入 2 条", set(ls) == {"T_TRACK_A", "T_INT_1"}, "got %s" % sorted(ls))
    want_vu = (datetime.fromisoformat(IDS["check_a"]).date() + timedelta(days=365)).isoformat()
    check("AC1 valid_until=签到日+365", ls.get("T_TRACK_A", {}).get("valid_until") == want_vu,
          "got %s want %s" % (ls.get("T_TRACK_A", {}).get("valid_until"), want_vu))
    t_track_id = ls.get("T_TRACK_A", {}).get("id")

    # AC2：完成课B（与课A共享 T_TRACK_A）
    post("/records/%s/complete" % IDS["r_b1"])
    st = state()
    ls = links(st)
    check("AC2 共享标签未新增行", ls.get("T_TRACK_A", {}).get("id") == t_track_id,
          "id 变了：%s → %s" % (t_track_id, ls.get("T_TRACK_A", {}).get("id")))
    check("AC2 共享标签 valid_until 被延长",
          ls.get("T_TRACK_A", {}).get("valid_until") > want_vu,
          "got %s" % ls.get("T_TRACK_A", {}).get("valid_until"))
    check("AC2 课B 新标签落库", "T_INT_2" in ls, "got %s" % sorted(ls))
    check("AC2 标签总数 3", len(st["tag_links"]) == 3, "got %d" % len(st["tag_links"]))
    check("AC2 互动总数 2", len(st["interactions"]) == 2, "got %d" % len(st["interactions"]))

    # AC3：关闭个性化推荐的会员（c_m2）
    n_int, n_link = len(st["interactions"]), len(st["tag_links"])
    post("/records/%s/complete" % IDS["r_a2"])
    st = state()
    check("AC3 不产生 tag_link", len(st["tag_links"]) == n_link,
          "links %d → %d" % (n_link, len(st["tag_links"])))
    check("AC3 该会员无任何标签",
          all(t["target_id"] != IDS["c_m2"] for t in st["tag_links"]), "出现了 c_m2 的标签")
    check("AC3 互动仍写入", len(st["interactions"]) == n_int + 1,
          "interactions %d → %d" % (n_int, len(st["interactions"])))

    # AC4：撤销课A 的签到
    r = post("/records/%s/revoke" % IDS["r_a1"])
    check("AC4 revoke 返回 200", r.status_code == 200, "status=%s %s" % (r.status_code, r.text[:100]))
    st = state()
    ls = links(st)
    rec_json = get("/records/%s" % IDS["r_a1"]).json()
    iid = rec_json.get("crm_interaction_id")
    check("AC4 互动被撤销",
          any(i["id"] == iid and i["reversed"] for i in st["interactions"]),
          "interaction_id=%s 未 reversed" % iid)
    check("AC4 仅本课标签被删（T_INT_1）", "T_INT_1" not in ls, "got %s" % sorted(ls))
    check("AC4 共享标签保留（T_TRACK_A）", "T_TRACK_A" in ls, "got %s" % sorted(ls))
    check("AC4 共享标签只剩课B 来源",
          ls.get("T_TRACK_A", {}).get("source_course_nos") == ["ACAD-B"],
          "got %s" % ls.get("T_TRACK_A", {}).get("source_course_nos"))

    # 边界
    check("E1 重复 complete 409", post("/records/%s/complete" % IDS["r_a1"]).status_code == 409)
    r2 = post("/records/%s/revoke" % IDS["r_a1"])
    ok_idem = r2.status_code == 200 and r2.json().get("status") == "already_revoked" and r2.json().get("revoked") is False
    check("E2 重复 revoke 幂等（200 already_revoked）", ok_idem,
          "status=%s body=%s" % (r2.status_code, r2.text[:100]))
    check("E3 未知记录 404", post("/records/nope/complete").status_code == 404)
    rr = get("/records/%s" % IDS["r_a1"])
    check("E4 记录状态 revoked", rr.status_code == 200 and rr.json()["status"] == "revoked",
          rr.text[:120])
    check("E5 未知记录查询 404", get("/records/nope").status_code == 404)
    # 租户隔离：换 org 读同一条记录应 404
    other = requests.get(BASE + "/records/%s" % IDS["r_b1"], headers={"X-Org-Id": "org_other"}, timeout=10)
    check("E6 跨租户读记录 404", other.status_code == 404, "status=%s" % other.status_code)

    print("%-40s %s" % ("用例", "结果"))
    fails = 0
    for ok, tag, why in ROWS:
        if not ok:
            fails += 1
        print("%-40s %s  %s" % (tag, "PASS" if ok else "FAIL", why if not ok else ""))
    print("\n合计 %d 条，FAIL=%d" % (len(ROWS), fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
