from __future__ import annotations


def test_fresh_account_equity_equals_initial_capital(auth):
    resp = auth.get("/api/v1/account")
    assert resp.status_code == 200
    body = resp.json()
    assert body["equity"] == 50000.0
    assert body["breakdown"]["initialCapital"] == 50000.0
    assert body["breakdown"]["netCashFlow"] == 0.0
    assert body["breakdown"]["realizedPnl"] == 0.0
    assert body["breakdown"]["floatingPnl"] == 0.0


def test_deposit_and_withdraw_affect_net_cash_flow(auth):
    auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 5000,
    })
    auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-02T00:00:00Z", "direction": "withdraw", "amount": 1000,
    })
    resp = auth.get("/api/v1/account")
    body = resp.json()
    assert body["breakdown"]["netCashFlow"] == 4000.0
    assert body["equity"] == 54000.0


def test_realized_pnl_is_net_of_fee(auth):
    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
    }).json()
    auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2010.0, "fee": 5.0})
    body = auth.get("/api/v1/account").json()
    # (2010-2000)*1*100 = 1000, cộng fee 5 (số ký hiệu, dương = được hoàn/thưởng) => 1005
    assert body["breakdown"]["realizedPnl"] == 1005.0


def test_breakdown_sums_to_equity(auth):
    auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 2000,
    })
    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "EUR/USD", "direction": "sell", "size": 1.0, "openPrice": 1.1000,
    }).json()
    auth.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 1.0950})
    body = auth.get("/api/v1/account").json()
    b = body["breakdown"]
    # floatingPnl KHÔNG cộng vào equity — chỉ ba thành phần đầu.
    total = round(b["initialCapital"] + b["netCashFlow"] + b["realizedPnl"], 2)
    assert total == body["equity"]


def test_floating_pnl_of_open_trade_not_counted_in_equity(auth):
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
    })
    auth.put("/api/v1/quotes/XAU%2FUSD", json={"mid": 2050.0})
    body = auth.get("/api/v1/account").json()
    # (2050-2000)*0.1*100 = 500 lãi trôi — không được cộng vào vốn hiện có.
    assert body["breakdown"]["floatingPnl"] == 500.0
    assert body["equity"] == 50000.0


def test_open_trade_without_quote_marks_stale(auth):
    auth.post("/api/v1/trades", json={
        "symbolCode": "GBP/USD", "direction": "buy", "size": 1.0, "openPrice": 1.25,
    })
    body = auth.get("/api/v1/account").json()
    assert body["quotesStale"] is True


def test_cash_flow_amount_must_be_positive(auth):
    resp = auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": -100,
    })
    assert resp.status_code == 422


def test_cash_flow_future_date_rejected(auth):
    resp = auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2099-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    })
    assert resp.status_code == 422


def test_delete_cash_flow(auth):
    created = auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    }).json()
    resp = auth.delete(f"/api/v1/cash-flows/{created['id']}")
    assert resp.status_code == 204

    missing = auth.delete(f"/api/v1/cash-flows/{created['id']}")
    assert missing.status_code == 404


def test_update_cash_flow(auth):
    created = auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    }).json()
    resp = auth.put(f"/api/v1/cash-flows/{created['id']}", json={
        "occurredAt": "2026-01-02T00:00:00Z", "direction": "withdraw", "amount": 250,
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["direction"] == "withdraw"
    assert body["amount"] == 250.0
    assert body["occurredAt"] == "2026-01-02T00:00:00Z"

    account = auth.get("/api/v1/account").json()
    assert account["breakdown"]["netCashFlow"] == -250.0


def test_update_cash_flow_not_found(auth):
    resp = auth.put("/api/v1/cash-flows/does-not-exist", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    })
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "cash_flow_not_found"


def test_update_cash_flow_future_date_rejected(auth):
    created = auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    }).json()
    resp = auth.put(f"/api/v1/cash-flows/{created['id']}", json={
        "occurredAt": "2099-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    })
    assert resp.status_code == 422


def test_cash_flow_list_summary(auth):
    auth.post("/api/v1/cash-flows", json={"occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 300})
    auth.post("/api/v1/cash-flows", json={"occurredAt": "2026-01-02T00:00:00Z", "direction": "withdraw", "amount": 100})
    body = auth.get("/api/v1/cash-flows").json()
    assert body["summary"]["totalDeposit"] == 300.0
    assert body["summary"]["totalWithdraw"] == 100.0
    assert body["summary"]["netFlow"] == 200.0
    assert body["total"] == 2


def test_cash_flow_filter_by_direction(auth):
    auth.post("/api/v1/cash-flows", json={"occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 300})
    auth.post("/api/v1/cash-flows", json={"occurredAt": "2026-01-02T00:00:00Z", "direction": "withdraw", "amount": 100})

    deposits = auth.get("/api/v1/cash-flows?direction=deposit").json()
    assert deposits["total"] == 1
    assert deposits["items"][0]["direction"] == "deposit"
    # summary vẫn tính trên toàn tập lọc theo direction, không phải toàn bảng
    assert deposits["summary"]["totalDeposit"] == 300.0
    assert deposits["summary"]["totalWithdraw"] == 0.0

    withdrawals = auth.get("/api/v1/cash-flows?direction=withdraw").json()
    assert withdrawals["total"] == 1
    assert withdrawals["items"][0]["direction"] == "withdraw"


def test_cash_flow_unknown_direction_rejected(auth):
    resp = auth.get("/api/v1/cash-flows?direction=bogus")
    assert resp.status_code == 422


# ------------------------------------------------------------ nhiều tài khoản

def test_new_user_has_exactly_one_account_listed(auth):
    body = auth.get("/api/v1/accounts").json()
    assert len(body["items"]) == 1
    assert body["items"][0]["isActive"] is True
    assert body["items"][0]["equity"] == 50000.0


def test_create_account_appears_in_list_and_is_not_active(auth):
    created = auth.post("/api/v1/accounts", json={
        "name": "Tài khoản live sàn A", "baseCurrency": "USD", "initialCapital": 1000,
    })
    assert created.status_code == 201
    body = created.json()
    assert body["name"] == "Tài khoản live sàn A"
    assert body["equity"] == 1000.0
    assert body["isActive"] is False

    listed = auth.get("/api/v1/accounts").json()["items"]
    assert len(listed) == 2
    assert sum(1 for a in listed if a["isActive"]) == 1


def test_update_account(auth):
    created = auth.post("/api/v1/accounts", json={
        "name": "Cũ", "baseCurrency": "USD", "initialCapital": 100,
    }).json()
    resp = auth.patch(f"/api/v1/accounts/{created['id']}", json={
        "name": "Mới", "baseCurrency": "EUR", "initialCapital": 500,
    })
    assert resp.status_code == 200
    body = resp.json()
    assert body["name"] == "Mới"
    assert body["baseCurrency"] == "EUR"
    assert body["initialCapital"] == 500.0


def test_update_account_not_found(auth):
    resp = auth.patch("/api/v1/accounts/does-not-exist", json={
        "name": "x", "baseCurrency": "USD", "initialCapital": 0,
    })
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "account_not_found"


def test_delete_non_active_account(auth):
    created = auth.post("/api/v1/accounts", json={
        "name": "Phụ", "baseCurrency": "USD", "initialCapital": 0,
    }).json()
    resp = auth.delete(f"/api/v1/accounts/{created['id']}")
    assert resp.status_code == 204

    listed = auth.get("/api/v1/accounts").json()["items"]
    assert len(listed) == 1


def test_cannot_delete_last_account(auth):
    only = auth.get("/api/v1/accounts").json()["items"][0]
    resp = auth.delete(f"/api/v1/accounts/{only['id']}")
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "last_account"


def test_delete_active_account_reassigns_active_to_remaining(auth):
    second = auth.post("/api/v1/accounts", json={
        "name": "Phụ", "baseCurrency": "USD", "initialCapital": 0,
    }).json()
    active = next(a for a in auth.get("/api/v1/accounts").json()["items"] if a["isActive"])

    resp = auth.delete(f"/api/v1/accounts/{active['id']}")
    assert resp.status_code == 204

    remaining = auth.get("/api/v1/accounts").json()["items"]
    assert len(remaining) == 1
    assert remaining[0]["id"] == second["id"]


def test_delete_account_not_found(auth):
    resp = auth.delete("/api/v1/accounts/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "account_not_found"


def test_create_account_requires_non_negative_initial_capital(auth):
    resp = auth.post("/api/v1/accounts", json={
        "name": "x", "baseCurrency": "USD", "initialCapital": -1,
    })
    assert resp.status_code == 422
