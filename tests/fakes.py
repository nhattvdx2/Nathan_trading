"""Provider giả cho test_market.py. Không test nào trong nhóm này được gọi
mạng thật — chúng sẽ hỏng khi mất mạng và không nói gì về mã nguồn."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FakeNewsProvider:
    articles: list[dict] = field(default_factory=list)
    should_fail: bool = False
    calls: int = 0

    def fetch(self) -> tuple[list[dict], bool]:
        self.calls += 1
        if self.should_fail:
            return [], False
        return self.articles, True


@dataclass
class FakeCalendarProvider:
    events: list[dict] = field(default_factory=list)
    should_fail: bool = False
    calls: int = 0

    def fetch(self) -> list[dict]:
        self.calls += 1
        if self.should_fail:
            raise RuntimeError("calendar source unreachable")
        return self.events


@dataclass
class FakeTranslationProvider:
    calls: int = 0
    should_fail: bool = False

    @property
    def configured(self) -> bool:
        return True

    def translate(self, title: str, summary: str, target_locale: str) -> dict:
        self.calls += 1
        if self.should_fail:
            raise RuntimeError("translation failed")
        return {"title": f"[{target_locale}] {title}", "summary": f"[{target_locale}] {summary}", "model": "fake"}


@dataclass
class FakeAiProvider:
    calls: int = 0
    should_fail: bool = False
    verdict: str = "match"

    @property
    def configured(self) -> bool:
        return True

    def analyse_market(self, *, account_id: str, locale: str) -> dict:
        self.calls += 1
        if self.should_fail:
            raise RuntimeError("ai unavailable")
        return {"verdict": self.verdict, "summary": "tóm tắt giả", "impacts": [], "model": "fake"}

    def guidance(self, *, active_plan: dict, locale: str) -> dict:
        self.calls += 1
        if self.should_fail:
            raise RuntimeError("ai unavailable")
        return {"current": "giữ lệnh", "after": "chờ tín hiệu mới", "model": "fake"}


@dataclass
class FakeHotNewsProvider:
    items: list[dict] = field(default_factory=list)
    calls: int = 0

    async def fetch(self) -> list[dict]:
        self.calls += 1
        return self.items


@dataclass
class FakeProviders:
    news: FakeNewsProvider = field(default_factory=FakeNewsProvider)
    calendar: FakeCalendarProvider = field(default_factory=FakeCalendarProvider)
    translation: FakeTranslationProvider = field(default_factory=FakeTranslationProvider)
    ai: FakeAiProvider = field(default_factory=FakeAiProvider)
    hot_news: FakeHotNewsProvider = field(default_factory=FakeHotNewsProvider)
