"""Gom năm provider thành một chỗ, gắn vào app.state.providers.

Router chỉ cần Depends(get_providers) rồi đọc .news / .calendar / .translation
/ .ai / .price — không cần biết provider nào cần khoá API nào.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.config import Settings
from app.providers.ai import AiProvider
from app.providers.bybit_xau import BybitXauProvider
from app.providers.calendar import CalendarProvider
from app.providers.hot_news import HotNewsProvider
from app.providers.news import NewsProvider
from app.providers.price import PriceProvider
from app.providers.translation import TranslationProvider


@dataclass
class Providers:
    news: NewsProvider
    calendar: CalendarProvider
    translation: TranslationProvider
    ai: AiProvider
    price: PriceProvider
    hot_news: HotNewsProvider
    xau: BybitXauProvider


def build_providers(settings: Settings) -> Providers:
    return Providers(
        xau=BybitXauProvider(timeout=settings.provider_timeout, db_path=settings.db_path),
        news=NewsProvider(alpha_vantage_api_key=settings.alpha_vantage_api_key, timeout=settings.provider_timeout),
        calendar=CalendarProvider(api_url=settings.economic_calendar_api_url, timeout=settings.provider_timeout),
        translation=TranslationProvider(
            api_key=settings.translation_api_key, api_url=settings.ai_api_url,
            model=settings.translation_model, timeout=settings.provider_timeout,
        ),
        ai=AiProvider(
            api_key=settings.ai_api_key, api_url=settings.ai_api_url, model=settings.ai_model,
            timeout=settings.xau_ai_timeout,
        ),
        price=PriceProvider(enabled=settings.quote_feed_enabled, timeout=settings.quote_timeout),
        hot_news=HotNewsProvider(url=settings.hot_news_source_url, timeout=settings.provider_timeout),
    )
