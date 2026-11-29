"""活动模块批量报名状态接口（依赖 S3-MINI 活动侧，本单先用 mock）。

对接点：生产环境把 ACTIVITY_CLIENT 设为 http 并提供 ACTIVITY_MODULE_BASE_URL，
HTTP 实现的请求/响应契约见 HttpActivityClient.fetch_batch_states 的注释。
"""
from __future__ import annotations

import uuid
from typing import Protocol

import httpx

from .config import load_settings


class ActivityClient(Protocol):
    def fetch_batch_states(
        self, org_id: uuid.UUID, session_id: uuid.UUID, external_ids: list[str]
    ) -> dict[str, str]:
        """返回 {external_id: 活动模块侧报名状态}；未命中的 id 不出现在结果里。"""
        ...


class MockActivityClient:
    """本地 mock：默认不改动任何状态，可用 overrides 指定返回。

    生产前由 S3-MINI 活动模块替换；接口契约与 HttpActivityClient 一致。
    """

    def __init__(self, overrides: dict[str, str] | None = None) -> None:
        self._overrides = dict(overrides or {})
        self.calls: list[dict] = []

    def set_overrides(self, overrides: dict[str, str]) -> None:
        self._overrides = dict(overrides)

    def fetch_batch_states(
        self, org_id: uuid.UUID, session_id: uuid.UUID, external_ids: list[str]
    ) -> dict[str, str]:
        self.calls.append(
            {
                "org_id": str(org_id),
                "session_id": str(session_id),
                "external_ids": list(external_ids),
            }
        )
        return {
            eid: state
            for eid, state in self._overrides.items()
            if eid in set(external_ids)
        }


class HttpActivityClient:
    """真实活动模块 client。

    请求：POST {base}/internal/v1/activity/enrollments/batch-status
      {"org_id": "...", "session_id": "...", "external_ids": ["...", ...]}
    响应：{"items": [{"external_id": "...", "status": "registered"}, ...]}
    """

    def __init__(self, base_url: str, timeout: float = 3.0) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout

    def fetch_batch_states(
        self, org_id: uuid.UUID, session_id: uuid.UUID, external_ids: list[str]
    ) -> dict[str, str]:
        if not external_ids:
            return {}
        resp = httpx.post(
            f"{self._base_url}/internal/v1/activity/enrollments/batch-status",
            json={
                "org_id": str(org_id),
                "session_id": str(session_id),
                "external_ids": external_ids,
            },
            timeout=self._timeout,
        )
        resp.raise_for_status()
        items = resp.json().get("items", [])
        return {
            item["external_id"]: item["status"]
            for item in items
            if item.get("external_id") and item.get("status")
        }


_default_client: ActivityClient | None = None


def get_activity_client() -> ActivityClient:
    """进程内单例；测试可通过 app.dependency_overrides 替换为带 overrides 的 mock。"""
    global _default_client
    if _default_client is None:
        settings = load_settings()
        if settings.activity_client == "http":
            if not settings.activity_base_url:
                raise RuntimeError(
                    "ACTIVITY_CLIENT=http 时必须设置 ACTIVITY_MODULE_BASE_URL"
                )
            _default_client = HttpActivityClient(
                settings.activity_base_url, settings.activity_timeout_seconds
            )
        else:
            _default_client = MockActivityClient()
    return _default_client


def reset_default_client() -> None:
    """测试用：清掉单例。"""
    global _default_client
    _default_client = None
