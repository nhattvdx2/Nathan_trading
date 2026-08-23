"""docs/api-reports.html"""

from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context
from app.schemas.reports import ReportOut
from app.services import report_service

router = APIRouter(tags=["reports"])


@router.get("/reports", response_model=ReportOut)
def get_report(
    timeframe: str = Query(default="month"),
    from_: date | None = Query(default=None, alias="from"),
    to: date | None = Query(default=None),
    ctx: RequestContext = Depends(get_context),
) -> dict:
    from app.core.errors import AppError

    if timeframe not in report_service.TIMEFRAMES:
        raise AppError("validation_failed", 422, field="timeframe", message=f"unknown timeframe {timeframe}")

    return report_service.get_report(
        ctx.db, ctx.account_id, timeframe=timeframe, from_day=from_, to_day=to, tz=ctx.tz, now=ctx.now
    )
