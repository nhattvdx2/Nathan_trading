"""Account-scoped Zen-1 analysis: original routine is the source of truth."""
import hashlib
import json
import re
import unicodedata

from app.providers.bybit_xau import CHART_URL
from app.repositories import strategy_note_repo
from app.schemas.xau_analysis import XauAnalysis
from app.services.xau_evidence import frame_evidence, decision

TITLES = ['H4/H1', 'POI', 'Scenario', 'Wait', 'Trigger', 'CheckList', 'Trade', 'Manage']
DETAILS_VI = [
    'Chỉ quan sát: đọc cấu trúc H4 trước H1, sau đó EMA20/50/200 và Current Leg. Chọn một bias; chưa tìm entry.',
    'Sau khi xác định bias mới chọn vùng quan sát. Ưu tiên BUY ở vùng thấp, SELL sau nhịp hồi lên vùng cao; không đuổi giá.',
    'Chỉ xây kịch bản nếu–thì sau khi xác định POI. Ghi điều kiện xác nhận và mất hiệu lực trước khi giao dịch.',
    'Giá chưa đến vùng thì chờ. Khi đã chốt kịch bản, không liên tục phân tích lại để tìm lý do vào lệnh.',
    'Chỉ mở M5 khi giá đã đến POI. Chờ rejection và cấu trúc/BOS/CHOCH theo bias; chưa có nến M5 thì chưa xác nhận trigger.',
    'Đủ tất cả: đúng POI, H4/H1 còn hiệu lực, rejection/cấu trúc entry, BOS/CHOCH đúng hướng, SL logic, RR tối thiểu đã quy định, kiểm tra tin mạnh sắp tới. Thiếu một điều kiện thì bỏ. Dừng 10 giây trước khi quyết định.',
    'Chỉ thực thi sau checklist đầy đủ. Xác định Entry, SL, TP và Risk; phần phân tích này không tự đặt lệnh.',
    'Chỉ Hold, Manage hoặc Exit theo điều kiện đã ghi trước. Không thay SL vì sợ, không phân tích lại setup theo từng nến nhỏ.',
]
DETAILS_EN = [
    'Observe only: H4 structure before H1, then EMA20/50/200 and Current Leg. Select one bias; do not look for entries.',
    'After bias, define an observation zone. Prefer buying a pullback or selling a rally; do not chase price.',
    'After POI, write an if–then scenario with confirmation and invalidation conditions before trading.',
    'Wait until price reaches the zone. Once the scenario is set, do not repeatedly reanalyse to justify an entry.',
    'Open M5 only after price reaches POI. Require rejection and structure/BOS/CHOCH in the bias direction. M5 evidence is not supplied here.',
    'Require every condition: POI, valid H4/H1 bias, rejection/entry structure, directional BOS/CHOCH, logical SL, predefined minimum RR, and upcoming major news check. If any are missing, skip. Pause 10 seconds before deciding.',
    'Execute only after the full checklist. Define Entry, SL, TP and Risk. This report does not place orders.',
    'Only Hold, Manage or Exit under predefined rules. Never move SL out of fear or reanalyse the setup on each small candle.',
]


def normalize(value):
    return ''.join(c for c in unicodedata.normalize('NFKD', value.lower()) if c.isalnum())


def load_strategy(conn, account_id):
    notes = [dict(r) for r in strategy_note_repo.list_by(conn, account_id, 'strategy')]
    groups = [
        [n for n in notes if normalize(n['title']) == 'ichigyozammai'],
        [n for n in notes if normalize(n['title']) == 'h4h1'],
        [n for n in notes if normalize(n['title']) == 'currentleg'],
    ]
    if any(len(g) != 1 for g in groups):
        return None
    selected = [g[0] for g in groups]
    section = re.split(r'(?m)^\s*##\s+9\.[^\n]*\n', selected[0]['content'], maxsplit=1)
    routine = re.split(r'(?m)^\s*##\s+', section[-1], maxsplit=1)[0]
    steps = re.findall(r'(?m)^\s*(\d+)\.[ \t]+(.+)$', routine)
    if [int(n) for n, _ in steps] != list(range(2, 10)):
        return None
    # Reject changed order rather than silently applying an older routine.
    if any(normalize(title) != normalize(expected) for (_, title), expected in zip(steps, TITLES)):
        return None
    return selected, [title.strip() for _, title in steps]


def strategy_digest(strategy):
    return hashlib.sha256(json.dumps(strategy, ensure_ascii=False, sort_keys=True).encode()).hexdigest() if strategy else ''


def prepare(conn, account_id, locale, now, candle_provider):
    vi = locale == 'vi'
    strategy = load_strategy(conn, account_id)
    report = XauAnalysis(data_status='strategy_missing').model_dump()
    report['strategy_digest'] = strategy_digest(strategy)
    report['routine'] = [dict(number=i+2, title=title, role='analysis' if i < 3 else 'conditional', detail=(DETAILS_VI if vi else DETAILS_EN)[i]) for i, title in enumerate(strategy[1] if strategy else TITLES)]
    report['sources'] = [
        dict(title='Bybit TradFi · XAUUSD.s', url=CHART_URL),
        dict(title='EMA · Fidelity', url='https://www.fidelity.com/learning-center/trading-investing/technical-analysis/technical-indicator-guide/ema'),
    ]
    if not strategy:
        report['limitations'] = ['Cần đúng ba ghi chú Ichigyo zammai, H4/H1 và Current Leg của tài khoản hiện tại, với 8 bước đúng thứ tự từ 2 đến 9.' if vi else 'This account needs exactly one Ichigyo zammai, H4/H1 and Current Leg note with eight ordered steps numbered 2 through 9.']
        return report, None
    report['strategies'] = [dict(id=n['id'], title=n['title'], updated_at=n['updated_at']) for n in strategy[0]]
    report['limitations'] = ([
        'Dữ liệu M5 được lưu và nối tiếp trong DB, cập nhật mỗi 4 giờ; M15/H1 bổ sung lịch sử khi cần. Nến chưa đóng tham gia tính toán và có thể thay đổi. Báo cáo chuyển stale/no_trade nếu H1 quá 90 phút hoặc M15 quá 30 phút.',
        'H4 được tổng hợp từ nến H1 Bybit theo mốc UTC 00/04/08/12/16/20; khung chứa giờ nghỉ có thể ngắn hơn. Đối chiếu múi giờ khi so với biểu đồ Bybit.',
        'Quy ước bổ sung: swing xác nhận 2 nến mỗi phía; momentum 5 nến so với 0,5 ATR14; premium/discount theo trung điểm swing H4; POI từ râu đến thân nến swing H4. Đây là quy ước triển khai, chưa phải kết quả kiểm định chiến lược.',
        'Chưa xác nhận trigger M5, RR tối thiểu, mức Risk hay lịch tin mạnh trực tiếp. Không đủ cơ sở đánh dấu checklist đạt hoặc chuyển sang Trade.',
        'Báo cáo là ảnh chụp lúc phân tích, không phải tiến trình giao dịch. Chỉ chuyển bước khi hoàn tất bước trước; không tự làm mới phân tích trong Wait hoặc Manage.',
    ] if vi else [
        'M5 candles are persisted and appended every four hours; M15/H1 supplement history when needed. Open candles contribute provisional values. H1 older than 90 minutes or M15 older than 30 minutes makes the report stale/no_trade.',
        'H4 is aggregated from Bybit H1 at UTC 00/04/08/12/16/20. Session breaks may shorten a bar; compare chart timezone when checking Bybit.',
        'Supplemental conventions: confirmed 2-bar pivots, 5-bar momentum versus 0.5 ATR14, H4 swing midpoint for premium/discount, H4 pivot wick-to-body POI. These are implementation conventions, not validated performance claims.',
        'M5 trigger, minimum RR, Risk and live major-news checks remain unconfirmed. Checklist and Trade are not approved.',
        'This is a snapshot report, not a trading workflow. Complete each step before advancing; do not refresh analysis during Wait or Manage.',
    ])
    try:
        data = candle_provider.fetch(now)
        report['frames'] = [frame_evidence(data[tf], tf) for tf in ('H4', 'H1', 'M15')]
    except Exception:
        report['data_status'] = 'unavailable'
        report['limitations'].insert(0, 'Không lấy được đủ nến hợp lệ từ Bybit. Chưa thể phân tích thị trường.' if vi else 'Unable to obtain sufficient valid Bybit candles. Market analysis is unavailable.')
        return report, None
    if data['stale']:
        report['data_status'] = 'stale'
        report['limitations'].insert(0, 'Nến Bybit đã cũ; có thể thị trường đang nghỉ hoặc nguồn dữ liệu bị gián đoạn. Đứng ngoài và kiểm tra lại nguồn.' if vi else 'Bybit candles are stale: the market may be closed or the feed interrupted. Stay out and verify the source.')
        return report, None
    report['data_status'] = 'ready'
    report.update(decision(report['frames'][:2]))
    # H1 location is read inside the H4 dealing range, per the user's note.
    swings = report['frames'][0]['swings']
    highs = [s['price'] for s in swings if s['kind'] == 'high']
    lows = [s['price'] for s in swings if s['kind'] == 'low']
    if highs and lows:
        midpoint = (highs[-1] + lows[-1]) / 2
        for frame in report['frames'][1:]:
            close = frame['close']
            frame['location'] = 'premium' if close > midpoint else 'discount' if close < midpoint else 'equilibrium'
    if report['poi_low'] is None:
        report['scenario'] = 'Chưa có POI đủ rõ. Đứng ngoài, không tìm entry.' if vi else 'No sufficiently clear POI. Stay out; do not look for an entry.'
    else:
        low, high = report['poi_low'], report['poi_high']
        anchor = report['frames'][0]['invalidation']
        report['scenario'] = (f"Nếu giá đến vùng {low}–{high} và bias {report['bias'].upper()} còn hiệu lực, mới kiểm tra M5 và toàn bộ checklist. Mốc mất hiệu lực H4: {anchor}; cần kiểm tra đóng nến và giữ qua mốc. Chưa xác nhận entry hoặc RR." if vi else f"If price reaches {low}–{high} and the {report['bias'].upper()} bias remains valid, then check M5 and the full checklist. H4 invalidation anchor: {anchor}; verify a close and hold beyond it. Entry and RR remain unconfirmed.")
    return report, strategy[0]
