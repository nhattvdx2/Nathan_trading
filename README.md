# Auto Trade Dashboard

> **Đang dựng lại từ đầu.** Bộ thiết kế backend mới (FastAPI + SQLite, API
> `/api/v1`) nằm ở `docs/` — mở `docs/tong-quan-backend.html` để đọc rule tổng
> quan, từ đó có liên kết sang một tài liệu cho mỗi nhóm API. Sửa nội dung ở
> `docs/_src/pages/` rồi chạy `node docs/_src/build.mjs`. Phần mô tả bên dưới
> nói về hệ thống cũ và sẽ được thay khi mã nguồn mới lên; danh sách file cũ
> giữ hay bỏ nằm ở `docs/van-hanh.html`.

Web dashboard nội bộ để theo dõi VPS, quản lý trading journal, đọc tin thị
trường, lịch kinh tế và tóm tắt video YouTube. Backend dùng thư viện chuẩn
Python. Frontend được tách thành Angular 18 + Tailwind CSS trong thư mục
`frontend/`, sau đó build static bundle ra `web/` để `dashboard.py` serve.

## Yêu cầu hệ thống

- Python 3.9 trở lên.
- Có kết nối Internet cho các nguồn tin/lịch khi người dùng bấm cập nhật.
- Không cần tạo môi trường ảo hoặc chạy `pip install` cho backend.
- Node.js/npm nếu cần sửa hoặc build lại frontend Angular.

Kiểm tra phiên bản Python:

```bash
python3 --version
```

## Chạy dashboard local

```bash
python3 dashboard.py
```

Sau đó truy cập `http://127.0.0.1:8080`.

Dashboard có ba tab chính:

- **Hiệu năng VPS:** CPU, RAM, ổ đĩa, top tiến trình CPU/RAM, systemd, Docker
  và phân tích các thư mục lớn. Không có tiến trình giám sát nền; hệ thống chỉ
  đo khi bấm nút.
- **Trading:** Overview theo Level/P1/P2/P3, plan trading ngày, lịch sử vào
  lệnh và report cho XAU, NAS100, S&P500; tự tính P&L, cap, thời gian giữ lệnh,
  tỷ lệ thắng/thua và Max Drawdown.
- **Tin thị trường:** Alpha Vantage News & Sentiment, RSS chính thức từ Federal
  Reserve, SEC, BLS và ECB, lịch kinh tế, tóm tắt video YouTube và tin đã lưu.

## Frontend Angular

Source frontend nằm trong `frontend/`. Static bundle đã build nằm trong `web/`;
Python backend chỉ serve thư mục `web/` và không cần biết Angular source.

Lần đầu cài dependency:

```bash
cd frontend
npm install
```

Build lại frontend sau khi sửa:

```bash
cd frontend
npm run build
```

Build output được ghi trực tiếp ra `../web` theo cấu hình trong
`frontend/angular.json`. Dashboard local sau đó vẫn chạy bằng:

```bash
python3 dashboard.py
```

Frontend hiện dùng:

- Angular `18.2.x`
- Tailwind CSS `3.4.x`
- Reactive Forms cho form thêm/sửa Level
- `ApiService` để gọi backend API và gắn `X-Dashboard-Token` cho request ghi

## Cấu hình tin thị trường

RSS chính thức và lịch kinh tế có thể chạy không cần API key. Để bật nguồn
Alpha Vantage:

```bash
ALPHA_VANTAGE_API_KEY='your-alpha-vantage-key' python3 dashboard.py
```

Để bật bản dịch tiếng Việt và tóm tắt video YouTube, cấu hình DeepSeek:

```bash
ALPHA_VANTAGE_API_KEY='your-alpha-vantage-key' \
DEEPSEEK_API_KEY='your-deepseek-key' \
python3 dashboard.py
```

Nếu muốn lấy thêm title, kênh và thời lượng video từ YouTube Data API, thêm
`YOUTUBE_API_KEY`. Biến này không bắt buộc để thử đọc transcript công khai:

```bash
ALPHA_VANTAGE_API_KEY='your-alpha-vantage-key' \
DEEPSEEK_API_KEY='your-deepseek-key' \
YOUTUBE_API_KEY='your-youtube-data-api-key' \
python3 dashboard.py
```

Backend giữ API key và lưu tin đã chuẩn hóa vào SQLite tại
`state/market_news.sqlite3`. Trình duyệt không nhận hoặc lưu API key. Hệ thống
chỉ gọi nguồn tin bên ngoài khi người dùng bấm **Lấy tin mới**, **Cập nhật
lịch** hoặc gửi link YouTube để tóm tắt.

Tin quá 90 ngày được dọn tự động, trừ tin đã đánh dấu lưu. Bản dịch tiêu đề và
tóm tắt được lưu trong bảng `market_news_translations`. Kết quả tóm tắt YouTube
được lưu trong bảng `youtube_news_summaries`.

### Tóm tắt YouTube

Tab **Tóm tắt tin tức** nhận link YouTube dạng `youtube.com/watch`, `youtu.be`,
`youtube.com/live`, `youtube.com/shorts` hoặc video id 11 ký tự. Backend cố gắng
đọc transcript công khai qua endpoint timed text của YouTube, sau đó dùng
`DEEPSEEK_API_KEY` để tạo tóm tắt tiếng Việt, điểm chính, tác động thị trường,
tài sản liên quan, sentiment và rủi ro cần lưu ý.

Nếu video không có transcript công khai, hệ thống trả lỗi rõ trong giao diện.
Nếu có `YOUTUBE_API_KEY`, backend gọi thêm YouTube Data API để lấy metadata; nếu
không có key, tóm tắt vẫn chạy khi transcript đọc được. Cache tóm tắt được phân
biệt theo video, hash transcript và model để tránh gọi lại API khi nội dung
không đổi.

## Biến môi trường

| Biến | Bắt buộc | Mục đích |
| --- | --- | --- |
| `DASHBOARD_HOST` | Không | Host lắng nghe, mặc định `127.0.0.1`. |
| `DASHBOARD_PORT` | Không | Port lắng nghe, mặc định `8080`. |
| `DASHBOARD_USERNAME` | Có khi mở public | Username Basic Auth. |
| `DASHBOARD_PASSWORD` | Có khi mở public | Password Basic Auth. |
| `DASHBOARD_SCAN_ROOTS` | Không | Danh sách thư mục được phép phân tích, mặc định `/,/var,/home,/opt`. |
| `TRADING_PLAN_FILE` | Không | Đường dẫn file plan, mặc định `state/trading_plans.json`. |
| `TRADING_JOURNAL_FILE` | Không | Đường dẫn journal, mặc định `state/trading_journal.json`. |
| `ALPHA_VANTAGE_API_KEY` | Không | Bật nguồn Alpha Vantage News & Sentiment. |
| `DEEPSEEK_API_KEY` | Có cho dịch/tóm tắt | Dịch tin sang tiếng Việt và tóm tắt video YouTube. |
| `YOUTUBE_API_KEY` | Không | Lấy metadata video YouTube qua YouTube Data API. |
| `DEEPSEEK_TRANSLATION_MODEL` | Không | Model dùng cho bản dịch tin, mặc định `deepseek-v4-pro`. |
| `DEEPSEEK_SUMMARY_MODEL` | Không | Model dùng cho tóm tắt YouTube; mặc định theo model dịch. |
| `DEEPSEEK_TIMEOUT_SECONDS` | Không | Timeout dịch tin, mặc định 120 giây. |
| `YOUTUBE_SUMMARY_TIMEOUT_SECONDS` | Không | Timeout lấy transcript/tóm tắt, mặc định 120 giây. |
| `MARKET_NEWS_DB` | Không | Đường dẫn SQLite, mặc định `state/market_news.sqlite3`. |
| `MARKET_NEWS_RETENTION_DAYS` | Không | Số ngày giữ tin chưa lưu, mặc định 90. |
| `MARKET_NEWS_USER_AGENT` | Không | User-Agent khi gọi nguồn tin/lịch bên ngoài. |

## Dữ liệu nội bộ

Các file dữ liệu phát sinh mặc định nằm trong `state/`:

- `state/trading_plans.json`
- `state/trading_journal.json`
- `state/market_news.sqlite3`

Các file này có thể chứa thông tin riêng tư và không nên commit lên Git.

Thư mục `data/` có thể còn chứa các CSV lịch sử từ phiên bản cũ. Dashboard hiện
tại không còn logic cập nhật dữ liệu biểu đồ tự động.

## Truy cập dashboard từ bên ngoài

Không mở dashboard ra Internet nếu chưa có đăng nhập. Ứng dụng sẽ từ chối bind
vào địa chỉ public khi thiếu username hoặc password:

```bash
DASHBOARD_USERNAME=admin \
DASHBOARD_PASSWORD='mat-khau-dai-va-ngau-nhien' \
python3 dashboard.py --host 0.0.0.0 --port 8080
```

Khuyến nghị an toàn là để dashboard lắng nghe tại `127.0.0.1:8080`, sau đó đặt
Nginx hoặc Caddy phía trước để cung cấp HTTPS. Basic Authentication của ứng dụng
là lớp bảo vệ bổ sung, không thay thế HTTPS.

Các thư mục được phép phân tích mặc định là `/`, `/var`, `/home`, `/opt` và thư
mục project. Có thể thu hẹp phạm vi bằng biến môi trường:

```bash
DASHBOARD_SCAN_ROOTS="/var,/opt/apps/auto_trade" python3 dashboard.py
```

Dashboard chỉ đọc trạng thái systemd và Docker. Nó không cung cấp chức năng
kill process, restart service hoặc Docker prune.

## Cài dashboard bằng systemd

Trên VPS, cài dashboard bằng user dịch vụ hiện có:

```bash
cd /opt/apps/auto_trade
sudo chmod +x deploy/install-dashboard-systemd.sh
sudo SERVICE_USER=tradingbot \
  DASHBOARD_USERNAME=admin \
  DASHBOARD_PASSWORD='mat-khau-dai-va-ngau-nhien' \
  ALPHA_VANTAGE_API_KEY='your-api-key' \
  DEEPSEEK_API_KEY='your-deepseek-key' \
  ./deploy/install-dashboard-systemd.sh
```

Script cài đặt tạo file `/etc/get-data-dashboard.env` và lưu các biến dashboard
cơ bản như `ALPHA_VANTAGE_API_KEY`, `DEEPSEEK_API_KEY`,
`DEEPSEEK_TRANSLATION_MODEL`, `DEEPSEEK_TIMEOUT_SECONDS`,
`MARKET_NEWS_USER_AGENT` và `MARKET_NEWS_RETENTION_DAYS`. Nếu muốn bật metadata
YouTube hoặc dùng model riêng cho tóm tắt video, thêm các dòng sau vào file này
rồi restart service:

```bash
sudo tee -a /etc/get-data-dashboard.env >/dev/null <<'EOF'
YOUTUBE_API_KEY="your-youtube-data-api-key"
DEEPSEEK_SUMMARY_MODEL="deepseek-v4-pro"
YOUTUBE_SUMMARY_TIMEOUT_SECONDS="120"
EOF

sudo systemctl restart get-data-dashboard.service
```

Kiểm tra dịch vụ:

```bash
systemctl status get-data-dashboard.service --no-pager
journalctl -u get-data-dashboard.service -n 100 --no-pager
```

Service mặc định chỉ lắng nghe tại `127.0.0.1:8080`. Nếu muốn xem thông tin
Docker, user dịch vụ phải có quyền đọc Docker socket. Việc quét thư mục cũng
chỉ trả về những đường dẫn mà user này có quyền đọc.

## Kiểm thử

Chạy toàn bộ unit test:

```bash
python3 -m unittest
```

Kiểm tra frontend:

```bash
cd frontend
npm run build
```
