"""docs/api-accounts.html"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context, get_providers
from app.core.errors import AppError
from app.core.i18n import range_bounds
from app.schemas.accounts import (
    AccountCreateIn,
    AccountListOut,
    AccountOut,
    AccountSummaryOut,
    AccountUpdateIn,
    CashFlowIn,
    CashFlowListOut,
    CashFlowOut,
)
from app.services import account_service

router = APIRouter(tags=["accounts"])

_DIRECTION_WHITELIST = {"deposit", "withdraw"}


@router.get("/account", response_model=AccountOut)
def get_account(ctx: RequestContext = Depends(get_context), providers=Depends(get_providers)) -> dict:
    return account_service.get_account(ctx.db, ctx.account_id, ctx.now, price_provider=providers.price)


@router.get("/accounts", response_model=AccountListOut)
def list_accounts(ctx: RequestContext = Depends(get_context)) -> dict:
    return account_service.list_accounts(ctx.db, ctx.user_id, ctx.account_id)


@router.post("/accounts", response_model=AccountSummaryOut, status_code=201)
def create_account(body: AccountCreateIn, ctx: RequestContext = Depends(get_context)) -> dict:
    return account_service.create_account(
        ctx.db, ctx.user_id, name=body.name, base_currency=body.base_currency,
        initial_capital=body.initial_capital, active_account_id=ctx.account_id, now=ctx.now,
    )


@router.patch("/accounts/{account_id}", response_model=AccountSummaryOut)
def update_account(
    account_id: str, body: AccountUpdateIn, ctx: RequestContext = Depends(get_context),
) -> dict:
    return account_service.update_account(
        ctx.db, ctx.user_id, account_id, name=body.name, base_currency=body.base_currency,
        initial_capital=body.initial_capital, active_account_id=ctx.account_id,
    )


@router.delete("/accounts/{account_id}", status_code=204, response_model=None)
def delete_account(account_id: str, ctx: RequestContext = Depends(get_context)) -> None:
    account_service.delete_account(ctx.db, ctx.user_id, account_id, ctx.account_id, ctx.now)


@router.get("/cash-flows", response_model=CashFlowListOut)
def list_cash_flows(
    direction: str | None = Query(default=None),
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200, alias="pageSize"),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    if direction is not None and direction not in _DIRECTION_WHITELIST:
        raise AppError("validation_failed", 422, field="direction", message=f"unknown direction {direction}")
    from_utc, to_utc = (None, None)
    if from_ or to:
        from_utc, to_utc = range_bounds(from_, to, ctx.tz, default_days=9999, today=ctx.now.astimezone(ctx.tz).date())
    return account_service.list_cash_flows(
        ctx.db, ctx.account_id, direction=direction, from_utc=from_utc, to_utc=to_utc,
        page=page, page_size=page_size,
    )


@router.post("/cash-flows", response_model=CashFlowOut, status_code=201)
def create_cash_flow(body: CashFlowIn, ctx: RequestContext = Depends(get_context)) -> dict:
    return account_service.create_cash_flow(
        ctx.db, ctx.account_id, occurred_at=body.occurred_at, direction=body.direction,
        amount=body.amount, note=body.note, now=ctx.now,
    )


@router.put("/cash-flows/{flow_id}", response_model=CashFlowOut)
def update_cash_flow(flow_id: str, body: CashFlowIn, ctx: RequestContext = Depends(get_context)) -> dict:
    return account_service.update_cash_flow(
        ctx.db, ctx.account_id, flow_id, occurred_at=body.occurred_at, direction=body.direction,
        amount=body.amount, note=body.note, now=ctx.now,
    )


@router.delete("/cash-flows/{flow_id}", status_code=204, response_model=None)
def delete_cash_flow(flow_id: str, ctx: RequestContext = Depends(get_context)) -> None:
    account_service.delete_cash_flow(ctx.db, ctx.account_id, flow_id)
