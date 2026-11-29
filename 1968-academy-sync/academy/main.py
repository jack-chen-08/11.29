"""应用入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI

from .api import router
from .db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="学习记录写入会员档案（S6-ACAD-027）",
    version="1.0.0",
    description="completed 事件 → CRM 互动记录 + 行为标签；签到撤销时回退。",
    lifespan=lifespan,
)
app.include_router(router)


@app.get("/healthz")
def healthz():
    return {"status": "ok"}
