from __future__ import annotations


def test_defaults_when_untouched(auth):
    resp = auth.get("/api/v1/settings")
    assert resp.status_code == 200
    body = resp.json()
    assert body == {
        "locale": "vi",
        "timezone": "Asia/Ho_Chi_Minh",
        "theme": "dark",
        "accent": "#2F6BFF",
        "riskPerTrade": 0.015,
        "targetRr": 2,
        "improvementNote": None,
    }


def test_partial_update_keeps_other_keys(auth):
    resp = auth.put("/api/v1/settings", json={"theme": "light"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["theme"] == "light"
    assert body["locale"] == "vi"
    assert body["accent"] == "#2F6BFF"


def test_invalid_timezone_rejected_and_not_persisted(auth):
    resp = auth.put("/api/v1/settings", json={"timezone": "Not/A_Zone"})
    assert resp.status_code == 422
    assert resp.json()["error"]["field"] == "timezone"

    check = auth.get("/api/v1/settings")
    assert check.json()["timezone"] == "Asia/Ho_Chi_Minh"


def test_unknown_key_rejected(auth):
    resp = auth.put("/api/v1/settings", json={"notAKey": 1})
    assert resp.status_code == 422


def test_risk_per_trade_out_of_range(auth):
    resp = auth.put("/api/v1/settings", json={"riskPerTrade": 0})
    assert resp.status_code == 422


def test_write_then_read_consistent(auth):
    auth.put("/api/v1/settings", json={"locale": "en", "targetRr": 3})
    body = auth.get("/api/v1/settings").json()
    assert body["locale"] == "en"
    assert body["targetRr"] == 3


def test_improvement_note_create_edit_delete(auth):
    created = auth.put("/api/v1/settings", json={"improvementNote": "Thêm bộ lọc theo mã"})
    assert created.json()["improvementNote"] == "Thêm bộ lọc theo mã"

    edited = auth.put("/api/v1/settings", json={"improvementNote": "Thêm bộ lọc theo mã và theo plan"})
    assert edited.json()["improvementNote"] == "Thêm bộ lọc theo mã và theo plan"

    deleted = auth.put("/api/v1/settings", json={"improvementNote": None})
    assert deleted.json()["improvementNote"] is None


def test_improvement_note_blank_string_normalizes_to_null(auth):
    auth.put("/api/v1/settings", json={"improvementNote": "  "})
    body = auth.get("/api/v1/settings").json()
    assert body["improvementNote"] is None


def test_improvement_note_too_long_rejected(auth):
    resp = auth.put("/api/v1/settings", json={"improvementNote": "x" * 2001})
    assert resp.status_code == 422
