"""docs/api-trades.html

GET /trades đổi hẳn hình dạng response theo status=open|closed — xem
docs/api-trades.html § Lệnh đang mở. response_model để trống ở những route có
hình dạng thay đổi vì FastAPI không tả được union hai hình dạng bằng cùng một
model; các route đó tự chọn schema đúng và gọi model_dump(by_alias=True) để
không rơi mất bước chuyển camelCase mà response_model thường lo cho ta.
"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context, get_providers
from app.schemas.trades import (
    ClosedTradeOut,
    InitialTradeListOut,
    OpenTradeListOut,
    OpenTradeOut,
    TradeCloseIn,
    TradeListOut,
    TradeOpenIn,
    TradePatch,
)
from app.services import trade_service

router = APIRouter(prefix="/trades", tags=["trades"])

_SORT_WHITELIST = {"closedAt", "openedAt", "pnl"}


def _shape_single(result: dict) -> dict:
    model = ClosedTradeOut if "closed_at" in result else OpenTradeOut
    return model.model_validate(result).model_dump(by_alias=True)


@router.get("", response_model=None)
def list_trades(
    status: str = Query(default="closed"),
    force: bool = Query(default=False),
    result: str | None = Query(default=None),
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = Query(default=None),
    symbol_code: str | None = Query(default=None, alias="symbolCode"),
    plan_id: str | None = Query(default=None, alias="planId"),
    sort: str = Query(default="closedAt"),
    dir: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200, alias="pageSize"),
    ctx: RequestContext = Depends(get_context),
    providers=Depends(get_providers),
) -> dict:
    if status == "open":
        shaped = trade_service.list_open(
            ctx.db, ctx.account_id, ctx.now, price_provider=providers.price, force_refresh=force,
        )
        return OpenTradeListOut.model_validate(shaped).model_dump(by_alias=True)

    from app.core.errors import AppError

    if sort not in _SORT_WHITELIST:
        raise AppError("validation_failed", 422, field="sort", message=f"unknown sort {sort}")

    shaped = trade_service.list_closed(
        ctx.db, ctx.account_id, result=result, from_day=from_, to_day=to,
        symbol_code=symbol_code, plan_id=plan_id, sort=sort, direction=dir,
        page=page, page_size=page_size, tz=ctx.tz, today=ctx.now.astimezone(ctx.tz).date(),
    )
    return TradeListOut.model_validate(shaped).model_dump(by_alias=True)


@router.get("/initial", response_model=InitialTradeListOut)
def list_initial_trades(ctx: RequestContext = Depends(get_context)) -> dict:
    """Nguồn cho ô chọn "lệnh cha" — khai báo TRƯỚC /{trade_id} để FastAPI không

    khớp nhầm "initial" thành một trade_id.
    """
    return trade_service.list_initial_trades(ctx.db, ctx.account_id)


@router.get("/entered-today", response_model=None)
def list_entered_today(ctx: RequestContext = Depends(get_context)) -> dict:
    """Popup chi tiết của thẻ "LỆNH ĐÃ VÀO" ở Tổng quan — khai báo TRƯỚC

    /{trade_id} để FastAPI không khớp nhầm "entered-today" thành trade_id.
    """
    shaped = trade_service.list_entered_today(ctx.db, ctx.account_id, ctx.tz, ctx.now)
    return {
        "items": [_shape_single(item) for item in shaped["items"]],
        "since": shaped["since"],
    }


@router.get("/{trade_id}", response_model=None)
def get_trade(trade_id: str, ctx: RequestContext = Depends(get_context)) -> dict:
    return _shape_single(trade_service.get_open_or_closed(ctx.db, ctx.account_id, trade_id))


@router.post("", response_model=None, status_code=201)
def open_trade(body: TradeOpenIn, ctx: RequestContext = Depends(get_context)) -> dict:
    result = trade_service.open_trade(ctx.db, ctx.account_id, body.model_dump(), ctx.now)
    return _shape_single(result)


@router.put("/{trade_id}/close", response_model=ClosedTradeOut)
def close_trade(trade_id: str, body: TradeCloseIn, ctx: RequestContext = Depends(get_context)) -> dict:
    return trade_service.close_trade(ctx.db, ctx.account_id, trade_id, body.model_dump(), ctx.now)


@router.patch("/{trade_id}", response_model=None)
def patch_trade(trade_id: str, body: TradePatch, ctx: RequestContext = Depends(get_context)) -> dict:
    fields = body.model_dump(exclude_unset=True)
    return _shape_single(trade_service.patch_trade(ctx.db, ctx.account_id, trade_id, fields))


@router.delete("/{trade_id}", status_code=204, response_model=None)
def delete_trade(trade_id: str, ctx: RequestContext = Depends(get_context)) -> None:
    trade_service.delete_trade(ctx.db, ctx.account_id, trade_id)
