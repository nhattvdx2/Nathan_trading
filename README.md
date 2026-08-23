# Meridian Journal — backend

API cho nhật ký giao dịch Meridian Journal. FastAPI + SQLite, `/api/v1`, JWT
Bearer cho phiên đăng nhập. Front-end (Angular) nằm ở repo riêng
`FE_Trade_journal`.

## Tài liệu thiết kế

Toàn bộ hợp đồng API — request, response, luật nghiệp vụ, mã lỗi — nằm ở
`docs/`. Bắt đầu từ [`docs/tong-quan-backend.html`](docs/tong-quan-backend.html),
từ đó có liên kết sang một tài liệu cho mỗi nhóm chức năng (`api-auth.html`,
`api-plans.html`, …) và hai tài liệu nền tảng (`nen-tang-du-lieu.html`,
`van-hanh.html`).

Sửa nội dung ở `docs/_src/pages/*.html`, sửa giao diện ở `docs/_src/style.css`,
rồi dựng lại:

```bash
node docs/_src/build.mjs
```

## Yêu cầu hệ thống

- Python 3.11 trở lên.
- Không cần Node.js để chạy backend — chỉ cần khi sửa tài liệu thiết kế.

## Chạy local

```bash
python -m venv .venv
. .venv/Scripts/activate   # PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements.txt

cp .env.example .env       # rồi điền JWT_SECRET
python -m app.db.seed --demo   # migration + danh mục mã + tài khoản demo
uvicorn app.main:create_app --factory --reload --port 8000
```

Sinh `JWT_SECRET`:

```bash
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Tài khoản demo (`--demo`): `demo@meridianjournal.vn` / `demo123`.

Kiểm tra nhanh:

```bash
curl http://127.0.0.1:8000/health
```

## Cấu hình

Đúng một biến bắt buộc: `JWT_SECRET` — thiếu thì ứng dụng không khởi động.
Mọi biến còn lại có mặc định chạy được ở máy dev; thiếu khoá API của một nhà
cung cấp (Alpha Vantage, AI, dịch) thì khối tương ứng rỗng, không phải lỗi
khởi động. Bảng đầy đủ nằm ở
[`docs/van-hanh.html`](docs/_src/pages/van-hanh.html) § cấu hình; xem
`.env.example` để có danh sách và giá trị mặc định.

## Kiểm thử

Một tầng test: gọi endpoint thật qua HTTP với cơ sở dữ liệu SQLite thật trong
file tạm. Provider bên ngoài (tin tức, lịch kinh tế, dịch, AI) luôn được thay
bằng bản giả trong test — không test nào được gọi mạng thật.

```bash
python -m pytest
```

## Cấu trúc

```
app/
  main.py            # tạo FastAPI app — chạy qua uvicorn app.main:create_app --factory
  config.py          # Settings đọc từ biến môi trường, một lần
  api/v1/             # router: auth, settings, symbols, accounts, plans, trades, overview, reports, market
  schemas/            # Pydantic request/response — snake_case trong code, camelCase qua API
  services/           # luật nghiệp vụ, transaction
  repositories/        # SQL thuần, một file một nhóm bảng
  db/                 # kết nối, migration, seed
  core/               # security, errors, i18n, ratelimit, money, request_ctx
  providers/           # cổng ra ngoài: news, calendar, translation, ai
tests/
docs/                # thiết kế API — xem ở trên
deploy/              # unit systemd cho VPS
```

Thứ tự dựng lại, danh sách file cũ giữ hay bỏ, và chi tiết triển khai systemd
nằm ở [`docs/van-hanh.html`](docs/_src/pages/van-hanh.html).
