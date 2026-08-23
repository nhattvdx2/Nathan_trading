"""docs/api-overview.html"""

from __future__ import annotations

from fastapi import APIRouter, Depends

from app.api.deps import RequestContext, get_context, get_providers
from app.schemas.overview import OverviewOut
from app.services import overview_service

router = APIRouter(tags=["overview"])


@router.get("/overview", response_model=OverviewOut)
def get_overview(ctx: RequestContext = Depends(get_context), providers=Depends(get_providers)) -> dict:
    return overview_service.get_overview(
        ctx.db, ctx.account_id, ctx.locale, ctx.tz, ctx.now, provider=providers.ai
    )
