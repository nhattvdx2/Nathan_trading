"""Mọi endpoint có {id} phải lọc theo account_id. Đây là loại lỗi không ai
phát hiện bằng mắt trong một hệ thống một người dùng — xem docs/van-hanh.html
§ kiểm thử."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from app.core.security import hash_password, new_id
from app.db.connection import connect, transaction
from tests.conftest import TEST_EMAIL, TEST_PASSWORD


def _second_account(db_path: str) -> dict:
    conn = connect(db_path)
    try:
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with transaction(conn):
            user_id = new_id()
            conn.execute(
                "INSERT INTO users (id, email, password_hash, display_name, is_demo, disabled_at, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, 0, NULL, ?, ?)",
                (user_id, "second@example.com", hash_password("second-pass-123"), "Second User", now, now),
            )
            account_id = new_id()
            conn.execute(
                "INSERT INTO accounts (id, user_id, name, base_currency, initial_capital, created_at) "
                "VALUES (?, ?, 'Second account', 'USD', 10000, ?)",
                (account_id, user_id, now),
            )
        return {"user_id": user_id, "account_id": account_id}
    finally:
        conn.close()


@pytest.fixture()
def other_account(db_path, seeded):
    return _second_account(db_path)


def test_plan_isolated_across_accounts(auth, other_account, client):
    plan = auth.post("/api/v1/plans", json={
        "timeframe": "daily", "name": "P1", "symbolCode": "XAU/USD", "direction": "both",
        "effectiveFrom": "2026-08-22", "effectiveTo": "2026-08-22", "strategy": "",
        "targetProfit": 800, "maxDrawdown": 400, "size": 1.0, "maxSize": 2.0,
        "timeStart": "09:00", "timeEnd": "12:00",
        "maxTradesPerHour": 1, "maxPositions": 3, "maxLosses": 2,
    }).json()

    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_token = other.json()["accessToken"]
    other_headers = {"Authorization": f"Bearer {other_token}"}

    assert client.get(f"/api/v1/plans/{plan['id']}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/plans/{plan['id']}", headers=other_headers).status_code == 404
    assert client.post(f"/api/v1/plans/{plan['id']}/activate", headers=other_headers).status_code == 404
    assert client.patch(f"/api/v1/plans/{plan['id']}", json={"name": "x"}, headers=other_headers).status_code == 404

    # bản ghi vẫn còn nguyên phía chủ sở hữu
    assert auth.get(f"/api/v1/plans/{plan['id']}").status_code == 200


def test_trade_isolated_across_accounts(auth, other_account, client):
    trade = auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 0.1, "openPrice": 2000.0,
    }).json()

    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    assert client.get(f"/api/v1/trades/{trade['id']}", headers=other_headers).status_code == 404
    assert client.put(f"/api/v1/trades/{trade['id']}/close", json={"closePrice": 2001.0}, headers=other_headers).status_code == 404
    assert client.patch(f"/api/v1/trades/{trade['id']}", json={"note": "x"}, headers=other_headers).status_code == 404
    assert client.delete(f"/api/v1/trades/{trade['id']}", headers=other_headers).status_code == 404

    assert auth.get(f"/api/v1/trades/{trade['id']}").status_code == 200


def test_cash_flow_isolated_across_accounts(auth, other_account, client):
    flow = auth.post("/api/v1/cash-flows", json={
        "occurredAt": "2026-01-01T00:00:00Z", "direction": "deposit", "amount": 100,
    }).json()

    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    assert client.delete(f"/api/v1/cash-flows/{flow['id']}", headers=other_headers).status_code == 404
    other_list = client.get("/api/v1/cash-flows", headers=other_headers).json()
    assert other_list["items"] == []
    assert other_list["total"] == 0


def test_second_account_starts_with_its_own_equity(auth, other_account, client):
    auth.post("/api/v1/trades", json={
        "symbolCode": "XAU/USD", "direction": "buy", "size": 1.0, "openPrice": 2000.0,
    })
    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    body = client.get("/api/v1/account", headers=other_headers).json()
    assert body["equity"] == 10000.0
    assert body["initialCapital"] == 10000.0


def test_accounts_list_isolated_across_users(auth, other_account, client):
    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    mine = auth.get("/api/v1/accounts").json()["items"]
    theirs = client.get("/api/v1/accounts", headers=other_headers).json()["items"]
    assert {a["id"] for a in mine}.isdisjoint({a["id"] for a in theirs})


def test_cannot_patch_or_delete_another_users_account(auth, other_account, client):
    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    assert auth.patch(
        f"/api/v1/accounts/{other_account['account_id']}",
        json={"name": "x", "baseCurrency": "USD", "initialCapital": 0},
    ).status_code == 404
    assert auth.delete(f"/api/v1/accounts/{other_account['account_id']}").status_code == 404

    # tài khoản của người kia vẫn còn nguyên
    assert client.get("/api/v1/account", headers=other_headers).json()["id"] == other_account["account_id"]


def test_cannot_select_another_users_account(auth, other_account):
    resp = auth.post("/api/v1/auth/select-account", json={"accountId": other_account["account_id"]})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "account_not_found"


def test_settings_isolated_across_users(auth, other_account, client):
    auth.put("/api/v1/settings", json={"theme": "light"})

    other = client.post("/api/v1/auth/login", json={"email": "second@example.com", "password": "second-pass-123"})
    other_headers = {"Authorization": f"Bearer {other.json()['accessToken']}"}

    body = client.get("/api/v1/settings", headers=other_headers).json()
    assert body["theme"] == "dark"  # mặc định, không lây từ tài khoản kia
