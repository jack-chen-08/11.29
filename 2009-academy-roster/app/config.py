"""运行期配置。

按平台统一技术约定：配置与密钥只从环境变量读取，不落代码、不落仓库。
"""
from __future__ import annotations

import os
from dataclasses import dataclass


class ConfigError(RuntimeError):
    """缺少必需的环境变量。"""


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise ConfigError(f"环境变量 {name} 未设置。请参照 .env.example 配置后再启动。")
    return value


@dataclass(frozen=True)
class Settings:
    database_url: str
    app_env: str
    activity_base_url: str | None
    activity_client: str
    activity_timeout_seconds: float

    @property
    def allow_debug_principal(self) -> bool:
        """仅在 test/dev 下允许用请求头注入当前用户（生产走 S2-IAM）。"""
        return self.app_env in {"test", "dev", "local"}


def load_settings() -> Settings:
    return Settings(
        database_url=_required("DATABASE_URL"),
        app_env=os.environ.get("APP_ENV", "test"),
        activity_base_url=os.environ.get("ACTIVITY_MODULE_BASE_URL") or None,
        activity_client=os.environ.get("ACTIVITY_CLIENT", "mock"),
        activity_timeout_seconds=float(os.environ.get("ACTIVITY_MODULE_TIMEOUT", "3")),
    )
