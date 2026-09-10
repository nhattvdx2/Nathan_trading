"""app test + cơ sở dữ liệu tạm + client đã đăng nhập.

Một tầng test duy nhất: gọi endpoint thật với cơ sở dữ liệu SQLite thật trong
file tạm. Không test riêng repository, không test riêng service — xem
docs/van-hanh.html § kiểm thử.
"""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.core.security import hash_password, new_id
from app.db.connection import connect, transaction
from app.db.migrate import migrate
from app.db.seed import SYMBOLS, SYMBOL_NAMES

TEST_EMAIL = "demo@meridianjournal.vn"
TEST_PASSWORD = "demo123456"


def seed_minimal(db_path: str) -> dict:
    conn = connect(db_path)
    try:
        migrate(conn)
        now = datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
        with transaction(conn):
            for code, kind, contract_size, price_digits, quote_currency in SYMBOLS:
                conn.execute(
                    "INSERT INTO symbols (code, kind, contract_size, price_digits, quote_currency, is_active) "
                    "VALUES (?, ?, ?, ?, ?, 1)",
                    (code, kind, contract_size, price_digits, quote_currency),
                )
                for locale, name in SYMBOL_NAMES[code].items():
                    conn.execute(
                        "INSERT INTO symbol_names (symbol_code, locale, display_name) VALUES (?, ?, ?)",
                        (code, locale, name),
                    )

            user_id = new_id()
            conn.execute(
                "INSERT INTO users (id, email, password_hash, display_name, is_demo, disabled_at, "
                "created_at, updated_at) VALUES (?, ?, ?, ?, 1, NULL, ?, ?)",
                (user_id, TEST_EMAIL, hash_password(TEST_PASSWORD), "Minh Trader", now, now),
            )
            account_id = new_id()
            conn.execute(
                "INSERT INTO accounts (id, user_id, name, base_currency, initial_capital, created_at) "
                "VALUES (?, ?, 'Tài khoản chính', 'USD', 50000, ?)",
                (account_id, user_id, now),
            )
        return {"user_id": user_id, "account_id": account_id}
    finally:
        conn.close()


@pytest.fixture()
def db_path(tmp_path):
    return str(tmp_path / "test.sqlite3")


@pytest.fixture()
def seeded(db_path):
    return seed_minimal(db_path)


@pytest.fixture()
def app(db_path, seeded, monkeypatch):
    monkeypatch.setenv("DB_PATH", db_path)
    monkeypatch.setenv("JWT_SECRET", "test-secret-not-used-anywhere-else-32bytes")
    monkeypatch.setenv("COOKIE_SECURE", "false")
    # Ép TẮT bất kể .env cục bộ đang đặt gì — đây là poll NỀN DUY NHẤT trong
    # BE (asyncio task sống suốt vòng đời app, xem app/main.py lifespan), để
    # bật lộ qua .env (như production) thì MỌI test dùng TestClient sẽ tự gọi
    # mạng thật tapchiphowall.com và treo/chậm cả suite — không giống
    # QUOTE_FEED_ENABLED (chỉ gọi lười khi có request chạm đúng endpoint).
    monkeypatch.setenv("HOT_NEWS_POLL_ENABLED", "false")
    monkeypatch.setenv("XAU_POLL_ENABLED", "false")
    from app.main import create_app

    settings = load_settings()
    return create_app(settings)


@pytest.fixture()
def client(app):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def auth(client):
    """Client đã đăng nhập: trả (client, access_token). Cookie refresh nằm
    sẵn trong client.cookies vì TestClient giữ cookie qua các request."""
    resp = client.post("/api/v1/auth/login", json={"email": TEST_EMAIL, "password": TEST_PASSWORD})
    assert resp.status_code == 200, resp.text
    token = resp.json()["accessToken"]
    client.headers.update({"Authorization": f"Bearer {token}"})
    return client


@pytest.fixture()
def fake_providers(app):
    """Ghi đè get_providers bằng bản giả — test_market.py không được gọi
    mạng thật dưới bất kỳ hình thức nào."""
    from app.api.deps import get_providers
    from tests.fakes import FakeProviders

    providers = FakeProviders()
    app.dependency_overrides[get_providers] = lambda: providers
    yield providers
    app.dependency_overrides.pop(get_providers, None)


@pytest.fixture()
def market_auth(auth, fake_providers):
    from app.services.xau_analysis_service import TITLES
    routine = '## 9. Routin hoàn chỉnh\n' + '\n'.join(f'{i}. {title}' for i, title in enumerate(TITLES, 2))
    for title, content in [('Ichigyo zammai', routine), ('H4/H1', 'Structure before EMA'), ('Current leg', 'Correction is not reversal')]:
        response = auth.post('/api/v1/strategy-notes', json={'kind': 'strategy', 'title': title, 'content': content})
        assert response.status_code == 201
    return auth


@pytest.fixture()
def auth_headers(auth):
    return dict(auth.headers)
