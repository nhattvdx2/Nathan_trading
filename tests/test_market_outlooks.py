from __future__ import annotations


def _body(**overrides):
    body = {
        "timeframe": "1H",
        "trend": "up",
        "supportZone": "2380-2385",
        "resistanceZone": "2400-2405",
        "specialNote": "Chờ NFP tối nay",
        "content": "Chỉ vào lệnh khi giá đóng nến H4 phá vùng 2380-2390.",
    }
    body.update(overrides)
    return body


def test_create_market_outlook(auth):
    resp = auth.post("/api/v1/market-outlooks", json=_body())
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["timeframe"] == "1H"
    assert body["trend"] == "up"
    assert body["supportZone"] == "2380-2385"
    assert body["resistanceZone"] == "2400-2405"
    assert body["specialNote"] == "Chờ NFP tối nay"
    assert body["content"] == "Chỉ vào lệnh khi giá đóng nến H4 phá vùng 2380-2390."


def test_create_h4_outlook_saves_h4_fields(auth):
    resp = auth.post(
        "/api/v1/market-outlooks",
        json=_body(
            timeframe="4H",
            structure="Tăng",
            currentLeg="Nhịp đẩy tăng",
            ema="Giá trên EMA 20/50/200",
            keyLevel="2385",
            invalidation="Đóng H4 dưới 2378",
        ),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["structure"] == "Tăng"
    assert body["currentLeg"] == "Nhịp đẩy tăng"
    assert body["ema"] == "Giá trên EMA 20/50/200"
    assert body["keyLevel"] == "2385"
    assert body["invalidation"] == "Đóng H4 dưới 2378"
    assert body["h1InH4"] == ""
    assert body["m15InH1"] == ""
    assert body["momentum"] == ""


def test_create_h1_outlook_saves_h1_fields(auth):
    resp = auth.post(
        "/api/v1/market-outlooks",
        json=_body(
            timeframe="1H",
            structure="Sideway",
            currentLeg="Hồi giảm",
            ema="Giá quanh EMA 50",
            h1InH4="Hồi về vùng discount H4",
            momentum="Giảm",
        ),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["structure"] == "Sideway"
    assert body["currentLeg"] == "Hồi giảm"
    assert body["ema"] == "Giá quanh EMA 50"
    assert body["h1InH4"] == "Hồi về vùng discount H4"
    assert body["momentum"] == "Giảm"
    assert body["keyLevel"] == ""
    assert body["invalidation"] == ""
    assert body["m15InH1"] == ""


def test_create_m15_outlook_saves_m15_fields(auth):
    resp = auth.post(
        "/api/v1/market-outlooks",
        json=_body(
            timeframe="15M",
            structure="Tăng",
            currentLeg="Tích lũy",
            ema="EMA 20 cắt lên EMA 50",
            m15InH1="M15 đồng thuận với nhịp H1",
            momentum="Tăng",
        ),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["structure"] == "Tăng"
    assert body["currentLeg"] == "Tích lũy"
    assert body["ema"] == "EMA 20 cắt lên EMA 50"
    assert body["m15InH1"] == "M15 đồng thuận với nhịp H1"
    assert body["momentum"] == "Tăng"
    assert body["keyLevel"] == ""
    assert body["invalidation"] == ""
    assert body["h1InH4"] == ""


def test_create_ignores_context_fields_not_used_by_timeframe(auth):
    resp = auth.post(
        "/api/v1/market-outlooks",
        json=_body(timeframe="4H", h1InH4="không hợp lệ", momentum="không hợp lệ"),
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["h1InH4"] == ""
    assert body["momentum"] == ""


def test_create_zones_and_note_default_to_empty(auth):
    resp = auth.post(
        "/api/v1/market-outlooks",
        json={"timeframe": "D", "trend": "sideway", "content": "Chưa rõ xu hướng."},
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["supportZone"] == ""
    assert body["resistanceZone"] == ""
    assert body["specialNote"] == ""


def test_create_special_note_too_long_rejected(auth):
    resp = auth.post("/api/v1/market-outlooks", json=_body(specialNote="x" * 101))
    assert resp.status_code == 422


def test_board_returns_latest_per_timeframe(auth):
    auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản cũ"))
    auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản mới"))
    auth.post("/api/v1/market-outlooks", json=_body(timeframe="4H", content="Khung 4H"))

    resp = auth.get("/api/v1/market-outlooks")
    assert resp.status_code == 200
    items = resp.json()["items"]
    # Sắp theo thứ tự D > 4H > 1H > 15M > 5M, mỗi khung chỉ bản mới nhất.
    assert [i["timeframe"] for i in items] == ["D", "4H"]
    assert next(i for i in items if i["timeframe"] == "D")["content"] == "Bản mới"


def test_create_supersedes_old_active_of_same_timeframe(auth):
    old = auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản cũ")).json()
    new = auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản mới")).json()

    active_items = auth.get("/api/v1/market-outlooks").json()["items"]
    assert [i["id"] for i in active_items] == [new["id"]]

    expired_items = auth.get("/api/v1/market-outlooks?status=expired").json()["items"]
    assert [i["id"] for i in expired_items] == [old["id"]]
    assert expired_items[0]["invalidatedAt"] is not None


def test_update_edits_zones_and_note_in_place(auth):
    created = auth.post("/api/v1/market-outlooks", json=_body()).json()

    resp = auth.patch(
        f"/api/v1/market-outlooks/{created['id']}",
        json={"supportZone": "2390-2392", "specialNote": "Đã huỷ tin"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == created["id"]
    assert body["supportZone"] == "2390-2392"
    assert body["specialNote"] == "Đã huỷ tin"
    assert body["resistanceZone"] == created["resistanceZone"]  # trường không gửi giữ nguyên
    assert body["content"] == created["content"]


def test_update_timeframe_clears_fields_from_previous_timeframe(auth):
    created = auth.post(
        "/api/v1/market-outlooks",
        json=_body(
            timeframe="4H",
            structure="Tăng",
            currentLeg="Nhịp đẩy",
            ema="Trên EMA 50",
            keyLevel="2385",
            invalidation="2378",
        ),
    ).json()

    resp = auth.patch(
        f"/api/v1/market-outlooks/{created['id']}",
        json={"timeframe": "1H", "h1InH4": "Đang hồi trong H4", "momentum": "Giảm"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["structure"] == "Tăng"
    assert body["currentLeg"] == "Nhịp đẩy"
    assert body["ema"] == "Trên EMA 50"
    assert body["keyLevel"] == ""
    assert body["invalidation"] == ""
    assert body["h1InH4"] == "Đang hồi trong H4"
    assert body["momentum"] == "Giảm"


def test_update_changing_timeframe_supersedes_target_timeframe_active(auth):
    d_item = auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản D")).json()
    h1_item = auth.post(
        "/api/v1/market-outlooks", json=_body(timeframe="1H", content="Bản 1H")
    ).json()

    resp = auth.patch(f"/api/v1/market-outlooks/{h1_item['id']}", json={"timeframe": "D"})
    assert resp.status_code == 200, resp.text

    active_items = auth.get("/api/v1/market-outlooks").json()["items"]
    assert [i["id"] for i in active_items] == [h1_item["id"]]

    expired_items = auth.get("/api/v1/market-outlooks?status=expired").json()["items"]
    assert [i["id"] for i in expired_items] == [d_item["id"]]


def test_update_missing_outlook_404(auth):
    resp = auth.patch("/api/v1/market-outlooks/does-not-exist", json={"content": "x"})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "market_outlook_not_found"


def test_invalidate_market_outlook(auth):
    created = auth.post("/api/v1/market-outlooks", json=_body()).json()
    assert created["invalidatedAt"] is None

    resp = auth.post(f"/api/v1/market-outlooks/{created['id']}/invalidate")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == created["id"]
    assert body["invalidatedAt"] is not None


def test_invalidate_missing_outlook_404(auth):
    resp = auth.post("/api/v1/market-outlooks/does-not-exist/invalidate")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "market_outlook_not_found"


def test_reactivate_market_outlook(auth):
    created = auth.post("/api/v1/market-outlooks", json=_body()).json()
    auth.post(f"/api/v1/market-outlooks/{created['id']}/invalidate")

    resp = auth.post(f"/api/v1/market-outlooks/{created['id']}/reactivate")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["id"] == created["id"]
    assert body["invalidatedAt"] is None


def test_reactivate_supersedes_current_active_of_same_timeframe(auth):
    old = auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản cũ")).json()
    new = auth.post("/api/v1/market-outlooks", json=_body(timeframe="D", content="Bản mới")).json()

    resp = auth.post(f"/api/v1/market-outlooks/{old['id']}/reactivate")
    assert resp.status_code == 200, resp.text

    active_items = auth.get("/api/v1/market-outlooks").json()["items"]
    assert [i["id"] for i in active_items] == [old["id"]]

    expired_items = auth.get("/api/v1/market-outlooks?status=expired").json()["items"]
    assert [i["id"] for i in expired_items] == [new["id"]]


def test_reactivate_already_active_rejected(auth):
    created = auth.post("/api/v1/market-outlooks", json=_body()).json()

    resp = auth.post(f"/api/v1/market-outlooks/{created['id']}/reactivate")
    assert resp.status_code == 409


def test_reactivate_missing_outlook_404(auth):
    resp = auth.post("/api/v1/market-outlooks/does-not-exist/reactivate")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "market_outlook_not_found"


def test_delete_market_outlook(auth):
    created = auth.post("/api/v1/market-outlooks", json=_body()).json()

    resp = auth.delete(f"/api/v1/market-outlooks/{created['id']}")
    assert resp.status_code == 204

    items = auth.get("/api/v1/market-outlooks").json()["items"]
    assert all(i["id"] != created["id"] for i in items)


def test_delete_missing_outlook_404(auth):
    resp = auth.delete("/api/v1/market-outlooks/does-not-exist")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "market_outlook_not_found"


def test_create_requires_content(auth):
    resp = auth.post("/api/v1/market-outlooks", json=_body(content=""))
    assert resp.status_code == 422
