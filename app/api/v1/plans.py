"""docs/api-plans.html"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context
from app.schemas.plans import ActivateOut, PlanCreate, PlanListOut, PlanOut, PlanPatch
from app.services import plan_service

router = APIRouter(prefix="/plans", tags=["plans"])


@router.get("", response_model=PlanListOut)
def list_plans(
    timeframe: str | None = Query(default=None),
    status: str | None = Query(default=None),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    return {"items": plan_service.list_plans(ctx.db, ctx.account_id, timeframe=timeframe, status=status)}


@router.get("/{plan_id}", response_model=PlanOut)
def get_plan(plan_id: str, ctx: RequestContext = Depends(get_context)) -> dict:
    return plan_service.get(ctx.db, ctx.account_id, plan_id)


@router.post("", response_model=PlanOut, status_code=201)
def create_plan(body: PlanCreate, ctx: RequestContext = Depends(get_context)) -> dict:
    return plan_service.create(ctx.db, ctx.account_id, body.model_dump(), ctx.now)


@router.patch("/{plan_id}", response_model=PlanOut)
def patch_plan(plan_id: str, body: PlanPatch, ctx: RequestContext = Depends(get_context)) -> dict:
    fields = body.model_dump(exclude_unset=True)
    return plan_service.patch(ctx.db, ctx.account_id, plan_id, fields, ctx.now)


@router.post("/{plan_id}/activate", response_model=ActivateOut)
def activate_plan(plan_id: str, ctx: RequestContext = Depends(get_context)) -> dict:
    return plan_service.activate(ctx.db, ctx.account_id, plan_id, ctx.now)


@router.delete("/{plan_id}", status_code=204, response_model=None)
def delete_plan(plan_id: str, ctx: RequestContext = Depends(get_context)) -> None:
    plan_service.delete(ctx.db, ctx.account_id, plan_id)
