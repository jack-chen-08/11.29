"""FastAPI 应用入口。

启动：DATABASE_URL=... uvicorn app.main:app --host 127.0.0.1 --port 8209
"""
from __future__ import annotations

from fastapi import FastAPI

from .routers import roster

app = FastAPI(
    title="学院 · 课期报名名单与出勤统计",
    version="1.0.0",
    description=(
        "课期报名名单、出勤统计与手机号明文查看（含审计留痕）。"
        "身份与数据范围来自 S2-IAM，审计落地 S2-AUDIT，报名状态与活动模块批量校准。"
    ),
)

app.include_router(roster.router)


@app.get("/healthz", tags=["运维"], summary="健康检查")
def healthz() -> dict[str, str]:
    return {"status": "ok"}
