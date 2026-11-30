"""Skynet's market analyst: real candles (CoinDCX for crypto, Yahoo Finance for Indian stocks, indices,
forex and commodities; no keys) and indicators computed in code.

The numbers are calculated here, not guessed by the AI. The brain only interprets
the finished report, so a small model cannot invent an RSI or a price.
"""

import json
import urllib.request

import markets

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
INTERVALS = {"1m": "1m", "5m": "5m", "15m": "15m", "30m": "30m", "1h": "1h", "2h": "2h", "4h": "4h", "6h": "6h",
             "8h": "8h", "1d": "1d", "daily": "1d", "day": "1d", "3d": "3d", "1w": "1w", "weekly": "1w", "week": "1w",
             "hourly": "1h", "1 hour": "1h", "4 hour": "4h", "4 hours": "4h", "15 min": "15m", "5 min": "5m"}


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=12) as r:
        return json.loads(r.read())


def resolve_pair(name, quote=None):
    """'btc' -> ('BTCUSDT', 'B-BTC_USDT'). INR pairs when quote='inr'."""
    base = markets.coin(name)
    quote = (quote or "USDT").upper()
    want = base if base.endswith(("USDT", "INR")) else base + quote
    for m in _get("https://api.coindcx.com/exchange/v1/markets_details"):
        if m.get("coindcx_name") == want:
            return want, m["pair"]
    raise ValueError(f"Market {want} not found on CoinDCX.")


# CoinDCX serves only 1m, 15m, 1h and 1d candles (max 1000). Other timeframes are built from those.
BUILD = {"1m": ("1m", 1), "5m": ("1m", 5), "15m": ("15m", 1), "30m": ("15m", 2), "1h": ("1h", 1),
         "2h": ("1h", 2), "4h": ("1h", 4), "6h": ("1h", 6), "8h": ("1h", 8), "1d": ("1d", 1),
         "3d": ("1d", 3), "1w": ("1d", 7)}
BASE_MS = {"1m": 60_000, "15m": 900_000, "1h": 3_600_000, "1d": 86_400_000}


def candles(pair, interval="4h"):
    base, n = BUILD.get(interval, ("1h", 4))
    data = sorted(_get(f"https://public.coindcx.com/market_data/candles?pair={pair}&interval={base}&limit=1000"),
                  key=lambda c: c["time"])  # oldest first
    if n == 1:
        return data
    span = BASE_MS[base] * n
    offset = 4 * 86_400_000 if interval == "1w" else 0   # weeks start on Monday (epoch day 0 was a Thursday)
    out = []
    for c in data:
        bucket = (c["time"] - offset) // span
        if out and out[-1]["bucket"] == bucket:
            o = out[-1]
            o["high"], o["low"] = max(o["high"], c["high"]), min(o["low"], c["low"])
            o["close"], o["volume"] = c["close"], o["volume"] + c["volume"]
        else:
            out.append({**c, "bucket": bucket})
    return out


# ---------------------------------------------------------------- indicators
def ema(values, n):
    k, out, prev = 2 / (n + 1), [], None
    for v in values:
        prev = v if prev is None else v * k + prev * (1 - k)
        out.append(prev)
    return out


def sma(values, n):
    return [sum(values[i - n + 1:i + 1]) / n if i >= n - 1 else None for i in range(len(values))]


def rsi(closes, n=14):
    gains, losses = [], []
    for a, b in zip(closes, closes[1:]):
        gains.append(max(b - a, 0))
        losses.append(max(a - b, 0))
    if len(gains) < n:
        return None
    ag, al = sum(gains[:n]) / n, sum(losses[:n]) / n
    for g, l in zip(gains[n:], losses[n:]):       # Wilder smoothing
        ag, al = (ag * (n - 1) + g) / n, (al * (n - 1) + l) / n
    return 100.0 if al == 0 else 100 - 100 / (1 + ag / al)


def macd(closes):
    line = [a - b for a, b in zip(ema(closes, 12), ema(closes, 26))]
    signal = ema(line, 9)
    return line[-1], signal[-1], line[-1] - signal[-1], line[-2] - signal[-2]


def atr(cs, n=14):
    trs = [max(c["high"] - c["low"], abs(c["high"] - p["close"]), abs(c["low"] - p["close"])) for p, c in zip(cs, cs[1:])]
    if len(trs) < n:
        return None
    a = sum(trs[:n]) / n
    for t in trs[n:]:
        a = (a * (n - 1) + t) / n
    return a


def bollinger(closes, n=20, k=2.0):
    w = closes[-n:]
    mid = sum(w) / n
    sd = (sum((x - mid) ** 2 for x in w) / n) ** 0.5
    return mid - k * sd, mid, mid + k * sd


def swings(cs, left=3, right=3):
    """Fractal swing highs and lows (a candle higher/lower than `left` before and `right` after)."""
    highs, lows = [], []
    for i in range(left, len(cs) - right):
        h, l = cs[i]["high"], cs[i]["low"]
        if all(h > cs[j]["high"] for j in range(i - left, i + right + 1) if j != i):
            highs.append(h)
        if all(l < cs[j]["low"] for j in range(i - left, i + right + 1) if j != i):
            lows.append(l)
    return highs, lows


def _levels(points, price, above):
    pts = sorted({round(p, 8) for p in points if (p > price if above else p < price)}, reverse=not above)
    merged = []
    for p in pts:  # merge levels within 0.5% of each other
        if not merged or abs(p - merged[-1]) / merged[-1] > 0.005:
            merged.append(p)
    return merged[:3]


def fmt(x):
    if x is None:
        return "n/a"
    if abs(x) >= 1000:
        return f"{x:,.2f}"
    if abs(x) >= 1:
        return f"{x:,.4f}"   # forex and low-priced assets need pip precision
    return f"{x:.6f}"


# ---------------------------------------------------------------- report
def analyze(name, interval="4h", quote=None):
    """Plain-text technical report for the brain to interpret."""
    return snapshot(name, interval, quote)["text"]


def snapshot(name, interval="4h", quote=None, candles=None):
    """All computed values as a dict (used by the paper trader), plus the text report under 'text'.
    `candles` = (market, candle list, unit, kind, session note) replays history instead of fetching
    (learning.py uses it to rebuild the plans Skynet would have made in the past)."""
    interval = INTERVALS.get((interval or "4h").lower(), interval or "4h")
    if interval not in BUILD:
        interval = "4h"
    if candles is None:
        import marketdata
        market, cs, q, kind, session_note = marketdata.get(name, interval, quote)
    else:
        market, cs, q, kind, session_note = candles
    if len(cs) < 60:
        return {"text": f"Insufficient candle history for {market} on {interval}.", "ok": False}
    closes = [c["close"] for c in cs]
    vols = [c["volume"] for c in cs]
    price = closes[-1]
    e20, e50 = ema(closes, 20)[-1], ema(closes, 50)[-1]
    e200 = ema(closes, 200)[-1] if len(closes) >= 200 else None
    r = rsi(closes)
    m_line, m_sig, m_hist, m_hist_prev = macd(closes)
    a = atr(cs)
    bl, bm, bu = bollinger(closes)
    width = (bu - bl) / bm * 100
    widths = []
    for i in range(len(closes) - 100, len(closes)):
        lo, mi, up = bollinger(closes[:i + 1])
        widths.append((up - lo) / mi * 100)
    squeeze = width <= sorted(widths)[len(widths) // 5]
    # the newest candle is still forming, so judge volume on the last completed one
    vol_ratio = vols[-2] / (sum(vols[-22:-2]) / 20) if sum(vols[-22:-2]) else None
    highs, lows = swings(cs[-150:])
    res, sup = _levels(highs, price, True), _levels(lows, price, False)

    # trend: EMA stack plus higher-highs / higher-lows of the last swings
    stack_up = e20 > e50 and (e200 is None or e50 > e200)
    stack_dn = e20 < e50 and (e200 is None or e50 < e200)
    hh = len(highs) >= 2 and highs[-1] > highs[-2]
    hl = len(lows) >= 2 and lows[-1] > lows[-2]
    lh = len(highs) >= 2 and highs[-1] < highs[-2]
    ll = len(lows) >= 2 and lows[-1] < lows[-2]
    if stack_up and price > e50 and (hh or hl):
        trend = "UPTREND (EMAs stacked bullish, higher swing points)"
    elif stack_dn and price < e50 and (lh or ll):
        trend = "DOWNTREND (EMAs stacked bearish, lower swing points)"
    else:
        trend = "RANGE / TRANSITION (mixed EMA stack or swing structure)"

    chg = lambda n: (price / closes[-1 - n] - 1) * 100 if len(closes) > n else None
    rsi_note = "overbought" if r and r >= 70 else "oversold" if r and r <= 30 else "neutral"
    macd_note = ("bullish cross" if m_hist > 0 >= m_hist_prev else "bearish cross" if m_hist < 0 <= m_hist_prev
                 else "bullish momentum" if m_hist > 0 else "bearish momentum")
    stop_long = price - 1.5 * a if a else None
    stop_short = price + 1.5 * a if a else None

    plans, plan_data = [], []
    if a and sup and res:
        # long: buy near the nearest support, stop 1 ATR under it, target the nearest resistance
        l_entry, l_stop, l_tgt = sup[0], sup[0] - a, res[0]
        # short: sell near the nearest resistance, stop 1 ATR above it, target the nearest support
        s_entry, s_stop, s_tgt = res[0], res[0] + a, sup[0]
        for side, e_, s_, t_ in (("LONG", l_entry, l_stop, l_tgt), ("SHORT", s_entry, s_stop, s_tgt)):
            risk, reward = abs(e_ - s_), abs(t_ - e_)
            r_mult = reward / risk if risk else 0
            plan_data.append({"side": side, "entry": e_, "stop": s_, "target": t_, "r": r_mult})
            plans.append(f"{side} scenario (computed): entry near {fmt(e_)}, stop {fmt(s_)} "
                         f"(risk {risk / e_ * 100:.2f}%), target {fmt(t_)} (reward {reward / e_ * 100:.2f}%), "
                         f"reward-to-risk {r_mult:.2f}R{'' if r_mult >= 1.5 else ' (below 1.5R: weak setup)'}. "
                         f"Invalidated if price closes {'below' if side == 'LONG' else 'above'} {fmt(s_)}.")
    trend_side = "LONG" if trend.startswith("UP") else "SHORT" if trend.startswith("DOWN") else "neither"
    plans.append(f"Trend-aligned side: {trend_side}. Counter-trend scenarios carry lower probability.")

    lines = [
        f"MARKET {market}, {interval} candles, {len(cs)} bars. Last close {fmt(price)} {q}. {session_note}",
        f"Change: last bar {chg(1):+.2f}%, last 6 bars {chg(6):+.2f}%, last 30 bars {chg(30):+.2f}%.",
        f"Trend: {trend}.",
        f"EMA20 {fmt(e20)}, EMA50 {fmt(e50)}, EMA200 {fmt(e200)}. Price is "
        f"{'above' if price > e50 else 'below'} EMA50{'' if e200 is None else ' and ' + ('above' if price > e200 else 'below') + ' EMA200'}.",
        f"RSI14 {fmt(r)} ({rsi_note}).",
        f"MACD line {fmt(m_line)}, signal {fmt(m_sig)}, histogram {fmt(m_hist)} ({macd_note}).",
        f"Bollinger 20,2: lower {fmt(bl)}, middle {fmt(bm)}, upper {fmt(bu)}, width {width:.2f}%"
        f"{' (squeeze: volatility compressed, breakout risk rising)' if squeeze else ''}.",
        f"ATR14 {fmt(a)} ({(a / price * 100) if a else 0:.2f}% of price). A 1.5 ATR stop would sit near "
        f"{fmt(stop_long)} for a long or {fmt(stop_short)} for a short.",
        f"Volume: last completed bar {vol_ratio:.2f}x the 20-bar average." if vol_ratio is not None
        else "Volume: not available for this market.",
        f"Nearest resistance (swing highs): {', '.join(fmt(x) for x in res) or 'none found'}.",
        f"Nearest support (swing lows): {', '.join(fmt(x) for x in sup) or 'none found'}.",
    ] + plans
    return {"ok": True, "text": "\n".join(lines), "market": market, "name": name, "interval": interval,
            "kind": kind, "unit": q, "price": price, "atr": a, "rsi": r, "ema20": e20, "ema50": e50,
            "ema200": e200, "macd_hist": m_hist, "trend": trend.split(" ")[0], "support": sup,
            "resistance": res, "plans": plan_data, "session": session_note, "last_time": cs[-1]["time"]}


def position_size(account, risk_pct, entry=None, stop=None, stop_pct=None, leverage=None):
    """Exact position sizing. Returns a plain-text report."""
    risk_amt = account * risk_pct / 100
    if stop_pct is None:
        if not entry or not stop or entry == stop:
            return "Insufficient data. Give a stop as a percent, or both entry and stop prices."
        stop_pct = abs(entry - stop) / entry * 100
    value = risk_amt / (stop_pct / 100)
    lines = [f"Account {account:,.2f}. Risk {risk_pct:g}% = {risk_amt:,.2f} lost if the stop is hit.",
             f"Stop distance {stop_pct:.2f}%. Position value = {risk_amt:,.2f} / {stop_pct / 100:.4f} = {value:,.2f}."]
    if entry:
        lines.append(f"At entry {entry:,.2f} that is {value / entry:,.6f} units.")
    if leverage:
        lines.append(f"Margin needed at {leverage:g}x leverage: {value / leverage:,.2f}. Leverage changes margin, not risk.")
    if value > account:
        lines.append(f"Position is {value / account:.2f}x the account: it needs leverage or a wider stop with smaller size.")
    return "\n".join(lines)
