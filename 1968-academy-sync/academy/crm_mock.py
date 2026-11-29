"""CRM 接口 mock（交付物之一）。

真实 CRM（S2-CRM）就绪后，把本模块替换成 HTTP 客户端即可：
接口签名与字段名一一对应，见 README「对接点」。mock 把每次调用记进 `calls`，
测试直接断言「收到几条互动、几条标签」，不依赖数据库表。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any


@dataclass
class Interaction:
    id: str
    company_id: str
    contact_id: str
    type: str
    channel: str
    occurred_at: datetime
    summary: str
    related_object: dict[str, Any]
    reversed: bool = False


@dataclass
class TagLink:
    id: str
    target_type: str
    target_id: str
    tag_code: str
    tag_kind: str
    source: str
    confidence: float
    evidence: str
    review_status: str
    valid_until: date
    source_course_nos: list[str] = field(default_factory=list)


class CrmMock:
    """内存版 CRM：互动记录 + 标签关系。"""

    def __init__(self) -> None:
        self.interactions: dict[str, Interaction] = {}
        self.tag_links: dict[str, TagLink] = {}
        self.calls: list[dict[str, Any]] = []
        self._seq = 0

    def _next(self, prefix: str) -> str:
        self._seq += 1
        return "%s_%06d" % (prefix, self._seq)

    # ---- 互动记录 ----
    def create_interaction(
        self,
        company_id: str,
        contact_id: str,
        occurred_at: datetime,
        summary: str,
        related_object: dict[str, Any],
        type: str = "活动",
        channel: str = "系统生成",
    ) -> Interaction:
        row = Interaction(
            id=self._next("itc"),
            company_id=company_id,
            contact_id=contact_id,
            type=type,
            channel=channel,
            occurred_at=occurred_at,
            summary=summary,
            related_object=related_object,
        )
        self.interactions[row.id] = row
        self.calls.append({"op": "create_interaction", "id": row.id, "summary": summary})
        return row

    def revoke_interaction(self, interaction_id: str) -> Interaction:
        row = self.interactions[interaction_id]
        row.reversed = True
        self.calls.append({"op": "revoke_interaction", "id": interaction_id})
        return row

    # ---- 标签关系 ----
    def find_tag_link(self, target_type: str, target_id: str, tag_code: str) -> TagLink | None:
        for link in self.tag_links.values():
            if link.target_type == target_type and link.target_id == target_id and link.tag_code == tag_code:
                return link
        return None

    def upsert_tag_link(
        self,
        target_type: str,
        target_id: str,
        tag_code: str,
        tag_kind: str,
        evidence: str,
        valid_until: date,
        course_no: str,
    ) -> tuple[TagLink, str]:
        """已存在则只延长 valid_until（并记下第二个来源课程），返回 (link, action)。"""
        link = self.find_tag_link(target_type, target_id, tag_code)
        if link is None:
            link = TagLink(
                id=self._next("tag"),
                target_type=target_type,
                target_id=target_id,
                tag_code=tag_code,
                tag_kind=tag_kind,
                source="行为",
                confidence=1.0,
                evidence=evidence,
                review_status="已确认",
                valid_until=valid_until,
                source_course_nos=[course_no],
            )
            self.tag_links[link.id] = link
            self.calls.append({"op": "create_tag_link", "id": link.id, "tag": tag_code, "target": target_id})
            return link, "created"

        if valid_until > link.valid_until:
            link.valid_until = valid_until
        if course_no not in link.source_course_nos:
            link.source_course_nos.append(course_no)
        self.calls.append({"op": "extend_tag_link", "id": link.id, "tag": tag_code, "target": target_id})
        return link, "extended"

    def remove_course_from_tag_link(self, link_id: str, course_no: str) -> str:
        """移除某门课的来源；来源空了才真正删除。"""
        link = self.tag_links[link_id]
        if course_no in link.source_course_nos:
            link.source_course_nos.remove(course_no)
        if link.source_course_nos:
            self.calls.append({"op": "detach_tag_link", "id": link_id, "course": course_no})
            return "detached"
        del self.tag_links[link_id]
        self.calls.append({"op": "delete_tag_link", "id": link_id, "course": course_no})
        return "deleted"

    # ---- 断言辅助 ----
    def ops(self, op: str) -> list[dict[str, Any]]:
        return [c for c in self.calls if c["op"] == op]

    def active_links(self) -> list[TagLink]:
        return list(self.tag_links.values())
