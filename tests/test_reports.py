from __future__ import annotations


def _closed_trade(auth, **overrides):
    body = {
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.5, "openPrice": 2000.0,
        "openedAt": "2026-06-15T08:00:00Z",
    }
    body.update({k: v for k, v in overrides.items() if k in body or k == "symbolCode"})
    close_price = overrides.pop("closePrice", 2010.0)
    closed_at = overrides.pop("closedAt", "2026-06-15T09:00:00Z")
    opened = auth.post("/api/v1/trades", json=body).json()
    auth.put(f"/api/v1/trades/{opened['id']}/close", json={"closePrice": close_price, "closedAt": closed_at})
    return opened


def test_empty_account_report(auth):
    resp = auth.get("/api/v1/reports?timeframe=month")
    assert resp.status_code == 200
    body = resp.json()
    assert body["cards"]["totalPnl"] == 0.0
    assert body["cards"]["tradeCount"] == 0
    assert body["cards"]["avgWin"] is None
    assert body["cards"]["avgLoss"] is None
    assert len(body["frequency"]) == 12  # 12 tháng gần nhất mặc định
    assert all(f["count"] == 0 for f in body["frequency"])


def test_totals_agree_across_series(auth):
    _closed_trade(auth, closePrice=2010.0, closedAt="2026-06-15T09:00:00Z")
    _closed_trade(auth, closePrice=1990.0, closedAt="2026-07-10T09:00:00Z")

    body = auth.get("/api/v1/reports?timeframe=month&from=2026-06-01&to=2026-08-01").json()
    total_from_cards = body["cards"]["totalPnl"]
    total_from_buckets = round(sum(p["pnl"] for p in body["pnlByBucket"]), 2)
    total_from_symbols = round(sum(s["pnl"] for s in body["bySymbol"]), 2)
    assert total_from_cards == total_from_buckets == total_from_symbols


def test_equity_curve_anchor_and_endpoint(auth):
    _closed_trade(auth, closePrice=2010.0, closedAt="2026-06-15T09:00:00Z")
    body = auth.get("/api/v1/reports?timeframe=month&from=2026-06-01&to=2026-07-01").json()
    curve = body["equity"]
    assert curve[0]["delta"] == 0.0
    assert curve[0]["balance"] == 50000.0  # điểm neo = vốn ban đầu, chưa có gì trước đó
    assert curve[-1]["balance"] == 50000.0 + 500.0  # (2010-2000)*0.5*100


def test_equity_curve_matches_account_equity_when_trade_open(auth):
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
    })
    auth.put("/api/v1/quotes/XAU%2FUSD", json={"mid": 2050.0})

    report = auth.get("/api/v1/reports?timeframe=month").json()
    account = auth.get("/api/v1/account").json()
    # Cả đường cong lịch sử lẫn vốn hiện có đều KHÔNG cộng P&L trôi của lệnh
    # đang mở — chỉ đổi khi lệnh thực sự đóng, nên hai con số khớp nhau.
    assert report["equity"][-1]["balance"] == account["equity"]
    assert report["equity"][-1]["balance"] == 50000.0


def test_empty_month_still_present_with_zero(auth):
    _closed_trade(auth, closePrice=2010.0, closedAt="2026-06-15T09:00:00Z")
    body = auth.get("/api/v1/reports?timeframe=month&from=2026-06-01&to=2026-08-01").json()
    keys = [f["bucket"]["key"] for f in body["frequency"]]
    assert "2026-06" in keys
    assert "2026-07" in keys
    july = next(f for f in body["frequency"] if f["bucket"]["key"] == "2026-07")
    assert july["count"] == 0


def test_only_closed_trades_counted(auth):
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
    })
    body = auth.get("/api/v1/reports?timeframe=month").json()
    assert body["cards"]["tradeCount"] == 0


def test_invalid_date_range(auth):
    resp = auth.get("/api/v1/reports?timeframe=day&from=2026-08-10&to=2026-08-01")
    assert resp.status_code == 400


def test_range_too_large_rejected(auth):
    resp = auth.get("/api/v1/reports?timeframe=day&from=2020-01-01&to=2026-01-01")
    assert resp.status_code == 413
    body = resp.json()["error"]
    assert body["code"] == "range_too_large"
    assert body["params"]["maxDays"] == 366


def test_unknown_timeframe_rejected(auth):
    resp = auth.get("/api/v1/reports?timeframe=year")
    assert resp.status_code == 422


def test_h4_timeframe_empty_account(auth):
    # Regression: `_H4_EXPR` dùng `:off` HAI lần trong cùng biểu thức (hai
    # `strftime` con) — trước khi sửa, `_series`/`_positions_by_bucket` chỉ
    # bind `tz_off` một lần nên SQLite ném "Incorrect number of bindings
    # supplied" cho MỌI request khung 4H, kể cả tài khoản rỗng.
    resp = auth.get("/api/v1/reports?timeframe=h4")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert len(body["frequency"]) == 12  # 12 nhóm 4H gần nhất mặc định


def test_h4_timeframe_groups_trades_into_4_hour_buckets(auth):
    _closed_trade(auth, closePrice=2010.0, closedAt="2026-06-15T09:00:00Z")  # nhóm 08:00 (8h//4*4)
    _closed_trade(auth, closePrice=1990.0, closedAt="2026-06-15T21:00:00Z")  # nhóm 20:00

    resp = auth.get("/api/v1/reports?timeframe=h4&from=2026-06-15&to=2026-06-16")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    by_key = {b["bucket"]["key"]: b["pnl"] for b in body["pnlByBucket"]}
    assert by_key.get("2026-06-15T08") == 500.0  # (2010-2000)*0.5*100
    assert by_key.get("2026-06-15T20") == -500.0  # (1990-2000)*0.5*100
    assert round(sum(by_key.values()), 2) == body["cards"]["totalPnl"]


def test_by_symbol_grouping(auth):
    _closed_trade(auth, symbolCode="XAU/USD", closePrice=2010.0, closedAt="2026-06-15T09:00:00Z")
    opened = auth.post("/api/v1/trades", json={
        "symbolCode": "GBP/USD", "direction": "buy", "size": 1.0, "openPrice": 1.26,
        "openedAt": "2026-06-16T08:00:00Z",
    }).json()
    auth.put(f"/api/v1/trades/{opened['id']}/close", json={"closePrice": 1.27, "closedAt": "2026-06-16T09:00:00Z"})

    body = auth.get("/api/v1/reports?timeframe=month&from=2026-06-01&to=2026-07-01").json()
    codes = {s["symbolCode"] for s in body["bySymbol"]}
    assert codes == {"XAU/USD", "GBP/USD"}
