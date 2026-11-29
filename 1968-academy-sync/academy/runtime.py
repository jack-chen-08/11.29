"""进程内共享的 CRM 客户端（集成时换成真实 HTTP 客户端）。"""
from __future__ import annotations

from .crm_mock import CrmMock

crm = CrmMock()


def reset_crm() -> CrmMock:
    """测试与演示用：换一个新的 mock。"""
    global crm
    crm = CrmMock()
    return crm
