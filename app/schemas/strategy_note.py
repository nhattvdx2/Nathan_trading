from __future__ import annotations

from typing import Literal

from pydantic import Field

from app.schemas.common import ApiModel, StrictApiModel

StrategyNoteKind = Literal["strategy", "lesson", "summary"]


class StrategyNoteOut(ApiModel):
    id: str
    kind: StrategyNoteKind
    title: str
    content: str
    created_at: str
    updated_at: str


class StrategyNoteListOut(ApiModel):
    items: list[StrategyNoteOut]


class StrategyNoteCreate(StrictApiModel):
    kind: StrategyNoteKind
    title: str = Field(min_length=1, max_length=200)
    content: str = Field(default="", max_length=20_000)


class StrategyNotePatch(StrictApiModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    content: str | None = Field(default=None, max_length=20_000)
