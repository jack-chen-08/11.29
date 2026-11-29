"""应用入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from .api import router
from .db import init_db
from .errors import Forbidden, InvalidTransition, NotFound


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="供需条目编辑接口（S3-MATCH-002）",
    version="1.0.0",
    description="供需条目的新建、编辑、状态流转与筛选查询。",
    lifespan=lifespan,
)
app.include_router(router)


@app.exception_handler(InvalidTransition)
async def _invalid_transition(request: Request, exc: InvalidTransition):
    return JSONResponse(status_code=409, content=exc.to_dict())


@app.exception_handler(Forbidden)
async def _forbidden(request: Request, exc: Forbidden):
    return JSONResponse(status_code=403, content={"detail": str(exc), "code": "forbidden"})


@app.exception_handler(NotFound)
async def _not_found(request: Request, exc: NotFound):
    return JSONResponse(status_code=404, content={"detail": "条目不存在", "code": "not_found"})


@app.get("/healthz")
def healthz():
    return {"status": "ok"}
