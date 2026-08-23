from __future__ import annotations


def test_list_symbols_default_locale(auth):
    resp = auth.get("/api/v1/symbols")
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 7
    xau = next(i for i in items if i["code"] == "XAU/USD")
    assert xau["displayName"] == "Vàng / Đô la Mỹ"
    assert xau["priceDigits"] == 1
    assert xau["contractSize"] == 100


def test_list_symbols_english_locale(auth):
    auth.headers.update({"Accept-Language": "en-US"})
    resp = auth.get("/api/v1/symbols")
    xau = next(i for i in resp.json()["items"] if i["code"] == "XAU/USD")
    assert xau["displayName"] == "Gold / US Dollar"
    auth.headers.pop("Accept-Language")


def test_upsert_quote_unknown_symbol(auth):
    resp = auth.put("/api/v1/quotes/UNKNOWN", json={"mid": 100})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "symbol_not_found"


def test_upsert_quote_bid_above_ask_rejected(auth):
    resp = auth.put("/api/v1/quotes/XAU%2FUSD", json={"bid": 2390.0, "ask": 2380.0})
    assert resp.status_code == 422


def test_upsert_quote_derives_mid_from_bid_ask(auth):
    resp = auth.put("/api/v1/quotes/XAU%2FUSD", json={"bid": 2380.0, "ask": 2390.0})
    assert resp.status_code == 200
    assert resp.json()["mid"] == 2385.0


def test_quote_staleness_flag(auth, monkeypatch):
    auth.put("/api/v1/quotes/XAU%2FUSD", json={"mid": 2385.0})
    resp = auth.get("/api/v1/quotes")
    row = next(q for q in resp.json()["items"] if q["symbolCode"] == "XAU/USD")
    assert row["isStale"] is False
    assert row["ageSeconds"] < 5


def test_only_one_row_per_symbol(auth):
    auth.put("/api/v1/quotes/XAU%2FUSD", json={"mid": 2380.0})
    auth.put("/api/v1/quotes/XAU%2FUSD", json={"mid": 2390.0})
    resp = auth.get("/api/v1/quotes")
    rows = [q for q in resp.json()["items"] if q["symbolCode"] == "XAU/USD"]
    assert len(rows) == 1
    assert rows[0]["mid"] == 2390.0
