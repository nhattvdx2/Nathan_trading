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
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 3, "maxLosses": 2,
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
    assert ap["timeframe"] == "daily"
    # Done của plan ngày = lãi/lỗ ĐÃ CHỐT của các lệnh gắn plan này, từ lúc
    # kích hoạt trở đi.
    assert ap["progress"]["done"] == 400.0  # (2004-2000)*1*100
    assert ap["progress"]["target"] == 800.0
    assert ap["progress"]["ratio"] == 0.5
    assert ap["tradesEntered"] == 2
    assert ap["openTrades"] == 1


def test_active_plan_progress_ignores_trades_not_linked_to_it(auth):
    """Lệnh đóng hôm nay nhưng KHÔNG gắn plan_id của plan đang active thì
    không được cộng vào tiến độ — trước đây done lấy PnL hôm nay TOÀN TÀI
    KHOẢN nên bị tính nhầm cả những lệnh này vào."""
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 3, "maxLosses": 2,
    }).json()
    auth.post(f"/api/v1/plans/{plan['id']}/activate")

    # Lệnh khác, cùng đóng hôm nay, KHÔNG gắn plan này — khác mã để không bị
    # trade_service.open_trade() tự động gắn vào plan đang active (chỉ tự gắn
    # khi trùng mã, xem plan_repo.get_active_daily).
    unrelated = auth.post("/api/v1/trades", json={
        "symbolCode": "EUR/USD", "direction": "buy", "size": 1.0, "openPrice": 1.10,
    }).json()
    auth.put(f"/api/v1/trades/{unrelated['id']}/close", json={"closePrice": 1.20})
    assert unrelated["planId"] is None

    body = auth.get("/api/v1/overview").json()
    ap = body["activePlan"]
    assert ap["tradesEntered"] == 0
    assert ap["progress"]["done"] == 0.0
    # Vẫn cộng vào thẻ realizedPnl chung của Tổng quan (không lọc theo plan).
    assert body["cards"]["realizedPnl"]["amount"] == 10000.0


def test_no_active_daily_plan_but_monthly_active_still_null(auth):
    """Tổng quan chỉ quan tâm plan NGÀY — plan tháng có khối "chiến lược"
    riêng ở bảng phải, không hiện ở đây."""
    monthly = auth.post("/api/v1/plans", json={
        "timeframe": "monthly", "name": "M1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-01", "effectiveTo": "2026-08-31", "strategy": "",
        "startCapital": 50000, "endCapital": 57000,
        "dailyTarget": 350, "dailyMaxDrawdown": 180, "maxSize": 2,
        "allocation": "XAU/USD",
    }).json()
    auth.post(f"/api/v1/plans/{monthly['id']}/activate")

    body = auth.get("/api/v1/overview").json()
    assert body["activePlan"] is None


def test_realized_pnl_card_is_daily_not_all_time(auth):
    # Lệnh mở và đóng từ nhiều năm trước — không thuộc "hôm nay".
    old = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
        "openedAt": "2020-01-01T00:00:00Z",
    }).json()
    auth.put(f"/api/v1/trades/{old['id']}/close", json={
        "closePrice": 2100.0, "closedAt": "2020-01-01T01:00:00Z",
    })

    # Lệnh mở hôm nay (không truyền openedAt => ctx.now).
    today = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
    }).json()
    auth.put(f"/api/v1/trades/{today['id']}/close", json={"closePrice": 2004.0})

    body = auth.get("/api/v1/overview").json()
    # Chỉ lệnh mở hôm nay được tính — (2004-2000)*1*100 = 400, không cộng lệnh cũ.
    assert body["cards"]["realizedPnl"]["amount"] == 400.0
    assert body["cards"]["realizedPnl"]["winRate"] == 1.0


def test_active_plan_ignores_trades_from_before_activation(auth):
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 3, "maxLosses": 2,
    }).json()

    # Lệnh ghi tay gắn vào plan này từ TRƯỚC khi plan được kích hoạt (không cần
    # plan đang active mới gắn được planId — trade_service chỉ kiểm tra plan
    # tồn tại). Mô phỏng một lệnh nhồi từ một đợt kích hoạt trước đó rất lâu.
    old_trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
        "planId": plan["id"], "openedAt": "2020-01-01T00:00:00Z",
    }).json()
    auth.put(f"/api/v1/trades/{old_trade['id']}/close", json={
        "closePrice": 2010.0, "closedAt": "2020-01-01T01:00:00Z",
    })

    auth.post(f"/api/v1/plans/{plan['id']}/activate")

    body = auth.get("/api/v1/overview").json()
    ap = body["activePlan"]
    assert ap["id"] == plan["id"]
    # Lệnh vào trước lúc kế hoạch được kích hoạt không được tính vào tiến độ.
    assert ap["tradesEntered"] == 0
    assert ap["progress"]["done"] == 0.0


def test_active_plan_with_zero_trades_reports_zero_open(auth):
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 3, "maxLosses": 2,
    }).json()
    auth.post(f"/api/v1/plans/{plan['id']}/activate")

    body = auth.get("/api/v1/overview").json()
    ap = body["activePlan"]
    assert ap["id"] == plan["id"]
    # Chưa từng có lệnh nào gắn plan này — LEFT JOIN không khớp được hàng nào,
    # không được đếm nhầm hàng NULL đó thành một lệnh đang mở.
    assert ap["tradesEntered"] == 0
    assert ap["openTrades"] == 0
    assert ap["progress"]["done"] == 0.0
    assert ap["alerts"] == []


def test_active_plan_alerts_when_over_all_limits(auth):
    """Mỗi ngưỡng rủi ro của plan (maxSize, maxTradesPerHour, maxPositions,
    maxLosses, maxDrawdown) đều phải sinh đúng một cảnh báo khi số liệu thực
    tế vượt qua nó — xem overview_service._active_daily_plan."""
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 100, "size": 1.0, "maxSize": 1.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 1, "maxLosses": 1,
    }).json()
    auth.post(f"/api/v1/plans/{plan['id']}/activate")

    # Hai vị thế còn mở, tổng size 2.0 > maxSize 1.0; cùng với hai lệnh lỗ ở
    # dưới, tổng 4 lệnh cũng vượt maxPositions=1 và maxTradesPerHour=1.
    for _ in range(2):
        auth.post("/api/v1/trades", json={
            "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
            "planId": plan["id"],
        })

    # Hai lệnh lỗ, mỗi lệnh -100 (size 0.1 x 100 contract x 10 điểm) => tổng lỗ
    # 200 > maxDrawdown 100, loss_count 2 > maxLosses 1.
    for _ in range(2):
        losing = auth.post("/api/v1/trades", json={
            "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
            "planId": plan["id"],
        }).json()
        auth.put(f"/api/v1/trades/{losing['id']}/close", json={"closePrice": 1990.0})

    body = auth.get("/api/v1/overview").json()
    alerts = {a["code"]: a for a in body["activePlan"]["alerts"]}
    assert alerts.keys() == {"max_size", "trades_per_hour", "max_positions", "max_losses", "max_drawdown"}
    assert alerts["max_size"] == {"code": "max_size", "current": 2.0, "limit": 1.0}
    assert alerts["trades_per_hour"] == {"code": "trades_per_hour", "current": 4, "limit": 1}
    assert alerts["max_positions"] == {"code": "max_positions", "current": 4, "limit": 1}
    assert alerts["max_losses"] == {"code": "max_losses", "current": 2, "limit": 1}
    assert alerts["max_drawdown"] == {"code": "max_drawdown", "current": 200.0, "limit": 100.0}


def test_active_plan_alert_excludes_trade_before_activation(auth):
    """Lệnh mở TRƯỚC lúc kích hoạt không được tính vào `trades_per_hour` (hay
    bất kỳ cảnh báo nào khác) — trùng quy tắc "since activation" đã áp dụng
    cho `tradesEntered`/`progress` (xem test_active_plan_ignores_trades_from_before_activation)."""
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 1, "maxLosses": 1,
    }).json()

    # Lệnh ghi tay gắn vào plan này từ TRƯỚC khi kích hoạt.
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "planId": plan["id"], "openedAt": "2020-01-01T00:00:00Z",
    })

    auth.post(f"/api/v1/plans/{plan['id']}/activate")

    # Lệnh mở "vừa nãy" — một mình nó chưa vượt maxTradesPerHour=1/maxPositions=1.
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "planId": plan["id"],
    })

    body = auth.get("/api/v1/overview").json()
    ap = body["activePlan"]
    assert ap["tradesEntered"] == 1
    assert ap["alerts"] == []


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
