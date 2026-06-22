# Get Data Trading

Chương trình tải và cập nhật tăng dần dữ liệu nến vàng `OANDA:XAUUSD` vào các
file CSV. Dữ liệu được đọc từ luồng biểu đồ công khai của TradingView, vì vậy
không cần tài khoản MT5, OANDA API token hoặc thư viện Python bên thứ ba.

Source cũng có web dashboard để kiểm tra sức khỏe VPS theo yêu cầu và quản lý
kế hoạch giao dịch XAUUSD. Dashboard sử dụng thư viện chuẩn Python, không cần
cài thêm web framework.

Biểu đồ nguồn:

```text
https://vn.tradingview.com/chart/?symbol=OANDA%3AXAUUSD
```

## Yêu cầu hệ thống

- Python 3.9 trở lên.
- Có kết nối Internet.
- Không cần tạo môi trường ảo hoặc chạy `pip install`.
- VPS tự động cập nhật cần Linux sử dụng systemd, Git và `flock`.

Kiểm tra phiên bản Python:

```bash
python3 --version
```

## Chạy thủ công

Cập nhật một khung thời gian:

```bash
python3 market_history_export.py --timeframe 1H
```

Cập nhật nhiều khung thời gian trong một lần chạy:

```bash
python3 market_history_export.py --timeframes D 4H 1H 15M 5M 1M
```

Các khung thời gian được hỗ trợ:

- Phút: `1M`, `3M`, `5M`, `15M`, `30M`.
- Giờ: `1H`, `2H`, `4H`.
- Dài hạn: `D`, `W`, `MN`.
- Các tên cũ như `M15`, `H1`, `H4`, `D1` vẫn được chấp nhận.

## Web dashboard

Chạy dashboard chỉ trên máy local:

```bash
python3 dashboard.py
```

Sau đó truy cập `http://127.0.0.1:8080`. Dashboard có ba tab:

- **Hiệu năng VPS:** CPU, RAM, ổ đĩa, top tiến trình CPU/RAM, systemd, Docker
  và phân tích các thư mục lớn. Không có tiến trình giám sát nền; hệ thống chỉ
  đo khi bấm nút.
- **Trading:** gồm Overview theo Level/P1/P2/P3, Lịch sử vào lệnh và Report cho
  XAU, NAS100, S&P500; tự tính P&L, cap, thời gian giữ lệnh, tỷ lệ thắng/thua
  và Max Drawdown.
- **Tin thị trường:** tổng hợp Alpha Vantage News & Sentiment cùng RSS chính
  thức từ Federal Reserve, SEC, BLS và ECB. RSS hoạt động không cần API key;
  cấu hình Alpha Vantage bằng biến môi trường:

```bash
ALPHA_VANTAGE_API_KEY='your-api-key' python3 dashboard.py
```

Để bật nút **Vietnam**, cấu hình DeepSeek API:

```bash
ALPHA_VANTAGE_API_KEY='your-alpha-vantage-key' \
DEEPSEEK_API_KEY='your-deepseek-key' \
python3 dashboard.py
```

Backend giữ API key và lưu tin đã chuẩn hóa vào SQLite tại
`state/market_news.sqlite3`. Mở tab chỉ đọc SQLite; hệ thống chỉ gọi các nguồn
bên ngoài khi người dùng bấm **Lấy tin mới**. Tin quá 90 ngày được dọn tự động,
trừ tin đã đánh dấu lưu. Trình duyệt không nhận hoặc lưu API key. Có thể đặt
`MARKET_NEWS_USER_AGENT` thành tên ứng dụng và email liên hệ khi triển khai.
Bản dịch tiêu đề và tóm tắt được lưu trong bảng `market_news_translations`.
Khi người dùng bấm **Vietnam**, giao diện đếm toàn bộ tin chưa dịch rồi gửi tuần
tự từng batch tối đa 10 tin tới model DeepSeek `deepseek-v4-pro`. Batch kế tiếp
chỉ bắt đầu sau khi batch trước thành công. Nếu có lỗi, tiến trình dừng ngay và
giữ nguyên các batch đã lưu; lần bấm sau chỉ tiếp tục với những tin còn thiếu.
Có thể đổi model bằng `DEEPSEEK_TRANSLATION_MODEL`, nhưng việc đổi model sẽ tạo
cache dịch mới để không trộn kết quả giữa các model. Chi phí và hạn mức phụ thuộc
gói DeepSeek đang sử dụng. Tác vụ dịch tắt thinking để giảm độ trễ và token;
timeout mặc định là 120 giây, có thể đổi bằng `DEEPSEEK_TIMEOUT_SECONDS` trong
khoảng 10–300 giây.

Tab **Lịch kinh tế** đọc dữ liệu cache từ cùng SQLite và chỉ gọi endpoint JSON
của Tạp Chí Phố Wall khi người dùng bấm **Cập nhật lịch**. Request dùng `tz=7`
để nhận giờ Việt Nam và lấy dữ liệu theo tuần, gồm quốc gia, tiền tệ, mức ảnh
hưởng, actual, forecast và previous. Nếu nguồn lỗi hoặc thay đổi cấu trúc, lần
cập nhật dừng và giao diện tiếp tục hiển thị cache gần nhất. Mỗi sự kiện luôn có
liên kết về trang nguồn; việc sử dụng dữ liệu phải tuân thủ điều khoản của nguồn.
Lịch mặc định lọc `United States`. Card **Sắp diễn ra** tự chọn sự kiện Mỹ có
mức ảnh hưởng cao gần nhất, hiển thị actual/forecast/previous và cập nhật bộ đếm
ngược mỗi giây; khi sự kiện bắt đầu, card tự chuyển sang sự kiện kế tiếp.

Trading journal mới được ghi an toàn tại `state/trading_journal.json`. Dữ liệu
plan cũ trong `state/trading_plans.json` và các API cũ vẫn được giữ để tương
thích. Các file này không được commit lên Git vì có thể chứa thông tin riêng tư.

### Truy cập dashboard từ bên ngoài

Không mở dashboard ra Internet nếu chưa có đăng nhập. Ứng dụng sẽ từ chối bind
vào địa chỉ public khi thiếu username hoặc password:

```bash
DASHBOARD_USERNAME=admin \
DASHBOARD_PASSWORD='mat-khau-dai-va-ngau-nhien' \
python3 dashboard.py --host 0.0.0.0 --port 8080
```

Khuyến nghị an toàn là để dashboard lắng nghe tại `127.0.0.1:8080`, sau đó đặt
Nginx hoặc Caddy phía trước để cung cấp HTTPS. Basic Authentication của ứng
dụng là lớp bảo vệ bổ sung, không thay thế HTTPS.

Các thư mục được phép phân tích mặc định là `/`, `/var`, `/home`, `/opt` và thư
mục project. Có thể thu hẹp phạm vi bằng biến môi trường, ví dụ:

```bash
DASHBOARD_SCAN_ROOTS="/var,/opt/apps/get_data_trading" python3 dashboard.py
```

Dashboard chỉ đọc trạng thái systemd và Docker. Nó không cung cấp chức năng
kill process, restart service hoặc Docker prune.

### Cài dashboard bằng systemd

Trên VPS, cài dashboard bằng user dịch vụ hiện có:

```bash
cd /opt/apps/get_data_trading
sudo chmod +x deploy/install-dashboard-systemd.sh
sudo SERVICE_USER=tradingbot \
  DASHBOARD_USERNAME=admin \
  DASHBOARD_PASSWORD='mat-khau-dai-va-ngau-nhien' \
  ALPHA_VANTAGE_API_KEY='your-api-key' \
  ./deploy/install-dashboard-systemd.sh
```

Kiểm tra dịch vụ:

```bash
systemctl status get-data-dashboard.service --no-pager
journalctl -u get-data-dashboard.service -n 100 --no-pager
```

Service mặc định chỉ lắng nghe tại `127.0.0.1:8080`. Nếu muốn xem thông tin
Docker, user `tradingbot` phải có quyền đọc Docker socket. Việc quét thư mục
cũng chỉ trả về những đường dẫn mà user này có quyền đọc.

Có thể chỉ định số nến yêu cầu trong mỗi lượt tải bằng `--bars`:

```bash
python3 market_history_export.py --timeframe 15M --bars 5000
```

## File dữ liệu

Dữ liệu được lưu trong thư mục `data/` với tên file cố định, ví dụ:

- `OANDA_XAUUSD_D.csv`
- `OANDA_XAUUSD_4H.csv`
- `OANDA_XAUUSD_1H.csv`
- `OANDA_XAUUSD_15M.csv`
- `OANDA_XAUUSD_5M.csv`
- `OANDA_XAUUSD_1M.csv`

Cấu trúc CSV:

```text
timestamp,symbol,open,high,low,close,volume,source
```

Quy tắc cập nhật:

- Tất cả timestamp sử dụng UTC.
- Chỉ lưu nến đã đóng, không lưu nến đang chạy.
- Nếu file đã tồn tại, chương trình tải lại từ trước nến cuối cùng một nến.
- Dữ liệu cũ và mới được gộp theo timestamp, loại trùng và sắp xếp tăng dần.
- File hiện có được kiểm tra cấu trúc, timestamp và thứ tự trước khi cập nhật.
- Dữ liệu được ghi vào file tạm rồi thay thế file chính để tránh hỏng file khi
  tiến trình bị dừng giữa chừng.
- Nếu file chưa tồn tại, chương trình tự chọn khoảng lịch sử ban đầu phù hợp với
  từng khung thời gian. Nguồn cung cấp có thể giới hạn lượng dữ liệu quá cũ.

## Cài đặt trên VPS Ubuntu/Debian

Hướng dẫn dưới đây cài hệ thống tại `/opt/apps/get_data_trading` và chạy bằng
user riêng `tradingbot`. Không nên chạy tác vụ cập nhật dữ liệu bằng `root`.

### 1. Cài công cụ cần thiết

Đăng nhập VPS bằng user có quyền `sudo` hoặc `root`, sau đó chạy:

```bash
sudo apt-get update
sudo apt-get install -y git python3 openssh-client util-linux
```

### 2. Tạo user chạy dịch vụ

```bash
sudo useradd --system --create-home --shell /bin/bash tradingbot
sudo mkdir -p /opt/apps
sudo chown tradingbot:tradingbot /opt/apps
```

Nếu user `tradingbot` đã tồn tại thì có thể bỏ qua lệnh `useradd`.

### 3. Clone source code

Repository công khai có thể được clone qua HTTPS:

```bash
sudo -u tradingbot -H git clone \
  https://github.com/nhattvdx2/get_data_trading.git \
  /opt/apps/get_data_trading

cd /opt/apps/get_data_trading
```

Không đặt project trong đường dẫn có dấu cách vì systemd service không hỗ trợ
đường dẫn đó.

### 4. Cấu hình quyền push GitHub

Tác vụ tự động sẽ commit và push CSV mới lên GitHub. Tạo SSH key cho
`tradingbot`:

```bash
sudo -u tradingbot -H mkdir -p /home/tradingbot/.ssh
sudo -u tradingbot -H chmod 700 /home/tradingbot/.ssh
sudo -u tradingbot -H ssh-keygen \
  -t ed25519 \
  -C "tradingbot-vps" \
  -f /home/tradingbot/.ssh/id_ed25519 \
  -N ""

sudo cat /home/tradingbot/.ssh/id_ed25519.pub
```

Sao chép public key vừa hiển thị, sau đó vào repository GitHub:

```text
Settings > Deploy keys > Add deploy key
```

Đánh dấu **Allow write access** để VPS có quyền push dữ liệu. Sau khi thêm key,
chuyển remote sang SSH và kiểm tra kết nối:

```bash
sudo -u tradingbot -H git -C /opt/apps/get_data_trading remote set-url \
  origin git@github.com:nhattvdx2/get_data_trading.git

sudo -u tradingbot -H ssh -T git@github.com
```

Lần kết nối đầu tiên, nhập `yes` để chấp nhận host key của GitHub. Thông báo
GitHub không hỗ trợ shell là bình thường nếu xác thực thành công.

Cấu hình danh tính dùng khi tạo commit tự động:

```bash
sudo -u tradingbot -H git -C /opt/apps/get_data_trading config \
  user.name "Trading Data Bot"
sudo -u tradingbot -H git -C /opt/apps/get_data_trading config \
  user.email "trading-bot@localhost"
```

### 5. Chạy thử thủ công trên VPS

```bash
sudo -u tradingbot -H bash -lc \
  'cd /opt/apps/get_data_trading && python3 market_history_export.py --timeframe 1H'
```

Nếu chạy thành công, file `data/OANDA_XAUUSD_1H.csv` sẽ được cập nhật.

### 6. Cài systemd timer

```bash
cd /opt/apps/get_data_trading
sudo chmod +x scripts/update_and_push.sh deploy/install-systemd.sh
sudo SERVICE_USER=tradingbot ./deploy/install-systemd.sh
```

Timer mặc định chạy vào `00:05`, `04:05`, `08:05`, `12:05`, `16:05` và
`20:05` UTC, có thêm độ trễ ngẫu nhiên tối đa 2 phút. Theo giờ Việt Nam, các
mốc tương ứng là khoảng `07:05`, `11:05`, `15:05`, `19:05`, `23:05` và
`03:05` ngày hôm sau.

Mỗi lần chạy, hệ thống sẽ:

1. Đồng bộ source mới nhất từ `origin/main` bằng `fetch` và `rebase`.
2. Cập nhật các file CSV đã cấu hình.
3. Commit nếu dữ liệu có thay đổi.
4. Push commit mới lên GitHub.

### 7. Kiểm tra dịch vụ

Chạy tác vụ ngay lập tức:

```bash
sudo systemctl start get-data-trading.service
```

Xem trạng thái và log:

```bash
sudo systemctl status get-data-trading.service --no-pager
sudo journalctl -u get-data-trading.service -n 100 --no-pager
```

Kiểm tra lịch chạy tiếp theo:

```bash
systemctl list-timers get-data-trading.timer
```

Theo dõi log trực tiếp:

```bash
sudo journalctl -u get-data-trading.service -f
```

## Tùy chỉnh VPS

Có thể tạo file `/etc/get-data-trading.env` để thay đổi cấu hình:

```bash
sudo tee /etc/get-data-trading.env >/dev/null <<'EOF'
TIMEFRAMES="D 4H 1H 15M 5M 1M"
GIT_REMOTE=origin
GIT_BRANCH=main
PYTHON_BIN=python3
EOF
```

Không cần chạy `daemon-reload` sau khi sửa file này. Giá trị mới được đọc ở lần
chạy tiếp theo.

Timer sử dụng `flock`, vì vậy hai tiến trình cập nhật không chạy chồng lên nhau.
Nếu VPS tắt đúng thời điểm đã lên lịch, `Persistent=true` sẽ kích hoạt một lần
chạy bù sau khi VPS hoạt động trở lại.

## Lỗi thường gặp trên VPS

### `Permission denied (publickey)` khi push

Kiểm tra SSH bằng đúng user dịch vụ:

```bash
sudo -u tradingbot -H ssh -T git@github.com
```

Đảm bảo public key đã được thêm vào GitHub Deploy keys và đã bật
**Allow write access**.

### Service không thể ghi vào repository

```bash
sudo chown -R tradingbot:tradingbot /opt/apps/get_data_trading
```

Sau đó chạy lại service và xem log:

```bash
sudo systemctl start get-data-trading.service
sudo journalctl -u get-data-trading.service -n 100 --no-pager
```

### Kiểm tra timer có đang bật không

```bash
systemctl is-enabled get-data-trading.timer
systemctl is-active get-data-trading.timer
```

## Lưu ý về nguồn dữ liệu

TradingView không cung cấp REST API công khai chính thức cho dữ liệu nến lịch
sử. Chương trình kết nối tới luồng dữ liệu biểu đồ công khai của mã
`OANDA:XAUUSD`. Với hệ thống giao dịch quan trọng, nên cân nhắc API chính thức
từ broker hoặc nhà cung cấp dữ liệu chuyên nghiệp.
