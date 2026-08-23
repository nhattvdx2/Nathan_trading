from __future__ import annotations

from tests.conftest import TEST_EMAIL, TEST_PASSWORD


def test_login_success(client):
    resp = client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["accessToken"]
    assert body["expiresIn"] == 900
    assert body["user"]["email"] == TEST_EMAIL
    assert body["user"]["isDemo"] is True
    assert body["account"]["baseCurrency"] == "USD"
    assert body["settings"]["locale"] == "vi"
    assert "refreshToken" in resp.cookies


def test_login_wrong_password_same_code_as_missing_user(client):
    wrong = client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": "nope12345"})
    missing = client.post("/api/v1/auth/login", json={"email": "nobody@x.com", "password": "nope12345"})
    assert wrong.status_code == 401
    assert missing.status_code == 401
    assert wrong.json()["error"]["code"] == "invalid_credentials"
    assert missing.json()["error"]["code"] == "invalid_credentials"


def test_login_rate_limited_after_five_failures(client):
    for _ in range(5):
        client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": "bad12345"})
    resp = client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": "bad12345"})
    assert resp.status_code == 429
    body = resp.json()["error"]
    assert body["code"] == "too_many_attempts"
    assert body["params"]["retryAfter"] > 0


def test_refresh_rotates_token(client):
    client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    old_cookie = client.cookies.get("refreshToken")
    resp = client.post("/api/v1/auth/refresh")
    assert resp.status_code == 200, resp.text
    new_cookie = client.cookies.get("refreshToken")
    assert new_cookie != old_cookie


def test_refresh_without_cookie_fails(client):
    resp = client.post("/api/v1/auth/refresh")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "refresh_expired"


def test_reused_refresh_token_revokes_all_sessions(client):
    client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    old_cookie = client.cookies.get("refreshToken")

    first = client.post("/api/v1/auth/refresh")
    assert first.status_code == 200

    # Dùng lại cookie cũ (đã bị thu hồi) — client.cookies giờ có cookie MỚI,
    # nên set thủ công cookie cũ để giả lập việc dùng lại.
    resp = client.post("/api/v1/auth/refresh", cookies={"refreshToken": old_cookie})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "refresh_reused"

    # Cookie mới (hợp lệ) cũng đã bị thu hồi vì phát hiện dùng lại.
    new_cookie = client.cookies.get("refreshToken")
    resp2 = client.post("/api/v1/auth/refresh", cookies={"refreshToken": new_cookie})
    assert resp2.status_code == 401


def test_logout_always_succeeds(client):
    client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    resp = client.post("/api/v1/auth/logout")
    assert resp.status_code == 204

    resp2 = client.post("/api/v1/auth/logout")
    assert resp2.status_code == 204


def test_change_password_flow(auth):
    resp = auth.post(
        "/api/v1/auth/change-password",
        json={"currentPassword": TEST_PASSWORD, "newPassword": "brandnew123"},
    )
    assert resp.status_code == 204, resp.text

    relogin = auth.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": "brandnew123"})
    assert relogin.status_code == 200


def test_change_password_wrong_current(auth):
    resp = auth.post(
        "/api/v1/auth/change-password",
        json={"currentPassword": "totally-wrong", "newPassword": "brandnew123"},
    )
    assert resp.status_code == 401
    assert resp.json()["error"]["field"] == "currentPassword"


def test_no_password_hash_leaks(client):
    resp = client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    assert "password_hash" not in resp.text
    assert "token_hash" not in resp.text


def test_protected_endpoint_requires_token(client):
    resp = client.get("/api/v1/settings")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "token_missing"
