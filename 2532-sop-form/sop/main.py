"""FastAPI 应用入口。"""
from __future__ import annotations

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from .api import router
from .db import init_db
from .objects import ObjectStore, RefObject
from .storage import FileStore
from .taxonomy import DictEntry, TaxonomyStore


def _seed_taxonomy() -> TaxonomyStore:
    tax = TaxonomyStore()
    for v, label in [("mfg", "制造业"), ("retail", "零售"), ("logistics", "物流")]:
        tax.add("industry", DictEntry(v, label))
    tax.add("industry", DictEntry("mining", "采矿（已停用）", status="disabled"))
    for v, label in [("ai", "人工智能"), ("esg", "ESG")]:
        tax.add("interest", DictEntry(v, label))
    tax.add("interest", DictEntry("metaverse", "元宇宙（已停用）", status="disabled"))
    return tax


def create_app() -> FastAPI:
    app = FastAPI(title="SOP 步骤输出表单", version="1.0.0")
    app.state.taxonomy = _seed_taxonomy()
    app.state.objects = ObjectStore([
        RefObject("company", "c_001", "示范科技（虚构）"),
        RefObject("company", "c_002", "示范物流（虚构）", visible_to={"u_demo"}),
        RefObject("company", "c_hidden_only", "仅他组可见企业（虚构）", visible_to={"u_other"}),
        RefObject("contact", "p_001", "张三（虚构）"),
        RefObject("activity", "a_001", "春季对接会（虚构）"),
        RefObject("opportunity", "o_001", "商机 A（虚构）"),
    ])
    app.state.storage = FileStore()
    app.include_router(router)

    @app.exception_handler(RequestValidationError)
    def _on_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        """请求体结构错误也统一成 {field, code, message}，不让 FastAPI 原生 detail 漏出去。"""
        errors = []
        for err in exc.errors():
            loc = [str(x) for x in err.get("loc", []) if x != "body"]
            field = ".".join(loc) or "payload"
            code = "required" if err.get("type") == "missing" else "invalid_type"
            errors.append({"field": field, "code": code, "message": err.get("msg", "请求体格式错误")})
        return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            content={"valid": False, "errors": errors})

    @app.get("/healthz")
    def healthz() -> dict:
        return {"status": "ok"}

    return app


app = create_app()
init_db()
