from __future__ import annotations


def test_empty_account_overview(auth):
    resp = auth.get("/api/v1/overview")
    assert resp.status_code == 200
    body = resp.json()
    assert body["cards"]["equity"]["amount"] == 50000.0
    assert body["cards"]["realizedPnl"]["amount"] == 0.0
    assert body["cards"]["realizedPnl"]["winRate"] is None
    assert body["cards"]["tradesThisSession"]["count"] == 0
    assert body["cards"]["openTrades"]["count"] == 0
    assert body["activePlan"] is None
    assert body["guidance"] is None


def test_equity_matches_account_endpoint(auth):
    auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 1000,
    })
    account = auth.get("/api/v1/account").json()
    overview = auth.get("/api/v1/overview").json()
    assert overview["cards"]["equity"]["amount"] == account["equity"]


def test_active_daily_plan_progress(auth):
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxTrades": 3, "maxLosses": 2,
    }).json()
    auth.post(f"/api/v1/plans/{plan['id']}/activate")

    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
        "planId": plan["id"],
    }).json()
    auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2004.0})

    # thêm một lệnh đang mở của kế hoạch
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.5, "openPrice": 2005.0,
        "planId": plan["id"],
    })

    body = auth.get("/api/v1/overview").json()
    ap = body["activePlan"]
    assert ap["id"] == plan["id"]
    assert ap["progress"]["done"] == 400.0  # (2004-2000)*1*100
    assert ap["progress"]["target"] == 800.0
    assert ap["progress"]["ratio"] == 0.5
    assert ap["tradesEntered"] == 2
    assert ap["openTrades"] == 1


def test_no_active_daily_plan_but_monthly_active_still_null(auth):
    monthly = auth.post("/api/v1/plans", json={
        "timeframe": "monthly", "name": "M1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-01", "effectiveTo": "2026-08-31", "strategy": "",
        "startCapital": 50000, "endCapital": 57000,
        "dailyTarget": 350, "dailyMaxDrawdown": 180, "maxSize": 2,
        "allocation": [{"symbolCode": "XAU/USD", "weight": 1.0}],
    }).json()
    auth.post(f"/api/v1/plans/{monthly['id']}/activate")

    body = auth.get("/api/v1/overview").json()
    assert body["activePlan"] is None
    assert body["guidance"] is None


def test_session_count_respects_timezone(auth):
    # Lệnh mở 23:30 UTC ngày 21 = 06:30 ngày 22 giờ Việt Nam
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "openedAt": "2026-08-21T23:30:00Z",
    })
    vn = auth.get("/api/v1/overview", headers={"X-Timezone": "Asia/Ho_Chi_Minh"}).json()
    utc = auth.get("/api/v1/overview", headers={"X-Timezone": "UTC"}).json()
    # Máy chủ chạy "ctx.now" thực tại lúc test, ngày hôm nay khác 2026-08-21/22,
    # nên chỉ kiểm tra since đổi theo tz chứ không kiểm count tuyệt đối.
    assert vn["cards"]["tradesThisSession"]["since"] != utc["cards"]["tradesThisSession"]["since"]
