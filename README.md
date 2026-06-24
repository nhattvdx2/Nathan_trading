# Auto Trade Dashboard

Web dashboard nội bộ để theo dõi VPS, quản lý trading journal, đọc tin thị
trường, lịch kinh tế và tóm tắt video YouTube. Ứng dụng dùng thư viện chuẩn
Python, không cần cài thêm web framework.

## Yêu cầu hệ thống

- Python 3.9 trở lên.
- Có kết nối Internet cho các nguồn tin/lịch/YouTube khi người dùng bấm cập
  nhật hoặc tóm tắt.
- Không cần tạo môi trường ảo hoặc chạy `pip install` cho các tính năng cơ bản.
  Riêng fallback tải audio và nhận dạng giọng nói bằng FunASR cần cài thêm
  dependency ở phần **Tóm tắt YouTube**.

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
  Reserve, SEC, BLS và ECB, lịch kinh tế, tin đã lưu và tóm tắt video YouTube.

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
`youtube.com/live`, `youtube.com/shorts` hoặc video id 11 ký tự. Giao diện cho
chọn ngôn ngữ `auto`, `vi` hoặc `en`, sau đó backend lấy nội dung theo thứ tự:

1. Dùng `yt-dlp` để kiểm tra subtitle/manual caption và auto caption.
2. Nếu có subtitle, tải subtitle và trả full transcript kèm timestamp.
3. Nếu không có subtitle, thử transcript công khai từ YouTube player/timed text.
4. Nếu vẫn không có nội dung, tải audio bằng `yt-dlp` và gửi vào FunASR để nhận
   dạng giọng nói.
5. Trả về full transcript, transcript theo timestamp, tóm tắt và keywords.

Ngoài link YouTube, tab này cũng có form **Local Audio** để import file audio từ
máy người dùng. File được upload lên backend, lưu tạm trong `/tmp`, nhận dạng
bằng FunASR, sau đó file tạm được xóa. Kết quả trả về cùng định dạng: full
transcript, transcript theo timestamp, tóm tắt và keywords.

Để fallback audio hoạt động khi chạy local, cài thêm các package theo môi
trường triển khai:

```bash
pip install yt-dlp torch torchaudio funasr
```

Có thể cấu hình model FunASR bằng biến `FUNASR_MODEL`, `FUNASR_VAD_MODEL` và
`FUNASR_DEVICE`. Mặc định app dùng `iic/SenseVoiceSmall`, `fsmn-vad` và `cpu`.

Nếu có `DEEPSEEK_API_KEY`, backend dùng DeepSeek để tạo tóm tắt/keywords. Nếu
chưa cấu hình DeepSeek, hệ thống vẫn trả transcript và tạo tóm tắt/keywords cục
bộ ở mức đơn giản. Nếu có `YOUTUBE_API_KEY`, backend gọi thêm YouTube Data API
để lấy metadata; nếu không có key, vẫn chạy khi transcript đọc được.

Một số video có thể bị YouTube chặn trên VPS với lỗi `Sign in to confirm you're
not a bot`. Khi đó export cookie YouTube từ trình duyệt đang đăng nhập, upload
file cookie dạng Netscape lên VPS và cấu hình:

```bash
YTDLP_COOKIES_FILE="/opt/apps/auto_trade/state/youtube-cookies.txt"
```

File cookie chứa phiên đăng nhập nên cần giữ riêng tư, phân quyền chỉ cho user
dịch vụ đọc và không commit lên Git.

## Biến môi trường

| Biến | Bắt buộc | Mục đích |
| --- | --- | --- |
| `DASHBOARD_HOST` | Không | Host lắng nghe, mặc định `127.0.0.1`. |
| `DASHBOARD_PORT` | Không | Port lắng nghe, mặc định `8080`. |
| `DASHBOARD_USERNAME` | Có khi mở public | Username Basic Auth. |
| `DASHBOARD_PASSWORD` | Có khi mở public | Password Basic Auth. |
| `DASHBOARD_SCAN_ROOTS` | Không | Danh sách thư mục được phép phân tích, mặc định `/,/var,/home,/opt`. |
| `DASHBOARD_MAX_UPLOAD_SIZE` | Không | Kích thước upload audio tối đa, mặc định 250 MB. |
| `TRADING_PLAN_FILE` | Không | Đường dẫn file plan, mặc định `state/trading_plans.json`. |
| `TRADING_JOURNAL_FILE` | Không | Đường dẫn journal, mặc định `state/trading_journal.json`. |
| `ALPHA_VANTAGE_API_KEY` | Không | Bật nguồn Alpha Vantage News & Sentiment. |
| `DEEPSEEK_API_KEY` | Có cho dịch/tóm tắt | Dịch tin sang tiếng Việt và tóm tắt video YouTube. |
| `YOUTUBE_API_KEY` | Không | Lấy metadata video YouTube qua YouTube Data API. |
| `YTDLP_COOKIES_FILE` | Không | Đường dẫn cookie Netscape cho `yt-dlp` khi YouTube yêu cầu đăng nhập/xác minh bot. |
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

Nếu chạy bằng systemd trên VPS, nên cài các dependency YouTube ASR vào `.venv`
của project và reinstall service để unit dùng đúng Python:

```bash
cd /opt/apps/auto_trade
sudo apt update
sudo apt install -y python3-venv python3-pip ffmpeg
sudo INSTALL_YOUTUBE_ASR=1 \
  SERVICE_USER=tradingbot \
  DASHBOARD_PASSWORD='mat-khau-dashboard' \
  ./deploy/install-dashboard-systemd.sh
```

Thay `tradingbot` và `DASHBOARD_PASSWORD` theo user/mật khẩu thực tế. Script sẽ
tạo `.venv`, cài `yt-dlp`, `torch`, `torchaudio`, `funasr`, trỏ systemd sang
`.venv/bin/python` và đặt cache model vào `state/model_cache` để không bị chặn
bởi `ProtectHome=read-only`.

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
