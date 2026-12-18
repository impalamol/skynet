"""Evidence-based market pattern analysis with historical analogs and forecast scoring.

Uses only retrieved OHLCV candles. The model reports uncertainty and scores prior predictions;
it does not place live trades. Data feed timing/quality depends on the upstream public source.
"""
from __future__ import annotations

import json
import math
import os
import statistics
import time
from pathlib import Path

import analyst
import marketdata

HERE = Path(__file__).resolve().parent
STATE = HERE / "market_patterns.json"
HORIZON = 5
MIN_ANALOGS = 12
MAX_HISTORY = 900

TF_MS = {"1m": 60_000, "5m": 300_000, "15m": 900_000, "30m": 1_800_000, "1h": 3_600_000,
         "2h": 7_200_000, "4h": 14_400_000, "6h": 21_600_000, "8h": 28_800_000,
         "1d": 86_400_000, "3d": 259_200_000, "1w": 604_800_000, "daily": 86_400_000, "weekly": 604_800_000}


def _load():
    try:
        data = json.loads(STATE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {"forecasts": []}
    except (OSError, ValueError):
        return {"forecasts": []}


def _save(state):
    state["forecasts"] = state.get("forecasts", [])[-2500:]
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1), encoding="utf-8")
    os.replace(tmp, STATE)


def _std(values):
    return statistics.pstdev(values) if len(values) > 1 else 0.0


def _features(cs, end):
    window = cs[:end + 1]
    closes = [float(c["close"]) for c in window]
    if len(closes) < 52 or closes[-1] <= 0:
        return None
    returns = [(b / a) - 1 for a, b in zip(closes[-21:-1], closes[-20:]) if a]
    vol = max(0.0001, _std(returns))
    r5 = closes[-1] / closes[-6] - 1 if closes[-6] else 0.0
    r20 = closes[-1] / closes[-21] - 1 if closes[-21] else 0.0
    rsi = analyst.rsi(closes[-100:]) or 50.0
    vols = [float(c.get("volume") or 0) for c in window[-21:-1]]
    avg_vol = sum(vols) / len(vols) if vols else 0.0
    curr_vol = float(window[-1].get("volume") or 0)
    ratio = curr_vol / avg_vol if avg_vol > 0 else 1.0
    return [max(-5.0, min(5.0, r5 / (vol * math.sqrt(5)))),
            max(-5.0, min(5.0, r20 / (vol * math.sqrt(20)))),
            max(-3.0, min(3.0, math.log(max(0.05, min(20.0, ratio))))),
            max(-3.0, min(3.0, (rsi - 50.0) / 20.0))], vol, rsi, ratio


def _label(ret, threshold):
    return "UP" if ret > threshold else "DOWN" if ret < -threshold else "SIDEWAYS"


def _wilson(successes, n, z=1.96):
    if n <= 0:
        return (0.0, 1.0)
    p = successes / n
    den = 1 + z * z / n
    center = (p + z * z / (2 * n)) / den
    spread = z * math.sqrt((p * (1 - p) / n) + (z * z / (4 * n * n))) / den
    return max(0.0, center - spread), min(1.0, center + spread)


def _candle_pattern(cs):
    if not cs:
        return "unavailable"
    c = cs[-1]
    o, h, l, close = map(float, (c["open"], c["high"], c["low"], c["close"]))
    span = max(1e-9, h - l)
    body = abs(close - o)
    upper, lower = h - max(o, close), min(o, close) - l
    if body / span < 0.08:
        return "doji-like / indecision candle"
    if lower > body * 2.2 and upper < body * 0.8:
        return "hammer-like candle (context required)"
    if upper > body * 2.2 and lower < body * 0.8:
        return "shooting-star-like candle (context required)"
    if len(cs) > 1:
        p = cs[-2]
        po, pc = float(p["open"]), float(p["close"])
        if pc < po and close > o and o <= pc and close >= po:
            return "bullish engulfing-like candle"
        if pc > po and close < o and o >= pc and close <= po:
            return "bearish engulfing-like candle"
    return "no simple single-candle pattern detected"


def _resolve(asset, interval, candles, state):
    closes = [float(c["close"]) for c in candles]
    times = [int(c["time"]) for c in candles]
    changed = False
    for f in state.get("forecasts", []):
        if f.get("asset", "").lower() != asset.lower() or f.get("interval") != interval or f.get("outcome"):
            continue
        prior = [i for i, ts in enumerate(times) if ts <= f.get("ts", 0)]
        if prior and prior[-1] + HORIZON < len(times):
            idx = prior[-1] + HORIZON
        else:
            candidates = [i for i, ts in enumerate(times) if ts >= f.get("target_time", float("inf"))]
            if not candidates:
                continue
            idx = candidates[0]
        if idx >= len(closes) or idx < 1:
            continue
        ret = closes[idx] / f["price"] - 1 if f.get("price") else 0
        f["outcome"] = _label(ret, float(f.get("threshold", 0.001)))
        f["return"] = ret
        f["correct"] = f["outcome"] == f.get("forecast")
        f["resolved_at"] = time.time()
        changed = True
    return changed


def report(asset: str, interval: str = "1d") -> str:
    asset = (asset or "nifty").strip()
    interval = interval.lower().strip()
    if interval not in TF_MS:
        interval = "1d"
    label, cs, unit, kind, note = marketdata.get(asset, interval)
    if len(cs) < 80:
        return (f"PATTERN SCAN UNAVAILABLE: {label} provided only {len(cs)} candles on {interval}; at least 80 are needed. "
                "Try a longer history/timeframe or another symbol.\n" + note)
    cs = cs[-MAX_HISTORY:]
    closes = [float(c["close"]) for c in cs]
    current = _features(cs, len(cs) - 1)
    if current is None:
        return "Not enough valid candles for a reliable pattern scan."
    vector, vol, rsi, volume_ratio = current
    ema20 = analyst.ema(closes, 20)[-1]
    ema50 = analyst.ema(closes, 50)[-1]
    macd_line, signal, hist, prev_hist = analyst.macd(closes)
    last = closes[-1]
    ret20 = closes[-1] / closes[-21] - 1
    recent_high = max(float(c["high"]) for c in cs[-21:-1])
    recent_low = min(float(c["low"]) for c in cs[-21:-1])
    breakout = "upward 20-bar range break" if last > recent_high else "downward 20-bar range break" if last < recent_low else "inside prior 20-bar range"
    trend = "bullish structure" if last > ema20 > ema50 else "bearish structure" if last < ema20 < ema50 else "mixed / range structure"
    momentum = "positive" if ret20 > 0.005 else "negative" if ret20 < -0.005 else "near flat"
    macd_state = "bullish MACD momentum" if hist > 0 else "bearish MACD momentum"
    if hist > 0 and prev_hist <= 0: macd_state += " (histogram crossed above zero recently)"
    if hist < 0 and prev_hist >= 0: macd_state += " (histogram crossed below zero recently)"
    vol_ratio = max(0.0001, min(20.0, volume_ratio))
    current_bar = cs[-1]
    candle_pattern = _candle_pattern(cs)

    analogs = []
    max_end = len(cs) - HORIZON - 1
    for end in range(55, max_end, 3):
        old = _features(cs, end)
        if old is None:
            continue
        old_vec, old_vol, _, _ = old
        # The future labels are separate from the features, avoiding look-ahead into the target window.
        future_price = float(cs[end + HORIZON]["close"])
        start_price = float(cs[end]["close"])
        if start_price <= 0:
            continue
        fwd = future_price / start_price - 1
        threshold = max(0.001, old_vol * math.sqrt(HORIZON) * 0.45)
        label_out = _label(fwd, threshold)
        distance = math.sqrt(sum((a - b) ** 2 for a, b in zip(vector, old_vec)))
        analogs.append((distance, label_out, fwd, int(cs[end]["time"])))
    analogs.sort(key=lambda row: row[0])
    similar = analogs[:min(35, len(analogs))]
    state = _load()
    if _resolve(asset, interval, cs, state):
        _save(state)
    counts = {k: sum(1 for a in similar if a[1] == k) for k in ("UP", "DOWN", "SIDEWAYS")}
    n = len(similar)
    denom = n + 3
    analog_probs = {k: (counts[k] + 1) / denom for k in counts} if n else {k: 0.0 for k in counts}
    resolved = [f for f in state.get("forecasts", []) if f.get("asset", "").lower() == asset.lower()
                and f.get("interval") == interval and f.get("outcome")][-100:]
    accuracy = (sum(1 for f in resolved if f.get("correct")) / len(resolved)) if resolved else None

    # Learn a small, conservative market-regime prior from outcomes already observed by this
    # scanner. This never uses the current candle's future; prior predictions must have resolved.
    prior_counts = {k: sum(1 for f in resolved if f.get("outcome") == k) for k in ("UP", "DOWN", "SIDEWAYS")}
    prior_n = len(resolved)
    prior_probs = {k: (prior_counts[k] + 1) / (prior_n + 3) for k in prior_counts} if prior_n else {k: 1 / 3 for k in prior_counts}
    blend_weight = min(0.25, prior_n / (prior_n + 20) * 0.25) if prior_n >= 10 else 0.0
    probs = {k: ((1 - blend_weight) * analog_probs[k] + blend_weight * prior_probs[k]) for k in analog_probs}
    forecast = max(probs, key=probs.get) if n >= MIN_ANALOGS else "INSUFFICIENT HISTORY"
    timestamp = int(cs[-1]["time"])
    existing = next((f for f in state.get("forecasts", []) if f.get("asset", "").lower() == asset.lower()
                     and f.get("interval") == interval and f.get("ts") == timestamp), None)
    if not existing and forecast != "INSUFFICIENT HISTORY":
        state.setdefault("forecasts", []).append({"asset": asset, "interval": interval, "ts": timestamp,
            "price": last, "forecast": forecast, "probabilities": probs, "analog_probabilities": analog_probs,
            "n_analogs": n, "learned_prior_n": prior_n, "prior_blend_weight": blend_weight,
            "threshold": max(0.001, vol * math.sqrt(HORIZON) * 0.45),
            "target_time": timestamp + TF_MS[interval] * HORIZON, "outcome": None})
        _save(state)

    lines = [f"HISTORICAL PATTERN SCAN — {label}", f"Latest candle timestamp: {time.strftime('%Y-%m-%d %H:%M UTC', time.gmtime(timestamp / 1000))} | timeframe: {interval}",
             f"Last close: {last:,.4f} {unit}; source note: {note}",
             f"Structure: {trend}; 20-bar momentum {ret20:+.2%} ({momentum}); price vs EMA20/EMA50: {last / ema20 - 1:+.2%} / {last / ema50 - 1:+.2%}.",
             f"Momentum: RSI(14) {rsi:.1f}; MACD histogram {hist:+.5f} — {macd_state}.",
             f"Volatility proxy: standard deviation of recent returns {vol:.2%}; latest volume / prior-20 average {vol_ratio:.2f}x.",
             f"Range state: {breakout}; prior 20-bar high {recent_high:,.4f}, low {recent_low:,.4f}.",
             f"Latest candle shape: {candle_pattern}. It is a pattern clue, not a standalone signal."]
    if n >= MIN_ANALOGS:
        lines.append(f"5-bar historical analog forecast: {forecast}; adjusted direction estimates UP {probs['UP']:.0%}, DOWN {probs['DOWN']:.0%}, SIDEWAYS {probs['SIDEWAYS']:.0%} (nearest analogs n={n}; Laplace-smoothed).")
        lines.append("Analog sample outcomes: " + ", ".join(f"{k.lower()}={counts[k]}" for k in counts) + ".")
        intervals = []
        for key in ("UP", "DOWN", "SIDEWAYS"):
            lo, hi = _wilson(counts[key], n)
            intervals.append(f"{key} {lo:.0%}–{hi:.0%}")
        lines.append("Approx. 95% Wilson intervals for the raw analog proportions: " + "; ".join(intervals) + ". These cover sampling noise only, not regime shifts.")
        if blend_weight:
            lines.append(f"Adaptive learning: blended in past scored market outcomes from this scanner (resolved forecasts n={prior_n}, prior weight={blend_weight:.0%}); learned outcome mix UP {prior_probs['UP']:.0%}, DOWN {prior_probs['DOWN']:.0%}, SIDEWAYS {prior_probs['SIDEWAYS']:.0%}.")
        else:
            lines.append(f"Adaptive learning: {prior_n} prior scored forecast(s); at least 10 are required before prior outcomes influence the next forecast.")
    else:
        lines.append(f"Forecast withheld: only {n} comparable historical patterns were found; {MIN_ANALOGS} are required.")
    lines.append(f"Historical forecast scoring: {len(resolved)} resolved forecasts in the recent sample; " +
                 (f"exact direction-class accuracy {accuracy:.0%}." if accuracy is not None else "no resolved forecasts yet."))
    lines.append("Limitations: observational historical analogs, no guarantee of future performance, public data can be delayed or revised. Not financial advice.")
    return "\n".join(lines)
