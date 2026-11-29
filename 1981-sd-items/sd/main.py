"""应用入口。"""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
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


@app.exception_handler(RequestValidationError)
async def _on_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    """请求体校验失败统一成 422 结构体。

    默认处理器会把原始 input 原样塞进响应，遇到 NaN / Infinity 时 JSONResponse
    序列化失败，反而变成 500 —— 这里只回 field / code / message 三个字段。
    """
    errs = []
    for e in exc.errors():
        loc = [str(x) for x in e.get("loc", ()) if x != "body"]
        errs.append({
            "field": ".".join(loc) or "body",
            "code": e.get("type", "invalid"),
            "message": e.get("msg", ""),
        })
    return JSONResponse(status_code=422, content={"code": "validation_error", "errors": errs})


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
