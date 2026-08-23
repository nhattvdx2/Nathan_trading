from __future__ import annotations


def _daily_body(**overrides):
    body = {
        "timeframe": "daily",
        "name": "Kế hoạch ngày 22/08",
        "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22",
        "strategy": "Breakout khung H4",
        "targetProfit": 1200, "maxDrawdown": 600, "size": 0.5,
        "timeStart": "14:00", "timeEnd": "18:00",
        "maxTradesPerHour": 2, "maxTrades": 6, "maxLosses": 3,
    }
    body.update(overrides)
    return body


def _monthly_body(**overrides):
    body = {
        "timeframe": "monthly",
        "name": "Kế hoạch tháng 08/2026",
        "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-01", "effectiveTo": "2026-08-31",
        "strategy": "Theo xu hướng chính",
        "startCapital": 50000, "endCapital": 57000,
        "dailyTarget": 350, "dailyMaxDrawdown": 180, "maxSize": 2,
        "allocation": [
            {"symbolCode": "XAU/USD", "weight": 0.5},
            {"symbolCode": "NAS100", "weight": 0.3},
            {"symbolCode": "SPX500", "weight": 0.2},
        ],
    }
    body.update(overrides)
    return body


def test_create_daily_plan(auth):
    resp = auth.post("/api/v1/plans", json=_daily_body())
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending"
    assert body["daily"]["targetProfit"] == 1200.0
    assert body["monthly"] is None
    assert body["tradeCount"] == 0


def test_create_monthly_plan(auth):
    resp = auth.post("/api/v1/plans", json=_monthly_body())
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["monthly"]["allocation"] == [
        {"symbolCode": "XAU/USD", "weight": 0.5},
        {"symbolCode": "NAS100", "weight": 0.3},
        {"symbolCode": "SPX500", "weight": 0.2},
    ]
    assert body["daily"] is None


def test_daily_plan_rejects_monthly_fields(auth):
    body = _daily_body()
    body["startCapital"] = 1000  # trường thừa của tab tháng
    resp = auth.post("/api/v1/plans", json=body)
    assert resp.status_code == 422


def test_end_capital_must_exceed_start(auth):
    resp = auth.post("/api/v1/plans", json=_monthly_body(endCapital=1))
    assert resp.status_code == 422


def test_time_end_must_follow_start(auth):
    resp = auth.post("/api/v1/plans", json=_daily_body(timeStart="18:00", timeEnd="14:00"))
    assert resp.status_code == 422


def test_allocation_must_total_100(auth):
    body = _monthly_body(allocation=[
        {"symbolCode": "XAU/USD", "weight": 0.5},
        {"symbolCode": "NAS100", "weight": 0.3},
    ])
    resp = auth.post("/api/v1/plans", json=body)
    assert resp.status_code == 422
    err = resp.json()["error"]
    assert err["code"] == "allocation_must_total_100"
    assert err["params"]["actual"] == 0.8


def test_symbol_inactive_or_missing(auth):
    resp = auth.post("/api/v1/plans", json=_daily_body(symbolCode="NOPE"))
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "symbol_not_found"


def test_overlapping_period_same_symbol_rejected(auth):
    auth.post("/api/v1/plans", json=_daily_body())
    resp = auth.post("/api/v1/plans", json=_daily_body(name="Kế hoạch trùng"))
    assert resp.status_code == 409
    err = resp.json()["error"]
    assert err["code"] == "plan_period_overlaps"
    assert err["params"]["name"] == "Kế hoạch ngày 22/08"


def test_non_overlapping_different_symbol_allowed(auth):
    auth.post("/api/v1/plans", json=_daily_body())
    resp = auth.post("/api/v1/plans", json=_daily_body(name="Khác mã", symbolCode="EUR/USD"))
    assert resp.status_code == 201


def test_activate_demotes_previous_active(auth):
    p1 = auth.post("/api/v1/plans", json=_daily_body(name="P1")).json()
    p2 = auth.post("/api/v1/plans", json=_daily_body(name="P2", symbolCode="EUR/USD")).json()

    r1 = auth.post(f"/api/v1/plans/{p1['id']}/activate")
    assert r1.status_code == 200
    assert r1.json()["demoted"] is None
    assert r1.json()["activated"]["status"] == "active"

    r2 = auth.post(f"/api/v1/plans/{p2['id']}/activate")
    assert r2.status_code == 200
    assert r2.json()["demoted"]["id"] == p1["id"]
    assert r2.json()["demoted"]["status"] == "pending"

    check1 = auth.get(f"/api/v1/plans/{p1['id']}").json()
    assert check1["status"] == "pending"
    check2 = auth.get(f"/api/v1/plans/{p2['id']}").json()
    assert check2["status"] == "active"


def test_activating_active_plan_does_not_touch_monthly(auth):
    daily = auth.post("/api/v1/plans", json=_daily_body()).json()
    monthly = auth.post("/api/v1/plans", json=_monthly_body()).json()
    auth.post(f"/api/v1/plans/{daily['id']}/activate")
    auth.post(f"/api/v1/plans/{monthly['id']}/activate")

    assert auth.get(f"/api/v1/plans/{daily['id']}").json()["status"] == "active"
    assert auth.get(f"/api/v1/plans/{monthly['id']}").json()["status"] == "active"


def test_double_activate_same_plan_conflicts(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    resp = auth.post(f"/api/v1/plans/{p['id']}/activate")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "plan_already_active"


def test_delete_active_plan_blocked(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    resp = auth.delete(f"/api/v1/plans/{p['id']}")
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "plan_is_active"


def test_delete_plan_with_trades_blocked(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "planId": p["id"],
    }).json()
    resp = auth.delete(f"/api/v1/plans/{p['id']}")
    assert resp.status_code == 409
    err = resp.json()["error"]
    assert err["code"] == "plan_has_trades"
    assert err["params"]["count"] == 1

    check = auth.get(f"/api/v1/plans/{p['id']}")
    assert check.status_code == 200  # vẫn còn


def test_delete_pending_plan_succeeds(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    resp = auth.delete(f"/api/v1/plans/{p['id']}")
    assert resp.status_code == 204
    assert auth.get(f"/api/v1/plans/{p['id']}").status_code == 404


def test_failed_monthly_create_leaves_no_rows(auth):
    bad = _monthly_body(allocation=[{"symbolCode": "XAU/USD", "weight": 0.9}])
    resp = auth.post("/api/v1/plans", json=bad)
    assert resp.status_code == 422

    listed = auth.get("/api/v1/plans?timeframe=monthly").json()
    assert listed["items"] == []


def test_plan_not_found_for_missing_or_foreign(auth):
    assert auth.get("/api/v1/plans/does-not-exist").status_code == 404
    assert auth.delete("/api/v1/plans/does-not-exist").status_code == 404
    assert auth.post("/api/v1/plans/does-not-exist/activate").status_code == 404


def test_pending_list_filters_by_status(auth):
    p1 = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post("/api/v1/plans", json=_daily_body(name="P2", symbolCode="EUR/USD"))
    auth.post(f"/api/v1/plans/{p1['id']}/activate")

    pending = auth.get("/api/v1/plans?status=pending").json()["items"]
    assert len(pending) == 1
    assert pending[0]["name"] == "P2"


def test_patch_cancels_pending_plan(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "cancelled"

    # kế hoạch đã kết thúc thì không sửa được nữa
    resp2 = auth.patch(f"/api/v1/plans/{p['id']}", json={"name": "sửa"})
    assert resp2.status_code == 409


def test_patch_daily_time_window_revalidated_against_existing(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    # chỉ sửa timeStart, nhưng kết quả (16:00-14:00 hiện tại) phải sai luật
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"timeStart": "20:00"})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "time_end_must_follow_start"


def test_patch_monthly_end_capital_revalidated_against_existing(auth):
    p = auth.post("/api/v1/plans", json=_monthly_body()).json()
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"endCapital": 100})
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "end_capital_must_exceed_start"


def test_patch_cannot_jump_pending_to_active(auth):
    # "active" không nằm trong PlanPatch.status — schema chặn ngay ở 422,
    # trước khi tới luật chuyển trạng thái ở service. Kích hoạt PHẢI đi qua
    # /activate vì nó còn phải hạ kế hoạch cũ trong cùng transaction.
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "active"})
    assert resp.status_code == 422
