# Auto Trade Dashboard

Web dashboard nội bộ để theo dõi VPS, quản lý trading journal, đọc tin thị
trường và lịch kinh tế. Ứng dụng dùng thư viện chuẩn Python, không cần cài thêm
web framework.

## Yêu cầu hệ thống

- Python 3.9 trở lên.
- Có kết nối Internet cho các nguồn tin/lịch khi người dùng bấm cập nhật.
- Không cần tạo môi trường ảo hoặc chạy `pip install`.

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
  Reserve, SEC, BLS và ECB, lịch kinh tế và tin đã lưu.

## Cấu hình tin thị trường

RSS chính thức và lịch kinh tế có thể chạy không cần API key. Để bật nguồn
Alpha Vantage:

```bash
ALPHA_VANTAGE_API_KEY='your-alpha-vantage-key' python3 dashboard.py
```

Để bật bản dịch tiếng Việt, cấu hình DeepSeek:

```bash
ALPHA_VANTAGE_API_KEY='your-alpha-vantage-key' \
DEEPSEEK_API_KEY='your-deepseek-key' \
python3 dashboard.py
```

Backend giữ API key và lưu tin đã chuẩn hóa vào SQLite tại
`state/market_news.sqlite3`. Trình duyệt không nhận hoặc lưu API key. Hệ thống
chỉ gọi nguồn tin bên ngoài khi người dùng bấm **Lấy tin mới** hoặc **Cập nhật
lịch**.

Tin quá 90 ngày được dọn tự động, trừ tin đã đánh dấu lưu. Bản dịch tiêu đề và
tóm tắt được lưu trong bảng `market_news_translations`.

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
| `DEEPSEEK_API_KEY` | Có cho dịch | Dịch tin sang tiếng Việt. |
| `DEEPSEEK_TRANSLATION_MODEL` | Không | Model dùng cho bản dịch tin, mặc định `deepseek-v4-pro`. |
| `DEEPSEEK_TIMEOUT_SECONDS` | Không | Timeout dịch tin, mặc định 120 giây. |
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
`MARKET_NEWS_USER_AGENT` và `MARKET_NEWS_RETENTION_DAYS`.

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
