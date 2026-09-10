"""Conservative, reproducible H4/H1 evidence. Supplemental rules are explicit.

Confirmed 2-left/2-right pivots; structure outranks EMA. Open candles
contribute provisional indicators, never confirmed pivots. A broken structural anchor is transition, never an
immediate reversal. These operational definitions are not backtest claims.
"""
from datetime import datetime, timezone


def ema(values: list[float], period: int) -> float:
    value = sum(values[:period]) / period
    for close in values[period:]:
        value += 2 / (period + 1) * (close - value)
    return round(value, 5)


def frame_evidence(candles: list[dict], timeframe: str) -> dict:
    if sum(c.get('closed', True) for c in candles) < 250:
        raise ValueError('At least 250 closed candles required for EMA200')
    closes = [c['close'] for c in candles]
    pivots = []
    for i in range(2, len(candles) - 2):
        bar = candles[i]
        neighbours = candles[i-2:i] + candles[i+1:i+3]
        if not all(c.get('closed', True) for c in [bar, *neighbours]):
            continue
        high = all(bar['high'] > c['high'] for c in neighbours)
        low = all(bar['low'] < c['low'] for c in neighbours)
        # An outside candle can contain both extremes; order is unknowable.
        if high == low:
            continue
        kind = 'high' if high else 'low'
        point = {'time': bar['time'], 'price': bar[kind], 'kind': kind}
        if pivots and pivots[-1]['kind'] == kind:
            if (high and point['price'] > pivots[-1]['price']) or (low and point['price'] < pivots[-1]['price']):
                pivots[-1] = point
        else:
            pivots.append(point)
    highs = [p for p in pivots if p['kind'] == 'high']
    lows = [p for p in pivots if p['kind'] == 'low']
    structure = 'range'
    if len(highs) >= 2 and len(lows) >= 2:
        if highs[-1]['price'] > highs[-2]['price'] and lows[-1]['price'] > lows[-2]['price']:
            structure = 'bullish'
        elif highs[-1]['price'] < highs[-2]['price'] and lows[-1]['price'] < lows[-2]['price']:
            structure = 'bearish'
    close = closes[-1]
    anchor = lows[-1]['price'] if structure == 'bullish' else highs[-1]['price'] if structure == 'bearish' else None
    # Average true range is only a scale for overlap/momentum, not a signal.
    atr = sum(max(candles[i]['high'] - candles[i]['low'], abs(candles[i]['high'] - closes[i-1]), abs(candles[i]['low'] - closes[i-1])) for i in range(len(candles)-14, len(candles))) / 14
    change = closes[-1] - closes[-6]
    momentum = 'neutral' if abs(change) <= atr * .5 else 'bullish' if change > 0 else 'bearish'
    leg = 'consolidation'
    broken = (structure == 'bullish' and close < anchor) or (structure == 'bearish' and close > anchor)
    if broken:
        leg = 'transition'
    elif structure != 'range' and pivots:
        last = pivots[-1]
        direction = 'bullish' if close > last['price'] else 'bearish'
        if abs(close - last['price']) > atr * .5:
            leg = direction + ('_impulse' if direction == structure else '_correction')
    e20, e50, e200 = [ema(closes, p) for p in (20, 50, 200)]
    alignment = 'bullish' if close > e20 > e50 > e200 else 'bearish' if close < e20 < e50 < e200 else 'mixed'
    location = 'unknown'
    if highs and lows:
        middle = (highs[-1]['price'] + lows[-1]['price']) / 2
        location = 'equilibrium' if abs(close-middle) < atr*.1 else 'premium' if close > middle else 'discount'
    duration = {'H4': 14400, 'H1': 3600, 'M15': 900}[timeframe]
    as_of = min(candles[-1]['time'] + duration*1000, candles[-1].get('observed_at', candles[-1]['time'] + duration*1000))
    return dict(timeframe=timeframe, as_of=datetime.fromtimestamp(as_of/1000, timezone.utc).isoformat(), close=close,
                structure=structure, current_leg=leg, momentum=momentum,
                ema20=e20, ema50=e50, ema200=e200, ema_alignment=alignment,
                invalidation=anchor, location=location, swings=pivots[-12:], candles=candles[-120:])


def decision(frames: list[dict]) -> dict:
    h4, h1 = frames
    sign = lambda v: 1 if v == 'bullish' else -1 if v == 'bearish' else 0
    score = 2*sign(h4['structure']) + sign(h4['momentum']) + sign(h4['ema_alignment']) + 2*sign(h1['structure'])
    score += 1 if h1['current_leg'] == 'bullish_impulse' else -1 if h1['current_leg'] == 'bearish_impulse' else 0
    bias = 'no_trade'
    # Score supports structural bias; it can never overrule H4 structure.
    if all(f['current_leg'] != 'transition' and f['structure'] != 'range' for f in frames):
        if h4['structure'] == 'bullish' and score > 0:
            bias = 'buy'
        elif h4['structure'] == 'bearish' and score < 0:
            bias = 'sell'
    low = high = target = None
    if bias != 'no_trade':
        kind = 'low' if bias == 'buy' else 'high'
        pivots = [p for p in h4['swings'] if p['kind'] == kind]
        if pivots:
            bar = next((b for b in h4['candles'] if b['time'] == pivots[-1]['time']), None)
            if bar:
                low = bar['low'] if bias == 'buy' else max(bar['open'], bar['close'])
                high = min(bar['open'], bar['close']) if bias == 'buy' else bar['high']
                others = [p['price'] for p in h4['swings'] if p['kind'] != kind]
                target = others[-1] if others else None
                if low >= high or target is None or (bias == 'buy' and target <= high) or (bias == 'sell' and target >= low):
                    low = high = target = None
    return dict(bias=bias, score=score, poi_low=low, poi_high=high, target=target)
