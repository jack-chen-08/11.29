"""领域异常：全部由 API 层映射成固定 HTTP 状态码。"""
from __future__ import annotations


class InvalidTransition(Exception):
    """非法状态流转 —— HTTP 409。"""

    def __init__(self, current: str, action: str) -> None:
        self.current = current
        self.action = action
        super().__init__("状态 %s 不允许执行 %s" % (current, action))

    def to_dict(self) -> dict:
        from .state_machine import allowed_actions

        return {
            "detail": str(self),
            "code": "invalid_transition",
            "current_status": self.current,
            "action": self.action,
            "allowed_actions": allowed_actions(self.current),
        }


class Forbidden(Exception):
    """角色不具备该操作权限 —— HTTP 403。"""

    def __init__(self, message: str = "当前账号无权执行该操作") -> None:
        super().__init__(message)


class NotFound(Exception):
    """对象不存在或已软删除 —— HTTP 404。"""
