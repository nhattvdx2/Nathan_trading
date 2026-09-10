"""Dữ liệu thị trường — docs/api-market.html.

Ba endpoint GET không bao giờ gọi nhà cung cấp — chỉ đọc cache. Ba endpoint
refresh mới thực sự gọi ra ngoài, và chỉ khi người dùng bấm nút.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import date, datetime

from app.core.errors import AppError
from app.core.i18n import iso_utc
from app.core.ratelimit import AI_REFRESH_LIMIT, AI_REFRESH_WINDOW, RateLimiter
from app.core.security import new_id
from app.repositories import ai_repo, calendar_repo, news_repo
from app.services import xau_analysis_service as xau_service
from app.schemas.xau_analysis import XauAnalysis


# --------------------------------------------------------------------- AI

def get_ai_analysis(conn: sqlite3.Connection, account_id: str, locale: str, today: date, now: datetime | None = None) -> dict | None:
    row = ai_repo.get(conn, account_id, "market", today.isoformat(), locale)
    if row is None:
        return None
    payload = json.loads(row["payload_json"])
    report = payload.get("xau")
    if not report or report.get("version") != "zen1-xau-v3":
        return None
    if report.get("strategy_digest") != xau_service.strategy_digest(xau_service.load_strategy(conn, account_id)):
        return None
    summary = row["summary"]
    verdict = row["verdict"]
    if report["data_status"] == "ready" and now is not None:
        stale = any((now - datetime.fromisoformat(frame["as_of"])).total_seconds() >
                    (30*60 if frame["timeframe"] == "M15" else 90*60)
                    for frame in report["frames"] if frame["timeframe"] in ("H1", "M15"))
        if stale:
            report.update(data_status="stale", bias="no_trade", score=0, poi_low=None, poi_high=None, target=None, scenario="")
            summary = "Báo cáo đã cũ. Kiểm tra lại dữ liệu Bybit trước phiên phân tích mới." if locale == "vi" else "This report is stale. Verify Bybit data before a new analysis session."
            verdict = "no_data"
            for frame in report["frames"]:
                frame["commentary"] = ""
            for step in report["routine"]:
                step["detail"] = step["detail"].split("\n\n")[0]
    return {
        "id": row["id"],
        "verdict": verdict,
        "lang": locale,
        "is_fallback_lang": False,
        "summary": summary,
        "model": row["model"],
        "created_at": row["created_at"],
        "impacts": payload.get("impacts", []),
        "xau": report,
    }


def refresh_ai_analysis(
    conn: sqlite3.Connection, limiter: RateLimiter, provider, *,
    account_id: str, locale: str, today: date, now: datetime, candle_provider,
) -> dict:
    rate_key = f"ai-refresh:{account_id}"
    wait = limiter.check(rate_key, limit=AI_REFRESH_LIMIT, window_seconds=AI_REFRESH_WINDOW, now=now.timestamp())
    if wait:
        raise AppError(
            "ai_rate_limited", 429,
            message=f"ai refresh rate limit hit for {account_id}",
            params={"retryAfter": wait},
        )
    limiter.hit(rate_key, window_seconds=AI_REFRESH_WINDOW, now=now.timestamp())

    report, notes = xau_service.prepare(conn, account_id, locale, now, candle_provider)
    result = {"summary": report["limitations"][0], "model": "zen1-rules"}
    if report["data_status"] == "ready" and not provider.configured:
        report["commentary_status"] = "rules_only"
        report["limitations"].insert(0, "Chưa cấu hình AI_API_KEY. Báo cáo này được tính bằng quy tắc, chưa có diễn giải từ mô hình AI." if locale == "vi" else "AI_API_KEY is not configured. This is a rules-based report without AI commentary.")
        h4, h1, m15 = report["frames"]
        result["summary"] = (f"XAUUSD.s · H4: {h4['structure']}; H1: {h1['structure']}. Bias: {report['bias'].upper()}. " + ("Chờ hoàn tất các điều kiện Zen-1. Diễn giải AI chưa được cấu hình." if locale == "vi" else "Wait for the Zen-1 conditions. AI commentary is not configured."))
    elif report["data_status"] == "ready":
        try:
            result = provider.analyse_market(account_id=account_id, locale=locale, context={
                "symbol": "XAUUSD.s", "strategy_notes": notes, "evidence": report,
            })
            report["commentary_status"] = "ai"
            report["frames"][2]["commentary"] = result["m15"]
            for index, key in ((0, "observation"), (1, "poi"), (2, "scenario")):
                report["routine"][index]["detail"] += "\n\n" + result[key]
        except Exception as error:
            raise AppError("ai_provider_unavailable", 503,
                           message="XAU AI commentary provider unavailable") from error
    report = XauAnalysis.model_validate(report).model_dump()
    verdict = "no_data" if report["data_status"] != "ready" else "partial_match" if report["bias"] == "no_trade" else "match"

    analysis_id = new_id()
    ai_repo.upsert(
        conn,
        analysis_id=analysis_id,
        account_id=account_id,
        scope="market",
        target_date=today.isoformat(),
        locale=locale,
        verdict=verdict,
        summary=result.get("summary", ""),
        payload_json=json.dumps({"impacts": [], "xau": report}, ensure_ascii=False),
        model=result.get("model", "unknown"),
        now=iso_utc(now),
    )
    return get_ai_analysis(conn, account_id, locale, today)



# --------------------------------------------------------------------- news

def _news_shape(row: sqlite3.Row, locale: str) -> dict:
    has_translation = row["t_title"] is not None
    return {
        "id": row["id"],
        "source": row["source"],
        "url": row["url"],
        "published_at": row["published_at"],
        "sentiment": row["sentiment"],
        "is_saved": bool(row["is_saved"]),
        "lang": locale if has_translation else row["source_lang"],
        "is_fallback_lang": not has_translation,
        "source_lang": None if has_translation else row["source_lang"],
        "title": row["t_title"] if has_translation else row["title"],
        "summary": row["t_summary"] if has_translation else row["summary"],
    }


def list_news(
    conn: sqlite3.Connection, locale: str, *, limit: int, saved: bool | None,
    from_utc: str | None, to_utc: str | None,
) -> dict:
    rows = news_repo.list_articles(conn, locale, limit=limit, saved=saved, from_utc=from_utc, to_utc=to_utc)
    return {"items": [_news_shape(r, locale) for r in rows]}


def set_news_saved(conn: sqlite3.Connection, article_id: str, is_saved: bool, locale: str) -> dict:
    if news_repo.set_saved(conn, article_id, is_saved) == 0:
        raise AppError("trade_not_found", 404, message=f"news article {article_id} not found")
    row = news_repo.get_article(conn, article_id)
    translation = news_repo.get_translation(conn, article_id, locale)
    merged = {**dict(row), "t_title": translation["title"] if translation else None,
              "t_summary": translation["summary"] if translation else None}
    return _news_shape(merged, locale)


def refresh_news(
    conn: sqlite3.Connection, news_provider, translation_provider, *, locale: str, retention_days: int, now: datetime,
) -> dict:
    """Nguồn hỏng thì bỏ qua nguồn đó, không làm hỏng cả lần làm mới. Mọi
    nguồn hỏng mới trả 503."""
    articles, any_ok = news_provider.fetch()
    if not any_ok:
        raise AppError("news_provider_unavailable", 503, message="all news sources failed")

    for article in articles:
        article_id = news_repo.upsert_article(
            conn,
            {
                "id": article.get("id") or new_id(),
                "source": article["source"],
                "source_lang": article.get("source_lang", "en"),
                "title": article["title"],
                "summary": article["summary"],
                "url": article["url"],
                "published_at": article["published_at"],
                "sentiment": article.get("sentiment"),
            },
        )
        if locale == article.get("source_lang", "en"):
            continue
        source_hash = hashlib.sha256((article["title"] + article["summary"]).encode("utf-8")).hexdigest()
        existing = news_repo.get_translation(conn, article_id, locale)
        if existing is not None and existing["source_hash"] == source_hash:
            continue
        try:
            translated = translation_provider.translate(article["title"], article["summary"], locale)
        except Exception:
            continue
        news_repo.upsert_translation(
            conn, article_id=article_id, locale=locale, source_hash=source_hash,
            title=translated["title"], summary=translated["summary"],
            model=translated.get("model", "unknown"), now=iso_utc(now),
        )

    from datetime import timedelta

    cutoff = iso_utc(now - timedelta(days=retention_days))
    news_repo.delete_expired(conn, cutoff)

    return list_news(conn, locale, limit=50, saved=None, from_utc=None, to_utc=None)


# --------------------------------------------------------------------- lịch
#
# Ngược hướng với tin tức: nguồn lịch (tapchiphowall) trả tên sự kiện bằng
# tiếng Việt, nên 'vi' là bản gốc và chỉ 'en' cần dịch. calendar_events không
# có cột title ở tầng gốc, nên khi refresh LUÔN ghi hàng 'vi' trước — đó là
# fallback duy nhất có thể có nếu bản dịch sang locale khác chưa tới hoặc hỏng.

def _calendar_shape(row: sqlite3.Row, locale: str) -> dict:
    has_locale = bool(row["has_locale"])
    title = row["t_title"] if has_locale else row["vi_title"]
    note = row["t_note"] if has_locale else row["vi_note"]
    return {
        "id": row["id"],
        "occurs_at": row["occurs_at"],
        "country": row["country"],
        "rating": row["rating"],
        "lang": locale if has_locale else "vi",
        "is_fallback_lang": not has_locale,
        "source_lang": None if has_locale else "vi",
        "title": title or "",
        "note": note or "",
        "actual": row["actual"],
        "forecast": row["forecast"],
        "previous": row["previous"],
    }


def list_calendar(
    conn: sqlite3.Connection,
    locale: str,
    *,
    from_utc: str,
    to_utc: str,
    min_rating: int,
    country: str | None = None,
) -> dict:
    rows = calendar_repo.list_events(
        conn, locale, from_utc=from_utc, to_utc=to_utc, min_rating=min_rating, country=country
    )
    return {"items": [_calendar_shape(r, locale) for r in rows]}


def refresh_calendar(conn: sqlite3.Connection, calendar_provider, translation_provider, *, locale: str) -> dict:
    try:
        events = calendar_provider.fetch()
    except Exception as error:
        raise AppError("news_provider_unavailable", 503, message=f"calendar provider failed: {error}") from error

    for event in events:
        event_id = calendar_repo.upsert_event(
            conn,
            {
                "id": event.get("id") or new_id(),
                "occurs_at": event["occurs_at"],
                "country": event["country"],
                "rating": event["rating"],
                "source_key": event["source_key"],
                "actual": event.get("actual"),
                "forecast": event.get("forecast"),
                "previous": event.get("previous"),
            },
        )
        source_title = event.get("title", "")
        source_note = event.get("note", "")

        # 'vi' là bản gốc — luôn ghi thẳng, không gọi provider dịch.
        calendar_repo.upsert_translation(
            conn, event_id=event_id, locale="vi", title=source_title, note=source_note
        )

        if locale != "vi":
            try:
                translated = translation_provider.translate(source_title, source_note, locale)
                calendar_repo.upsert_translation(
                    conn, event_id=event_id, locale=locale,
                    title=translated["title"], note=translated.get("summary", source_note),
                )
            except Exception:
                pass  # locale khác 'vi' rơi về fallback 'vi' qua _calendar_shape

    return list_calendar(conn, locale, from_utc="0000-01-01T00:00:00Z", to_utc="9999-01-01T00:00:00Z", min_rating=1)
