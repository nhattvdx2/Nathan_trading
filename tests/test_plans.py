from __future__ import annotations


def _daily_body(**overrides):
    body = {
        "timeframe": "daily",
        "name": "Kế hoạch ngày 22/08",
        "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22",
        "strategy": "Breakout khung H4",
        "targetProfit": 1200, "maxDrawdown": 600, "size": 0.5, "maxSize": 1.5,
        "timeStart": "14:00", "timeEnd": "18:00",
        "maxTradesPerHour": 2, "maxPositions": 6, "maxLosses": 3,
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
        "allocation": "XAU/USD, NAS100, SPX500",
    }
    body.update(overrides)
    return body


def test_create_daily_plan(auth):
    resp = auth.post("/api/v1/plans", json=_daily_body())
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["status"] == "pending"
    assert body["daily"]["targetProfit"] == 1200.0
    assert body["daily"]["maxSize"] == 1.5
    assert body["monthly"] is None
    assert body["tradeCount"] == 0


def test_create_monthly_plan(auth):
    resp = auth.post("/api/v1/plans", json=_monthly_body())
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["monthly"]["allocation"] == "XAU/USD, NAS100, SPX500"
    assert body["daily"] is None


def test_name_strategy_allocation_accept_up_to_10000_chars(auth):
    """name/strategy/allocation cho phép tới 10.000 ký tự — quá thì 422."""
    long_text = "x" * 10_000
    too_long = "x" * 10_001

    resp = auth.post("/api/v1/plans", json=_daily_body(name=long_text, strategy=long_text))
    assert resp.status_code == 201, resp.text
    assert resp.json()["name"] == long_text
    assert resp.json()["strategy"] == long_text

    resp = auth.post("/api/v1/plans", json=_daily_body(name=too_long))
    assert resp.status_code == 422

    resp = auth.post("/api/v1/plans", json=_monthly_body(allocation=long_text))
    assert resp.status_code == 201, resp.text
    assert resp.json()["monthly"]["allocation"] == long_text

    resp = auth.post("/api/v1/plans", json=_monthly_body(allocation=too_long))
    assert resp.status_code == 422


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


def test_max_size_must_be_at_least_size(auth):
    """maxSize là trần khối lượng cả vị thế sau khi nhồi lệnh — không thể nhỏ
    hơn size (khối lượng lệnh khởi đầu)."""
    resp = auth.post("/api/v1/plans", json=_daily_body(size=1.0, maxSize=0.5))
    assert resp.status_code == 422
    assert resp.json()["error"]["field"] == "maxSize"


def test_monthly_allocation_is_free_text_no_total_check(auth):
    """allocation không còn là danh sách trọng số phải tổng 100% — chỉ là text tự do."""
    resp = auth.post("/api/v1/plans", json=_monthly_body(allocation="Vàng và chỉ số, chưa chốt tỷ trọng"))
    assert resp.status_code == 201, resp.text
    assert resp.json()["monthly"]["allocation"] == "Vàng và chỉ số, chưa chốt tỷ trọng"


def test_symbol_inactive_or_missing(auth):
    resp = auth.post("/api/v1/plans", json=_daily_body(symbolCode="NOPE"))
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "symbol_not_found"


def test_second_daily_plan_same_day_succeeds(auth):
    """Trước đây tạo kế hoạch ngày thứ hai cùng ngày báo 409 plan_period_overlaps
    — kế hoạch không còn gắn với một mã cụ thể nên luật chồng khoảng theo mã bỏ
    đi; nhiều kế hoạch pending cùng ngày là cách dùng bình thường (chọn 1 để
    activate)."""
    first = auth.post("/api/v1/plans", json=_daily_body())
    assert first.status_code == 201, first.text
    second = auth.post("/api/v1/plans", json=_daily_body(name="Kế hoạch ngày (bản 2)"))
    assert second.status_code == 201, second.text


def test_second_monthly_plan_same_period_succeeds(auth):
    first = auth.post("/api/v1/plans", json=_monthly_body())
    assert first.status_code == 201, first.text
    second = auth.post("/api/v1/plans", json=_monthly_body(name="Kế hoạch tháng (bản 2)"))
    assert second.status_code == 201, second.text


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


def test_delete_finished_plan_with_trades_unlinks_instead_of_blocking(auth):
    """done/cancelled thì xoá được dù còn lệnh gắn vào — lệnh không bị xoá, chỉ mất plan_id."""
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "planId": p["id"],
    }).json()

    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"})

    resp = auth.delete(f"/api/v1/plans/{p['id']}")
    assert resp.status_code == 204, resp.text
    assert auth.get(f"/api/v1/plans/{p['id']}").status_code == 404

    open_trades = auth.get("/api/v1/trades?status=open").json()["items"]
    still_here = next(t for t in open_trades if t["id"] == trade["id"])
    assert still_here["planId"] is None


def test_failed_monthly_create_leaves_no_rows(auth):
    bad = _monthly_body(endCapital=1)  # <= startCapital, thất bại trước khi ghi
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


def test_patch_daily_max_size_revalidated_against_existing(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()  # size=0.5, maxSize=1.5
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"maxSize": 0.1})
    assert resp.status_code == 422
    assert resp.json()["error"]["field"] == "maxSize"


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


def test_patch_full_daily_edit_form(auth):
    """Đúng bộ trường Form kế hoạch gửi khi bấm "Sửa" — không kèm symbolCode/timeframe/status."""
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "name": "Kế hoạch ngày 22/08 (sửa)",
        "direction": "buy",
        "strategy": "Breakout khung H1",
        "targetProfit": 1500, "maxDrawdown": 700, "size": 0.8, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 4, "maxLosses": 2,
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Kế hoạch ngày 22/08 (sửa)"
    assert body["direction"] == "buy"
    assert body["symbolCode"] == "XAU/USD"
    assert body["daily"]["targetProfit"] == 1500.0
    assert body["daily"]["timeStart"] == "09:00"


def test_patch_full_monthly_edit_form(auth):
    p = auth.post("/api/v1/plans", json=_monthly_body()).json()
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "name": "Kế hoạch tháng 08/2026 (sửa)",
        "direction": "sell",
        "strategy": "Đảo chiều",
        "startCapital": 60000, "endCapital": 66000,
        "dailyTarget": 400, "dailyMaxDrawdown": 200, "maxSize": 3,
        "allocation": "XAU/USD, NAS100",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Kế hoạch tháng 08/2026 (sửa)"
    assert body["monthly"]["endCapital"] == 66000.0
    assert body["monthly"]["allocation"] == "XAU/USD, NAS100"


def test_pending_and_active_plans_have_no_result(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    assert p["result"] is None
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    active = auth.get(f"/api/v1/plans/{p['id']}").json()
    assert active["result"] is None


def test_finished_daily_plan_includes_result(auth):
    p = auth.post("/api/v1/plans", json=_daily_body(targetProfit=100)).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")

    root = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "openedAt": "2026-08-22T14:00:00Z",
        "closePrice": 2010.0, "closedAt": "2026-08-22T14:10:00Z",
        "planId": p["id"],
    }).json()
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2005.0,
        "openedAt": "2026-08-22T14:05:00Z",
        "closePrice": 2010.0, "closedAt": "2026-08-22T14:10:00Z",
        "planId": p["id"], "parentTradeId": root["id"],
    })
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "sell", "size": 0.1, "openPrice": 2020.0,
        "openedAt": "2026-08-22T15:00:00Z",
        "closePrice": 2030.0, "closedAt": "2026-08-22T15:20:00Z",
        "planId": p["id"],
    })

    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"})
    # total_seconds/rest_seconds giờ tính từ started_at/ended_at THỰC TẾ, không
    # phải khung time_start/time_end cấu hình — chốt lại khung thực tế 4 tiếng
    # (14:00-18:00) để so được với các số cố định bên dưới; started_at/ended_at
    # là hai trường DUY NHẤT còn sửa được sau khi done (xem patch()).
    done = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-22T14:00:00Z", "endedAt": "2026-08-22T18:00:00Z",
    }).json()
    result = done["result"]
    assert result == {
        "positions": 2,        # 1 lệnh gốc "buy" + 1 lệnh gốc "sell", lệnh nhồi thêm không tính
        "orders": 3,
        "winCount": 2,          # hai lệnh mua thắng theo giá lên
        "lossCount": 1,         # lệnh bán lỗ theo giá lên
        "achievedPnl": result["achievedPnl"],
        "avgTradeSeconds": 700.0,   # (600 + 300 + 1200) / 3, KHÔNG khử trùng lặp — đo tốc độ mỗi lệnh
        "totalSeconds": 14400.0,
        # busy gộp trùng: lệnh nhồi 14:05–14:10 nằm TRỌN trong lệnh gốc 14:00–14:10
        # nên không cộng thêm — chỉ còn 14:00–14:10 (600s) + 15:00–15:20 (1200s) = 1800s bận.
        "restSeconds": 12600.0,     # 14400 - 1800 giây bận (đã gộp trùng)
        "verdict": result["verdict"],
        "alerts": result["alerts"],
    }
    assert result["verdict"] in ("pass", "fail")


def test_finishing_daily_plan_snapshots_risk_alerts(auth):
    """Cảnh báo rủi ro (cùng 5 ngưỡng như /overview) được CHỤP LẠI lúc kế
    hoạch NGÀY chuyển done/cancelled — đọc lại sau đó vẫn thấy dù lệnh đã
    đóng hết, khác với /overview vốn tính lại real-time và sẽ không còn thấy
    được nữa một khi kế hoạch kết thúc."""
    p = auth.post("/api/v1/plans", json=_daily_body(maxLosses=1)).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")

    # KHÔNG truyền openedAt/closedAt => ctx.now — cảnh báo lọc trade kể từ
    # activated_at (thật, giờ hệ thống lúc test chạy), lệnh gắn ngày cứng
    # trong quá khứ (như các test result() khác) sẽ bị lọc mất.
    for _ in range(2):
        losing = auth.post("/api/v1/trades", json={
            "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
            "planId": p["id"],
        }).json()
        auth.put(f"/api/v1/trades/{losing['id']}/close", json={"closePrice": 1990.0})

    done = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"}).json()
    assert {"code": "max_losses", "current": 2, "limit": 1} in done["result"]["alerts"]

    # Đọc lại sau đó vẫn thấy — đây là snapshot đã lưu, không tính lại real-time.
    refetched = auth.get(f"/api/v1/plans/{p['id']}").json()
    assert {"code": "max_losses", "current": 2, "limit": 1} in refetched["result"]["alerts"]


def test_daily_plan_without_breaches_has_empty_alerts(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")

    done = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"}).json()
    assert done["result"]["alerts"] == []


def test_finishing_daily_plan_auto_links_trades_missed_while_not_active(auth):
    """Lệnh mở trong lúc kế hoạch bị hạ tạm về pending (không active) không được
    open_trade() auto-link — trước fix, "Hoàn thành" không resync lại nên card
    hiện 0 vị thế dù tài khoản đã thực sự vào lệnh trong khung giờ của kế
    hoạch. started_at set từ lần activate() đầu vẫn còn nguyên sau khi hạ về
    pending (không trường nào xoá nó), nên finishing_daily có đủ mốc để quét
    lại lúc "Hoàn thành"/"Thất bại".

    time.sleep xen giữa để started_at/opened_at/ended_at rơi vào ba giây khác
    nhau — now() bị làm tròn xuống giây (xem app/core/security.py), một test
    chạy đủ nhanh có thể khiến started_at == ended_at, làm link_within_window
    (khoảng nửa-mở [start, end)) loại bỏ chính lệnh đang muốn kiểm tra dù fix
    hoàn toàn đúng."""
    import time

    p = auth.post("/api/v1/plans", json=_daily_body(targetProfit=100)).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    demoted = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "pending"}).json()
    assert demoted["status"] == "pending"
    assert demoted["startedAt"] is not None  # vẫn giữ mốc activate() lần đầu

    time.sleep(1.1)
    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
    }).json()
    assert trade["planId"] is None  # không active lúc mở → open_trade() không tự gắn

    time.sleep(1.1)
    cancelled = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"}).json()
    result = cancelled["result"]
    assert result["positions"] == 1
    assert result["orders"] == 1

    linked = auth.get(f"/api/v1/trades/{trade['id']}").json()
    assert linked["planId"] == p["id"]


def test_result_busy_seconds_merges_overlapping_addons_instead_of_summing(auth):
    """3 lệnh (1 gốc + 2 nhồi) đều mở/đóng trùng khung 14:00-16:00 (2 tiếng).
    Cộng thô (bug cũ) ra 3x2=6 tiếng bận, vượt cả totalSeconds (4 tiếng) →
    restSeconds bị kẹp về 0 một cách giả tạo dù thực tế còn nguyên 2 tiếng
    trống. Gộp trùng đúng (fix) phải ra đúng 2 tiếng bận → còn 2 tiếng trống."""
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")

    root = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "openedAt": "2026-08-22T14:00:00Z",
        "closePrice": 2010.0, "closedAt": "2026-08-22T16:00:00Z",
        "planId": p["id"],
    }).json()
    for _ in range(2):
        auth.post("/api/v1/trades", json={
            "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
            "openedAt": "2026-08-22T14:00:00Z",
            "closePrice": 2010.0, "closedAt": "2026-08-22T16:00:00Z",
            "planId": p["id"], "parentTradeId": root["id"],
        })

    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"})
    # total_seconds tính từ started_at/ended_at thực tế — chốt lại khung 4 tiếng
    # (14:00-18:00) để so được với số cứng bên dưới.
    done = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-22T14:00:00Z", "endedAt": "2026-08-22T18:00:00Z",
    }).json()
    result = done["result"]
    assert result["totalSeconds"] == 14400.0        # khung 14:00-18:00
    assert result["restSeconds"] == 7200.0           # 4h - 2h bận (gộp trùng), KHÔNG phải 0


def test_cancelled_daily_plan_with_no_trades_still_has_result(auth):
    p = auth.post("/api/v1/plans", json=_daily_body(targetProfit=100)).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"})
    # total_seconds/rest_seconds tính từ started_at/ended_at THỰC TẾ — chốt lại
    # khung cố định để so được với số cứng bên dưới (xem test ở trên).
    cancelled = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-22T14:00:00Z", "endedAt": "2026-08-22T18:00:00Z",
    }).json()
    result = cancelled["result"]
    assert result == {
        "positions": 0, "orders": 0, "winCount": 0, "lossCount": 0,
        "achievedPnl": 0.0, "avgTradeSeconds": None,
        "totalSeconds": 14400.0, "restSeconds": 14400.0,  # không lệnh nào → toàn bộ là nghỉ
        "verdict": "fail",
        "alerts": [],
    }


def test_patch_timing_blocked_before_finished(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"startedAt": "2026-08-22T06:00:00Z"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "plan_not_finished"

    auth.post(f"/api/v1/plans/{p['id']}/activate")
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"startedAt": "2026-08-22T06:00:00Z"})
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "plan_not_finished"


def test_patch_timing_allowed_after_finished(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"})

    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-21T23:00:00Z", "endedAt": "2026-08-22T09:00:00Z",
    })
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["startedAt"] == "2026-08-21T23:00:00Z"
    assert body["endedAt"] == "2026-08-22T09:00:00Z"
    # Khoá "không sửa được gì khác" vẫn còn nguyên cho các trường thường.
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={"name": "đổi tên"})
    assert resp.status_code == 409


def test_patch_timing_rejects_ended_before_started(auth):
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"})

    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-22T09:00:00Z", "endedAt": "2026-08-22T06:00:00Z",
    })
    assert resp.status_code == 422, resp.text
    assert resp.json()["error"]["code"] == "ended_at_must_follow_started_at"


def test_patch_timing_changes_result_window(auth):
    """total_seconds/rest_seconds tính từ started_at/ended_at THỰC TẾ — sửa lại
    khung giờ sau khi done/cancelled phải đổi luôn total_seconds theo, không
    còn cố định theo time_start/time_end cấu hình sẵn như trước."""
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"})

    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-21T00:00:00Z", "endedAt": "2026-08-23T00:00:00Z",
    })
    after = resp.json()["result"]["totalSeconds"]
    assert after == 172800.0  # đúng 2 ngày (172800s), khớp startedAt/endedAt mới


def _trade_body(**overrides):
    body = {
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
        "openedAt": "2026-08-22T15:00:00Z",
        "closePrice": 2010.0, "closedAt": "2026-08-22T15:10:00Z",
    }
    body.update(overrides)
    return body


def test_patch_timing_links_trades_newly_inside_window(auth):
    """Lệnh chưa gắn plan nào, rơi vào khung startedAt/endedAt mới → tự động gắn."""
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    trade = auth.post("/api/v1/trades", json=_trade_body()).json()
    assert trade["planId"] is None

    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"})

    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        "startedAt": "2026-08-22T14:00:00Z", "endedAt": "2026-08-22T18:00:00Z",
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["result"]["positions"] == 1

    history = auth.get("/api/v1/trades").json()["items"]
    linked_trade = next(t for t in history if t["id"] == trade["id"])
    assert linked_trade["planId"] == p["id"]


def test_patch_timing_unlinks_trades_now_outside_window(auth):
    """Lệnh đang gắn plan mà khung giờ mới thu hẹp lại, đẩy lệnh ra ngoài → tự gỡ."""
    p = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")

    trade = auth.post("/api/v1/trades", json=_trade_body(planId=p["id"])).json()
    assert trade["planId"] == p["id"]

    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"})
    resp = auth.patch(f"/api/v1/plans/{p['id']}", json={
        # Khung mới không còn phủ 15:00 — trade phải bị gỡ plan_id.
        "startedAt": "2026-08-22T16:00:00Z", "endedAt": "2026-08-22T18:00:00Z",
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["result"]["positions"] == 0

    history = auth.get("/api/v1/trades").json()["items"]
    updated_trade = next(t for t in history if t["id"] == trade["id"])
    assert updated_trade["planId"] is None


def test_patch_timing_does_not_steal_trades_linked_to_another_plan(auth):
    """Resync không được cướp lệnh đã gắn một plan KHÁC."""
    p1 = auth.post("/api/v1/plans", json=_daily_body(name="Plan 1")).json()
    p2 = auth.post("/api/v1/plans", json=_daily_body(name="Plan 2", effectiveFrom="2026-08-23", effectiveTo="2026-08-23")).json()

    trade = auth.post("/api/v1/trades", json=_trade_body(planId=p1["id"])).json()
    assert trade["planId"] == p1["id"]

    auth.post(f"/api/v1/plans/{p2['id']}/activate")
    auth.patch(f"/api/v1/plans/{p2['id']}", json={"status": "done"})
    resp = auth.patch(f"/api/v1/plans/{p2['id']}", json={
        # Khung giờ của p2 trùng với lúc trade mở, nhưng trade đã thuộc p1.
        "startedAt": "2026-08-22T14:00:00Z", "endedAt": "2026-08-22T18:00:00Z",
    })
    assert resp.status_code == 200, resp.text
    assert resp.json()["result"]["positions"] == 0  # không cướp được lệnh của p1

    p1_after = auth.get(f"/api/v1/plans/{p1['id']}").json()
    assert p1_after["tradeCount"] == 1  # p1 vẫn còn giữ lệnh của nó


# --------------------------------------------------------------- mở lại / giai đoạn
#
# Các kế hoạch tháng (vd "Giai đoạn 1", "Giai đoạn 2"...) là một bộ mẫu CỐ
# ĐỊNH, dựng sẵn để chọn nhanh — "mở lại" đưa CHÍNH kế hoạch đó (không tạo
# bản ghi mới) về pending để chạy lại; thanh lịch sử "giai đoạn" nuôi từ
# plan_stage_runs (nhật ký mỗi lần done/cancelled), độc lập với trạng thái
# hiện tại của kế hoạch — xem migration 0010 và plan_service.py.

def test_stage_history_empty_until_first_activation(auth):
    """Kế hoạch tháng mới tạo (pending) chưa từng "đánh dấu thực hiện" thì
    KHÔNG lên thanh lịch sử — thanh trống cho tới lần kích hoạt đầu tiên."""
    auth.post("/api/v1/plans", json=_monthly_body())
    auth.post("/api/v1/plans", json=_monthly_body(name="Kế hoạch tháng khác"))

    resp = auth.get("/api/v1/plans/monthly/stage-history")
    assert resp.status_code == 200, resp.text
    assert resp.json()["items"] == []


def test_reopen_reuses_same_plan_not_a_clone(auth):
    """"Mở lại" đưa CHÍNH kế hoạch đã done về pending — KHÔNG tạo bản ghi
    mới, không đổi cấu hình. Kết cục lần chạy vừa xong vẫn còn nguyên trên
    thanh lịch sử (xem test_monthly_stage_history_survives_reopen)."""
    p = auth.post("/api/v1/plans", json=_monthly_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    done = auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "done"}).json()
    assert done["endedAt"] is not None

    resp = auth.post(f"/api/v1/plans/{p['id']}/reopen")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == p["id"]  # CHÍNH nó, không phải bản ghi mới
    assert body["status"] == "pending"
    assert body["endedAt"] is None
    assert body["monthly"] == p["monthly"]

    # Kích hoạt lại được như một kế hoạch pending bình thường.
    activated = auth.post(f"/api/v1/plans/{p['id']}/activate")
    assert activated.status_code == 200, activated.text
    assert activated.json()["activated"]["status"] == "active"


def test_reopen_cancelled_monthly_plan_too(auth):
    """"Thất bại" (cancelled) mở lại được y hệt "Hoàn thành" (done)."""
    p = auth.post("/api/v1/plans", json=_monthly_body()).json()
    auth.post(f"/api/v1/plans/{p['id']}/activate")
    auth.patch(f"/api/v1/plans/{p['id']}", json={"status": "cancelled"})

    resp = auth.post(f"/api/v1/plans/{p['id']}/reopen")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == p["id"]
    assert body["status"] == "pending"


def test_reopen_daily_plan_rejected(auth):
    """Chỉ mở lại được kế hoạch THÁNG — kế hoạch ngày bị chặn dù done hay cancelled."""
    p1 = auth.post("/api/v1/plans", json=_daily_body()).json()
    auth.post(f"/api/v1/plans/{p1['id']}/activate")
    auth.patch(f"/api/v1/plans/{p1['id']}", json={"status": "done"})
    resp = auth.post(f"/api/v1/plans/{p1['id']}/reopen")
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "plan_reopen_not_allowed"

    p2 = auth.post("/api/v1/plans", json=_daily_body(effectiveFrom="2026-08-23", effectiveTo="2026-08-23")).json()
    auth.post(f"/api/v1/plans/{p2['id']}/activate")
    auth.patch(f"/api/v1/plans/{p2['id']}", json={"status": "cancelled"})
    resp = auth.post(f"/api/v1/plans/{p2['id']}/reopen")
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "plan_reopen_not_allowed"


def test_reopen_unfinished_monthly_plan_rejected(auth):
    """Chưa done/cancelled thì không có gì để "mở lại" cả."""
    p = auth.post("/api/v1/plans", json=_monthly_body()).json()
    resp = auth.post(f"/api/v1/plans/{p['id']}/reopen")
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "plan_reopen_not_allowed"

    auth.post(f"/api/v1/plans/{p['id']}/activate")
    resp = auth.post(f"/api/v1/plans/{p['id']}/reopen")
    assert resp.status_code == 409, resp.text
    assert resp.json()["error"]["code"] == "plan_reopen_not_allowed"


def test_monthly_stage_history_survives_reopen(auth):
    """Tái hiện đúng ví dụ người dùng mô tả:
    GD1 hoàn thành (+lãi) → GD2 thất bại (-lỗ) → mở lại GD1 (CHÍNH nó, không
    phải bản mới) → GD1 kích hoạt lại → GD1 lần đầu vẫn còn nguyên trên
    thanh, GD1 lần hai xuất hiện thêm như một nút MỚI, giai đoạn quay về 1."""
    gd1 = auth.post("/api/v1/plans", json=_monthly_body(name="Giai đoạn 1")).json()
    activated1 = auth.post(f"/api/v1/plans/{gd1['id']}/activate").json()["activated"]["activatedAt"]

    # Chỉ có một kế hoạch, đang active — thanh lịch sử: 1 nút, chưa có kết cục.
    items = auth.get("/api/v1/plans/monthly/stage-history").json()["items"]
    assert len(items) == 1
    assert items[0]["status"] == "active"
    assert items[0]["stage"] == 1
    assert items[0]["achievedPnl"] is None

    auth.post("/api/v1/trades", json=_trade_body(
        openPrice=2000.0, closePrice=2020.0, planId=gd1["id"],
        openedAt=activated1, closedAt=activated1,
    ))
    auth.patch(f"/api/v1/plans/{gd1['id']}", json={"status": "done"})

    gd2 = auth.post("/api/v1/plans", json=_monthly_body(name="Giai đoạn 2")).json()
    activated2 = auth.post(f"/api/v1/plans/{gd2['id']}/activate").json()["activated"]["activatedAt"]
    auth.post("/api/v1/trades", json=_trade_body(
        openPrice=2020.0, closePrice=2005.0, planId=gd2["id"],
        openedAt=activated2, closedAt=activated2,
    ))
    auth.patch(f"/api/v1/plans/{gd2['id']}", json={"status": "cancelled"})

    items = auth.get("/api/v1/plans/monthly/stage-history").json()["items"]
    assert len(items) == 2
    assert items[0]["stage"] == 1 and items[0]["status"] == "done" and items[0]["achievedPnl"] > 0
    assert items[1]["stage"] == 2 and items[1]["status"] == "cancelled" and items[1]["achievedPnl"] < 0
    first_run_node_id = items[0]["id"]

    # Mở lại GD1 — CHÍNH nó về pending, chưa activate thì chưa lên thanh, và
    # dòng nhật ký của lần chạy đầu (đã done +lãi) vẫn còn nguyên.
    reopened = auth.post(f"/api/v1/plans/{gd1['id']}/reopen").json()
    assert reopened["id"] == gd1["id"]
    items = auth.get("/api/v1/plans/monthly/stage-history").json()["items"]
    assert len(items) == 2
    assert items[0]["id"] == first_run_node_id
    assert items[0]["achievedPnl"] > 0  # không bị xoá/tính lại khi mở lại

    # Kích hoạt lại đúng plan_id đó (GD1) — lần chạy thứ hai.
    auth.post(f"/api/v1/plans/{gd1['id']}/activate")
    items = auth.get("/api/v1/plans/monthly/stage-history").json()["items"]
    assert len(items) == 3
    assert items[0]["id"] == first_run_node_id  # lần chạy đầu của GD1 vẫn còn
    assert items[2]["status"] == "active"
    assert items[2]["stage"] == 1  # "Thất bại" của GD2 đưa giai đoạn về lại 1
    assert items[2]["achievedPnl"] is None


def test_monthly_stage_history_second_run_pnl_isolated_from_first(auth):
    """Lần chạy thứ hai (sau khi mở lại) chỉ tính lệnh mở TỪ lúc kích hoạt
    lại — không cộng gộp lệnh của lần chạy trước vào."""
    gd1 = auth.post("/api/v1/plans", json=_monthly_body(name="Giai đoạn 1")).json()
    run1_started = auth.post(f"/api/v1/plans/{gd1['id']}/activate").json()["activated"]["activatedAt"]
    auth.post("/api/v1/trades", json=_trade_body(
        openPrice=2000.0, closePrice=2020.0, planId=gd1["id"],
        openedAt=run1_started, closedAt=run1_started,
    ))
    auth.patch(f"/api/v1/plans/{gd1['id']}", json={"status": "done"})

    auth.post(f"/api/v1/plans/{gd1['id']}/reopen")
    run2_started = auth.post(f"/api/v1/plans/{gd1['id']}/activate").json()["activated"]["activatedAt"]
    auth.post("/api/v1/trades", json=_trade_body(
        openPrice=2020.0, closePrice=2005.0, planId=gd1["id"],
        openedAt=run2_started, closedAt=run2_started,
    ))
    auth.patch(f"/api/v1/plans/{gd1['id']}", json={"status": "cancelled"})

    items = auth.get("/api/v1/plans/monthly/stage-history").json()["items"]
    assert len(items) == 2
    assert items[0]["achievedPnl"] > 0   # lần 1: lãi
    assert items[1]["achievedPnl"] < 0   # lần 2: lỗ, KHÔNG cộng lãi của lần 1
