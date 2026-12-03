"""多站合审接口：范围预览、原单提交、分站回执、原单继续提交、报告详情聚合。

路由前缀 /api/joint-review 必须先于通用资源路由 /api/{module} 注册，
否则 /api/joint-review/applications 会被当成 module=joint-review 的资源请求。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.joint_review import joint_review_service

router = APIRouter(prefix="/api/joint-review", tags=["多站合审"])


class CreateApplicationPayload(BaseModel):
    code: str | None = Field(default=None, description="合审申请单号，场景单号如 bio_m22；留空自动生成")
    sea_area: str
    period: str
    reviewer: str | None = "审核员"
    preparer: str | None = None
    report_id: int | None = None
    remark: str | None = None


class AcceptPayload(BaseModel):
    mode: str = "station"  # station=分站初审回执；sheet=按合审单整体受理
    station: str | None = None
    actor: str | None = None
    note: str | None = None


class ContinuePayload(BaseModel):
    actor: str | None = None
    note: str | None = None


@router.get("/options")
def joint_options() -> dict[str, Any]:
    """发起合审表单的海区/站点/监测期选项。"""
    return joint_review_service.options()


@router.get("/scope")
def joint_scope(sea_area: str, period: str) -> dict[str, Any]:
    """预览所选海区、监测期实际可合审的站点评估，以及被排除的异期记录。"""
    result = joint_review_service.scope_preview(sea_area, period)
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("message", "范围推导失败"))
    return result


@router.post("/applications")
def create_application(payload: CreateApplicationPayload) -> dict[str, Any]:
    app, message = joint_review_service.create_application(payload.model_dump())
    if app is None:
        # 业务校验失败（范围不符、重复原单等）：沿用系统 ActionResult 约定返回 ok=False。
        return {"ok": False, "message": message, "application": None}
    return {"ok": True, "message": message, "application": app}


@router.get("/applications")
def list_applications(report_id: int | None = None, sea_area: str | None = None) -> dict[str, Any]:
    items = joint_review_service.list_applications(report_id=report_id, sea_area=sea_area)
    return {"ok": True, "items": items, "total": len(items)}


@router.get("/applications/{code}")
def get_application(code: str) -> dict[str, Any]:
    detail = joint_review_service.application_detail(code)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"合审申请 {code} 不存在")
    return {"ok": True, "application": detail}


@router.post("/applications/{code}/accept")
def accept_application(code: str, payload: AcceptPayload) -> dict[str, Any]:
    if payload.mode == "sheet":
        app, message = joint_review_service.accept_sheet(
            code, actor=payload.actor, note=payload.note)
    else:
        if not payload.station:
            return {"ok": False, "message": "分站初审受理必须指定站点", "application": None}
        app, message = joint_review_service.accept_station(
            code, payload.station, actor=payload.actor, note=payload.note)
    if app is None:
        return {"ok": False, "message": message, "application": None}
    return {"ok": True, "message": message, "application": joint_review_service.application_detail(code)}


@router.post("/applications/{code}/continue")
def continue_application(code: str, payload: ContinuePayload) -> dict[str, Any]:
    app, message = joint_review_service.continue_application(
        code, actor=payload.actor, note=payload.note)
    if app is None:
        return {"ok": False, "message": message, "application": None}
    return {"ok": True, "message": message, "application": joint_review_service.application_detail(code)}


@router.get("/reports/{report_id}/detail")
def report_joint_detail(report_id: int) -> dict[str, Any]:
    detail = joint_review_service.report_detail(report_id)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"评价报告 {report_id} 不存在")
    return {"ok": True, **detail}
