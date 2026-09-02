from __future__ import annotations

from app.schemas.common import ApiModel


class HotNewsItemOut(ApiModel):
    id: str
    text: str
    source: str
    published_at: str


class HotNewsListOut(ApiModel):
    items: list[HotNewsItemOut]
