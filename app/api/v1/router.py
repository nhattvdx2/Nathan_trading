"""Gom mọi router con dưới tiền tố /api/v1."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import (
    accounts,
    auth,
    market,
    market_outlooks,
    overview,
    plans,
    reports,
    settings,
    strategy_notes,
    symbols,
    trades,
)

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(auth.router)
api_router.include_router(settings.router)
api_router.include_router(symbols.router)
api_router.include_router(accounts.router)
api_router.include_router(plans.router)
api_router.include_router(trades.router)
api_router.include_router(overview.router)
api_router.include_router(reports.router)
api_router.include_router(market.router)
api_router.include_router(market_outlooks.router)
api_router.include_router(strategy_notes.router)
