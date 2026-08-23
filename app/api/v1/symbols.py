"""docs/api-symbols.html"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context
from app.schemas.symbols import QuoteIn, QuoteListOut, QuoteOut, SymbolListOut
from app.services import symbol_service

router = APIRouter(tags=["symbols"])


@router.get("/symbols", response_model=SymbolListOut)
def list_symbols(
    active: bool = Query(default=True), ctx: RequestContext = Depends(get_context)
) -> dict:
    return {"items": symbol_service.list_symbols(ctx.db, ctx.locale, active_only=active)}


@router.get("/quotes", response_model=QuoteListOut)
def list_quotes(ctx: RequestContext = Depends(get_context)) -> dict:
    return symbol_service.list_quotes(ctx.db, ctx.now)


@router.put("/quotes/{symbol_code:path}", response_model=QuoteOut)
def upsert_quote(symbol_code: str, body: QuoteIn, ctx: RequestContext = Depends(get_context)) -> dict:
    # symbol_code chứa dấu '/' thật (XAU/USD) — dùng converter :path để giữ
    # nguyên toàn bộ đoạn sau /quotes/ làm một tham số, không tách thành hai.
    return symbol_service.upsert_quote(
        ctx.db, symbol_code=symbol_code, mid=body.mid, bid=body.bid, ask=body.ask, now=ctx.now
    )
