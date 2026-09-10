from __future__ import annotations

from datetime import datetime, timedelta, timezone


def _open(auth, **overrides):
    body = {
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.3,
        "openPrice": 2381.4, "openedAt": "2026-08-22T02:42:00Z",
    }
    body.update(overrides)
    resp = auth.post("/api/v1/trades", json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _minutes_ago(minutes: int) -> str:
    value = datetime.now(timezone.utc).replace(microsecond=0) - timedelta(minutes=minutes)
    return value.isoformat().replace("+00:00", "Z")


def _closed_position(auth, *, close_minutes_ago: int, profitable: bool):
    close_price = 2001.0 if profitable else 1999.0
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1,
        "openPrice": 2000.0, "openedAt": _minutes_ago(close_minutes_ago + 5),
        "closePrice": close_price, "closedAt": _minutes_ago(close_minutes_ago),
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def test_current_action_allows_entry_without_trade_history(auth):
    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action == {"code": "entry_allowed", "cooldownMinutes": None, "availableAt": None}


def test_current_action_changes_when_open_position_gets_addon(auth):
    initial = _open(auth, symbolCode="EUR/USD", size=0.01, openPrice=1.1, openedAt=None)
    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action["code"] == "watch_ema50_m5"

    _open(
        auth, symbolCode="EUR/USD", size=0.01, openPrice=1.1,
        openedAt=None, parentTradeId=initial["id"],
    )
    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action["code"] == "check_plan"


def test_current_action_uses_aggregate_pnl_and_latest_close_of_position(auth):
    # Lệnh đầu lỗ 100, lệnh nhồi lãi 200: cả vị thế vẫn là lãi. Mốc đóng của
    # lệnh nhồi (10 phút trước) là mốc bắt đầu thời gian chờ 15 phút.
    initial = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1,
        "openPrice": 2000.0, "openedAt": _minutes_ago(20),
        "closePrice": 1990.0, "closedAt": _minutes_ago(12),
    }).json()
    addon = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1,
        "openPrice": 2000.0, "openedAt": _minutes_ago(18),
        "closePrice": 2020.0, "closedAt": _minutes_ago(10),
        "parentTradeId": initial["id"],
    })
    assert addon.status_code == 201, addon.text

    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action["code"] == "observe_market"
    assert action["cooldownMinutes"] == 15


def test_current_action_waits_30_minutes_after_loss_following_win(auth):
    _closed_position(auth, close_minutes_ago=90, profitable=True)
    _closed_position(auth, close_minutes_ago=20, profitable=False)

    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action["code"] == "observe_market"
    assert action["cooldownMinutes"] == 30


def test_current_action_waits_60_minutes_after_two_losses(auth):
    _closed_position(auth, close_minutes_ago=120, profitable=False)
    _closed_position(auth, close_minutes_ago=70, profitable=False)
    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action["code"] == "entry_allowed"
    assert action["cooldownMinutes"] == 60

    # Một vị thế lỗ mới hơn đưa hệ thống trở lại thời gian quan sát.
    _closed_position(auth, close_minutes_ago=40, profitable=False)
    action = auth.get("/api/v1/trades?status=open").json()["currentAction"]
    assert action["code"] == "observe_market"
    assert action["cooldownMinutes"] == 60


def test_open_then_close_buy_pnl(auth):
    trade = _open(auth)
    resp = auth.put(f"/api/v1/trades/{trade['id']}/close", json={
        "closePrice": 2389.1, "closedAt": "2026-08-22T04:12:00Z",
    })
    assert resp.status_code == 200
    body = resp.json()
    # (2389.1 - 2381.4) * 0.3 * 100 = 231.0
    assert body["pnl"] == 231.0


def test_open_then_close_sell_pnl(auth):
    trade = _open(auth, direction="sell", openPrice=2400.0)
    resp = auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2390.0})
    assert resp.status_code == 200
    # (2400 - 2390) * 0.3 * 100 = 300.0
    assert resp.json()["pnl"] == 300.0


def test_pnl_uses_contract_size_from_symbols_at_open_time(auth):
    trade = _open(auth)
    resp = auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2382.4})
    assert resp.json()["pnl"] == 30.0  # (2382.4-2381.4)*0.3*100 — XAU/USD contract_size=100


def test_close_already_closed_trade(auth):
    trade = _open(auth)
    auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2390.0})
    resp = auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2391.0})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "trade_already_closed"


def test_closed_at_before_opened_at_rejected(auth):
    trade = _open(auth)
    resp = auth.put(f"/api/v1/trades/{trade['id']}/close", json={
        "closePrice": 2390.0, "closedAt": "2020-01-01T00:00:00Z",
    })
    assert resp.status_code == 422


def test_open_trade_with_quote_has_floating_pnl(auth):
    auth.put("/api/v1/quotes/XAU%2FUSD", json={"mid": 2400.0})
    _open(auth)
    resp = auth.get("/api/v1/trades?status=open")
    body = resp.json()
    item = body["items"][0]
    assert item["currentPrice"] == 2400.0
    assert item["floatingPnl"] == round((2400.0 - 2381.4) * 0.3 * 100, 2)
    assert body["totalFloatingPnl"] == item["floatingPnl"]
    assert body["quotesStale"] is False


def test_open_trade_without_quote_hides_price(auth):
    _open(auth, symbolCode="EUR/USD", openPrice=1.10)
    resp = auth.get("/api/v1/trades?status=open")
    body = resp.json()
    item = next(i for i in body["items"] if i["symbolCode"] == "EUR/USD")
    assert item["currentPrice"] is None
    assert item["floatingPnl"] is None
    assert body["quotesStale"] is True


def test_history_pagination_summary_stable_across_pages(auth):
    for i in range(6):
        t = _open(auth, openedAt=f"2026-08-{10+i:02d}T00:00:00Z")
        auth.put(f"/api/v1/trades/{t['id']}/close", json={
            "closePrice": 2381.4 + i, "closedAt": f"2026-08-{10+i:02d}T01:00:00Z",
        })
    page1 = auth.get("/api/v1/trades?pageSize=2&page=1&sort=closedAt&dir=asc").json()
    page2 = auth.get("/api/v1/trades?pageSize=2&page=2&sort=closedAt&dir=asc").json()
    assert page1["summary"] == page2["summary"]
    assert page1["summary"]["count"] == 6
    assert page1["total"] == 6
    assert len(page1["items"]) == 2


def test_result_filter_win_loss_excludes_breakeven(auth):
    # lãi
    t1 = _open(auth, openedAt="2026-08-01T00:00:00Z")
    auth.put(f"/api/v1/trades/{t1['id']}/close", json={"closePrice": 2400.0, "closedAt": "2026-08-01T01:00:00Z"})
    # lỗ
    t2 = _open(auth, openedAt="2026-08-02T00:00:00Z")
    auth.put(f"/api/v1/trades/{t2['id']}/close", json={"closePrice": 2370.0, "closedAt": "2026-08-02T01:00:00Z"})
    # hoà vốn sau phí = 0 (pnl 0, fee 0)
    t3 = _open(auth, openedAt="2026-08-03T00:00:00Z")
    auth.put(f"/api/v1/trades/{t3['id']}/close", json={
        "closePrice": 2381.4, "closedAt": "2026-08-03T01:00:00Z", "fee": 0,
    })

    win = auth.get("/api/v1/trades?result=win").json()
    loss = auth.get("/api/v1/trades?result=loss").json()
    all_ = auth.get("/api/v1/trades").json()
    assert win["summary"]["count"] == 1
    assert loss["summary"]["count"] == 1
    assert all_["summary"]["count"] == 3


def test_win_rate_null_when_no_trades(auth):
    body = auth.get("/api/v1/trades").json()
    assert body["summary"]["winRate"] is None
    assert body["summary"]["totalPnl"] == 0.0
    assert body["items"] == []


def test_invalid_date_range(auth):
    resp = auth.get("/api/v1/trades?from=2026-08-10&to=2026-08-01")
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_date_range"


def test_sort_whitelist_rejects_unknown_column(auth):
    resp = auth.get("/api/v1/trades?sort=id")
    assert resp.status_code == 422


def test_fee_can_be_negative(auth):
    trade = _open(auth)
    resp = auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2381.4, "fee": -2.5})
    assert resp.status_code == 200
    assert resp.json()["fee"] == -2.5


def test_patch_fee_recalculates_totals(auth):
    trade = _open(auth)
    closed = auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2400.0}).json()
    assert closed["fee"] == 0.0

    before = auth.get("/api/v1/trades").json()["summary"]["totalPnl"]
    auth.patch(f"/api/v1/trades/{trade['id']}", json={"fee": 10.0})
    after = auth.get("/api/v1/trades").json()["summary"]["totalPnl"]
    assert round(after - before, 2) == 10.0


def test_delete_trade_not_found_for_other_account(auth):
    resp = auth.delete("/api/v1/trades/does-not-exist")
    assert resp.status_code == 404


def test_open_trade_unknown_symbol_rejected(auth):
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "NOPE", "direction": "buy", "size": 1.0, "openPrice": 1.0,
    })
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "symbol_not_found"


def test_open_trade_future_opened_at_rejected(auth):
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "openedAt": "2099-01-01T00:00:00Z",
    })
    assert resp.status_code == 422


def test_delete_open_trade(auth):
    trade = _open(auth)
    resp = auth.delete(f"/api/v1/trades/{trade['id']}")
    assert resp.status_code == 204
    assert auth.get(f"/api/v1/trades/{trade['id']}").status_code == 404


def test_post_trade_with_close_fields_creates_closed_trade(auth):
    """Ghi tay một lệnh đã đóng thẳng từ POST /trades — không đi qua PUT .../close."""
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.5,
        "openPrice": 2350.0, "openedAt": "2026-08-01T03:00:00Z",
        "closePrice": 2360.0, "closedAt": "2026-08-02T05:00:00Z", "fee": 5.0,
    })
    assert resp.status_code == 201, resp.text
    body = resp.json()
    # pnl là số GỘP như mọi lệnh khác trong hệ thống — (2360-2350)*0.5*100 = 500,
    # KHÔNG cộng fee ở đây. Mọi tổng hợp (summary, equity, report) đều tự cộng
    # fee (số ký hiệu) lúc cộng dồn (pnl + fee) — cộng hai lần sẽ sai.
    assert body["pnl"] == 500.0
    assert body["fee"] == 5.0
    assert body["closePrice"] == 2360.0
    assert body["planId"] is None

    listed = auth.get("/api/v1/trades").json()
    assert listed["summary"]["totalPnl"] == 505.0  # 500 + fee 5, tính ở tầng tổng hợp


def test_post_trade_closed_before_opened_rejected(auth):
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.5,
        "openPrice": 2350.0, "openedAt": "2026-08-02T05:00:00Z",
        "closePrice": 2360.0, "closedAt": "2026-08-01T03:00:00Z",
    })
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "closed_before_opened"


def test_post_trade_half_close_fields_rejected(auth):
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.5,
        "openPrice": 2350.0, "closePrice": 2360.0,
    })
    assert resp.status_code == 422
    assert resp.json()["error"]["field"] == "closedAt"


def _daily_plan(auth, **overrides):
    body = {
        "timeframe": "daily", "name": "Kế hoạch", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 100, "maxDrawdown": 50, "size": 0.1, "maxSize": 0.1,
        "timeStart": "00:00", "timeEnd": "23:59",
        "maxTradesPerHour": 5, "maxPositions": 20, "maxLosses": 20,
    }
    body.update(overrides)
    plan = auth.post("/api/v1/plans", json=body).json()
    return auth.post(f"/api/v1/plans/{plan['id']}/activate").json()["activated"]


def test_open_trade_without_plan_id_auto_links_to_active_plan(auth):
    active = _daily_plan(auth)
    # Không gửi openedAt → server dùng "now", chắc chắn sau activated_at (cũng
    # vừa set ở "now" một nhịp trước đó trong cùng test này).
    resp = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.3, "openPrice": 2381.4,
    })
    assert resp.status_code == 201, resp.text
    assert resp.json()["planId"] == active["id"]


def test_open_trade_backdated_before_activation_not_linked(auth):
    _daily_plan(auth)
    trade = _open(auth, openedAt="2020-01-01T00:00:00Z")  # trước khi có kế hoạch nào
    assert trade["planId"] is None


def test_open_trade_explicit_plan_id_still_respected(auth):
    active = _daily_plan(auth)
    other_plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "Khác", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-23", "effectiveTo": "2026-08-23", "strategy": "",
        "targetProfit": 100, "maxDrawdown": 50, "size": 0.1, "maxSize": 0.1,
        "timeStart": "00:00", "timeEnd": "23:59",
        "maxTradesPerHour": 5, "maxPositions": 20, "maxLosses": 20,
    }).json()
    trade = _open(auth, openedAt="2026-08-22T02:42:00Z", planId=other_plan["id"])
    assert trade["planId"] == other_plan["id"] != active["id"]
