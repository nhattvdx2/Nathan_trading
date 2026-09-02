"""Nhận định thị trường — docs/api-market.html."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context
from app.schemas.market_outlook import (
    MarketOutlookCreate,
    MarketOutlookListOut,
    MarketOutlookOut,
    MarketOutlookPatch,
    Validity,
)
from app.services import market_outlook_service

router = APIRouter(prefix="/market-outlooks", tags=["market-outlooks"])


@router.get("", response_model=MarketOutlookListOut)
def list_market_outlooks(
    status: Validity = Query(default="active"),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    if status == "expired":
        return {"items": market_outlook_service.expired(ctx.db, ctx.account_id)}
    return {"items": market_outlook_service.active(ctx.db, ctx.account_id)}


@router.post("", response_model=MarketOutlookOut, status_code=201)
def create_market_outlook(
    body: MarketOutlookCreate, ctx: RequestContext = Depends(get_context)
) -> dict:
    return market_outlook_service.create(ctx.db, ctx.account_id, body.model_dump(), ctx.now, ctx.tz)


@router.patch("/{outlook_id}", response_model=MarketOutlookOut)
def update_market_outlook(
    outlook_id: str, body: MarketOutlookPatch, ctx: RequestContext = Depends(get_context)
) -> dict:
    fields = body.model_dump(exclude_unset=True)
    return market_outlook_service.update(ctx.db, ctx.account_id, outlook_id, fields, ctx.now)


@router.post("/{outlook_id}/invalidate", response_model=MarketOutlookOut)
def invalidate_market_outlook(
    outlook_id: str, ctx: RequestContext = Depends(get_context)
) -> dict:
    return market_outlook_service.invalidate(ctx.db, ctx.account_id, outlook_id, ctx.now)


@router.post("/{outlook_id}/reactivate", response_model=MarketOutlookOut)
def reactivate_market_outlook(
    outlook_id: str, ctx: RequestContext = Depends(get_context)
) -> dict:
    return market_outlook_service.reactivate(ctx.db, ctx.account_id, outlook_id, ctx.now)


@router.delete("/{outlook_id}", status_code=204, response_model=None)
def delete_market_outlook(outlook_id: str, ctx: RequestContext = Depends(get_context)) -> None:
    market_outlook_service.delete(ctx.db, ctx.account_id, outlook_id)
