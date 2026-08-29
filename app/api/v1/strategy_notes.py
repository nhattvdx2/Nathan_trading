"""Chiến lược giao dịch + bài học kinh nghiệm."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from app.api.deps import RequestContext, get_context
from app.schemas.strategy_note import (
    StrategyNoteCreate,
    StrategyNoteKind,
    StrategyNoteListOut,
    StrategyNoteOut,
    StrategyNotePatch,
)
from app.services import strategy_note_service

router = APIRouter(prefix="/strategy-notes", tags=["strategy-notes"])


@router.get("", response_model=StrategyNoteListOut)
def list_strategy_notes(
    kind: StrategyNoteKind = Query(...), ctx: RequestContext = Depends(get_context)
) -> dict:
    return {"items": strategy_note_service.list_notes(ctx.db, ctx.account_id, kind)}


@router.post("", response_model=StrategyNoteOut, status_code=201)
def create_strategy_note(
    body: StrategyNoteCreate, ctx: RequestContext = Depends(get_context)
) -> dict:
    return strategy_note_service.create(ctx.db, ctx.account_id, body.model_dump(), ctx.now)


@router.patch("/{note_id}", response_model=StrategyNoteOut)
def update_strategy_note(
    note_id: str, body: StrategyNotePatch, ctx: RequestContext = Depends(get_context)
) -> dict:
    fields = body.model_dump(exclude_unset=True)
    return strategy_note_service.update(ctx.db, ctx.account_id, note_id, fields, ctx.now)


@router.delete("/{note_id}", status_code=204, response_model=None)
def delete_strategy_note(note_id: str, ctx: RequestContext = Depends(get_context)) -> None:
    strategy_note_service.delete(ctx.db, ctx.account_id, note_id)
