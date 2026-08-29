from __future__ import annotations


def test_ai_analysis_empty_returns_204(market_auth):
    resp = market_auth.get("/api/v1/market/ai-analysis")
    assert resp.status_code == 204


def test_ai_refresh_then_cached_read(market_auth, fake_providers):
    resp = market_auth.post("/api/v1/market/ai-analysis/refresh")
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["verdict"] == "match"
    assert fake_providers.ai.calls == 1

    cached = market_auth.get("/api/v1/market/ai-analysis")
    assert cached.status_code == 200
    assert cached.json()["verdict"] == "match"
    # đọc cache không gọi thêm provider
    assert fake_providers.ai.calls == 1


def test_ai_refresh_rate_limited(market_auth):
    first = market_auth.post("/api/v1/market/ai-analysis/refresh")
    assert first.status_code == 202
    second = market_auth.post("/api/v1/market/ai-analysis/refresh")
    assert second.status_code == 429
    assert second.json()["error"]["code"] == "ai_rate_limited"


def test_ai_refresh_provider_failure_keeps_old_cache(market_auth, fake_providers):
    first = market_auth.post("/api/v1/market/ai-analysis/refresh")
    assert first.status_code == 202

    # xoá bộ đếm giới hạn tần suất bằng cách chạm thẳng app.state (test nội bộ)
    market_auth.app.state.limiter.reset()
    fake_providers.ai.should_fail = True
    second = market_auth.post("/api/v1/market/ai-analysis/refresh")
    assert second.status_code == 503
    assert second.json()["error"]["code"] == "ai_provider_unavailable"

    # cache cũ vẫn còn nguyên
    cached = market_auth.get("/api/v1/market/ai-analysis")
    assert cached.status_code == 200
    assert cached.json()["verdict"] == "match"


def test_news_refresh_and_list(market_auth, fake_providers):
    fake_providers.news.articles = [
        {
            "id": "n_1", "source": "Reuters", "source_lang": "en",
            "title": "Fed holds rates steady", "summary": "The Fed kept rates unchanged.",
            "url": "https://example.com/a1", "published_at": "2026-08-20T10:00:00Z",
            "sentiment": "neutral",
        }
    ]
    resp = market_auth.post("/api/v1/market/news/refresh")
    assert resp.status_code == 202, resp.text
    items = resp.json()["items"]
    assert len(items) == 1
    assert items[0]["isFallbackLang"] is False  # locale mặc định 'vi' != 'en' -> đã dịch
    assert items[0]["title"].startswith("[vi]")


def test_news_refresh_all_sources_fail(market_auth, fake_providers):
    fake_providers.news.should_fail = True
    resp = market_auth.post("/api/v1/market/news/refresh")
    assert resp.status_code == 503
    assert resp.json()["error"]["code"] == "news_provider_unavailable"


def test_news_english_locale_no_translation_needed(market_auth, fake_providers):
    fake_providers.news.articles = [
        {
            "id": "n_2", "source": "SEC", "source_lang": "en",
            "title": "New filing rules", "summary": "SEC updates filing rules.",
            "url": "https://example.com/a2", "published_at": "2026-08-20T10:00:00Z",
            "sentiment": None,
        }
    ]
    market_auth.headers.update({"Accept-Language": "en-US"})
    resp = market_auth.post("/api/v1/market/news/refresh")
    market_auth.headers.pop("Accept-Language")
    assert resp.status_code == 202
    item = resp.json()["items"][0]
    assert item["isFallbackLang"] is True
    assert item["title"] == "New filing rules"
    assert fake_providers.translation.calls == 0


def test_news_saved_flag_toggle(market_auth, fake_providers):
    fake_providers.news.articles = [
        {
            "id": "n_3", "source": "BLS", "source_lang": "en",
            "title": "Jobs report", "summary": "Unemployment falls.",
            "url": "https://example.com/a3", "published_at": "2026-08-20T10:00:00Z",
            "sentiment": "positive",
        }
    ]
    market_auth.post("/api/v1/market/news/refresh")
    article_id = market_auth.get("/api/v1/market/news").json()["items"][0]["id"]

    resp = market_auth.put(f"/api/v1/market/news/{article_id}/saved", json={"isSaved": True})
    assert resp.status_code == 200
    assert resp.json()["isSaved"] is True

    listed = market_auth.get("/api/v1/market/news?saved=true").json()["items"]
    assert len(listed) == 1


def test_calendar_refresh_vi_is_source_language(market_auth, fake_providers):
    fake_providers.calendar.events = [
        {
            "id": "c_1", "source_key": "tapchiphowall-1", "occurs_at": "2026-08-25T07:30:00Z",
            "country": "US", "rating": 3, "title": "PMI sản xuất Mỹ", "note": "",
            "actual": None, "forecast": "52.1", "previous": "51.6",
        }
    ]
    resp = market_auth.post("/api/v1/market/calendar/refresh")
    assert resp.status_code == 202, resp.text
    item = resp.json()["items"][0]
    assert item["title"] == "PMI sản xuất Mỹ"
    assert item["isFallbackLang"] is False
    assert item["lang"] == "vi"
    # 'vi' không cần gọi translation provider — nó là ngôn ngữ gốc
    assert fake_providers.translation.calls == 0


def test_calendar_refresh_english_translates_from_vi(market_auth, fake_providers):
    fake_providers.calendar.events = [
        {
            "id": "c_2", "source_key": "tapchiphowall-2", "occurs_at": "2026-08-25T07:30:00Z",
            "country": "US", "rating": 2, "title": "Chỉ số CPI", "note": "",
            "actual": None, "forecast": None, "previous": None,
        }
    ]
    market_auth.headers.update({"Accept-Language": "en-US"})
    resp = market_auth.post("/api/v1/market/calendar/refresh")
    market_auth.headers.pop("Accept-Language")
    assert resp.status_code == 202
    item = resp.json()["items"][0]
    assert item["title"] == "[en] Chỉ số CPI"
    assert item["isFallbackLang"] is False
    assert fake_providers.translation.calls == 1


def test_calendar_falls_back_to_vi_when_translation_missing(market_auth, fake_providers):
    fake_providers.calendar.events = [
        {
            "id": "c_3", "source_key": "tapchiphowall-3", "occurs_at": "2026-08-25T07:30:00Z",
            "country": "US", "rating": 1, "title": "Đơn xin trợ cấp thất nghiệp", "note": "",
            "actual": None, "forecast": None, "previous": None,
        }
    ]
    fake_providers.translation.should_fail = True
    market_auth.headers.update({"Accept-Language": "en-US"})
    resp = market_auth.post("/api/v1/market/calendar/refresh")
    market_auth.headers.pop("Accept-Language")
    assert resp.status_code == 202
    item = resp.json()["items"][0]
    assert item["isFallbackLang"] is True
    assert item["lang"] == "vi"
    assert item["title"] == "Đơn xin trợ cấp thất nghiệp"


def test_calendar_default_range_is_upcoming(market_auth):
    resp = market_auth.get("/api/v1/market/calendar")
    assert resp.status_code == 200


def test_calendar_filters_by_country(market_auth, fake_providers):
    fake_providers.calendar.events = [
        {
            "id": "c_us", "source_key": "tapchiphowall-us", "occurs_at": "2026-08-25T07:30:00Z",
            "country": "US", "rating": 3, "title": "PMI sản xuất Mỹ", "note": "",
            "actual": None, "forecast": None, "previous": None,
        },
        {
            "id": "c_fr", "source_key": "tapchiphowall-fr", "occurs_at": "2026-08-25T08:00:00Z",
            "country": "France", "rating": 2, "title": "CPI Pháp", "note": "",
            "actual": None, "forecast": None, "previous": None,
        },
    ]
    market_auth.post("/api/v1/market/calendar/refresh")

    # Ngày cố định (không phải "hôm nay" thật) nên phải truyền from/to tường
    # minh bao trọn 2026-08-25 — khoảng mặc định của GET tính theo ngày chạy
    # test thật, không phải ngày dữ liệu giả lập.
    resp = market_auth.get(
        "/api/v1/market/calendar",
        params={"country": "US", "from": "2026-08-25", "to": "2026-08-25"},
    )
    assert resp.status_code == 200, resp.text
    items = resp.json()["items"]
    assert [i["country"] for i in items] == ["US"]


def test_get_endpoints_never_touch_providers(market_auth, fake_providers):
    market_auth.get("/api/v1/market/ai-analysis")
    market_auth.get("/api/v1/market/news")
    market_auth.get("/api/v1/market/calendar")
    assert fake_providers.ai.calls == 0
    assert fake_providers.news.calls == 0
    assert fake_providers.calendar.calls == 0
