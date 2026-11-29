"""One candle source for every market Skynet watches. No accounts or keys.

- Crypto: CoinDCX public candles.
- Indian stocks and indices, forex, commodities, global indices: Yahoo Finance chart data.

Yahoo's chart endpoint is free but unofficial: it can change or rate-limit without notice.
"""

import json
import re
import time
import urllib.request

import markets

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}

ALIASES = {
    # Indian indices
    "nifty": "^NSEI", "nifty50": "^NSEI", "nifty 50": "^NSEI", "banknifty": "^NSEBANK", "bank nifty": "^NSEBANK",
    "sensex": "^BSESN", "finnifty": "NIFTY_FIN_SERVICE.NS", "nifty it": "^CNXIT", "niftyit": "^CNXIT",
    "midcap": "^NSEMDCP50", "india vix": "^INDIAVIX", "indiavix": "^INDIAVIX", "vix india": "^INDIAVIX",
    # global indices
    "s&p": "^GSPC", "s&p 500": "^GSPC", "sp500": "^GSPC", "spx": "^GSPC", "nasdaq": "^IXIC", "nasdaq 100": "^NDX",
    "dow": "^DJI", "dow jones": "^DJI", "us30": "^DJI", "vix": "^VIX", "nikkei": "^N225", "ftse": "^FTSE",
    "dax": "^GDAXI", "hang seng": "^HSI", "dxy": "DX-Y.NYB", "dollar index": "DX-Y.NYB",
    # commodities
    "gold": "GC=F", "xauusd": "GC=F", "silver": "SI=F", "xagusd": "SI=F", "crude": "CL=F", "crude oil": "CL=F",
    "oil": "CL=F", "wti": "CL=F", "brent": "BZ=F", "natural gas": "NG=F", "natgas": "NG=F", "copper": "HG=F",
    "us10y": "^TNX", "10 year yield": "^TNX",
}
CURRENCIES = {"USD", "EUR", "GBP", "JPY", "INR", "AUD", "CAD", "CHF", "NZD", "CNY", "SGD", "HKD", "AED", "SAR",
              "ZAR", "SEK", "NOK", "MXN", "TRY", "KRW"}
CRYPTO = set(markets.COINS) | set(markets.COINS.values())


def classify(name):
    """Return (kind, yahoo_symbol_or_None) where kind is crypto, forex, india, global or stock."""
    raw = name.strip()
    low = raw.lower()
    if low in ALIASES:
        sym = ALIASES[low]
        return ("india" if sym.endswith(".NS") or sym in ("^NSEI", "^NSEBANK", "^BSESN", "^CNXIT", "^NSEMDCP50",
                                                          "^INDIAVIX") else "global"), sym
    up = re.sub(r"[/\s_-]", "", raw.upper())
    if len(up) == 6 and up[:3] in CURRENCIES and up[3:] in CURRENCIES:
        return "forex", f"{up}=X"
    base = re.sub(r"(USDT|INR)$", "", up)
    if low in CRYPTO or base in CRYPTO or base.lower() in CRYPTO:
        return "crypto", None
    if up.endswith((".NS", ".BO")) or "^" in up or "=" in up:
        return ("india" if up.endswith((".NS", ".BO")) else "global"), up
    return "india", f"{up}.NS"   # default: an NSE-listed stock symbol such as RELIANCE or TCS


# ---------------------------------------------------------------- Yahoo candles
YAHOO_PLAN = {  # our interval -> (yahoo interval, range, resample factor)
    "1m": ("1m", "5d", 1), "5m": ("5m", "30d", 1), "15m": ("15m", "60d", 1), "30m": ("30m", "60d", 1),
    "1h": ("60m", "180d", 1), "2h": ("60m", "365d", 2), "4h": ("60m", "730d", 4), "6h": ("60m", "730d", 6),
    "8h": ("60m", "730d", 8), "1d": ("1d", "5y", 1), "3d": ("1d", "10y", 3), "1w": ("1wk", "10y", 1),
}


def yahoo_candles(symbol, interval="4h"):
    yi, rng, factor = YAHOO_PLAN.get(interval, YAHOO_PLAN["4h"])
    url = f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(symbol)}?interval={yi}&range={rng}"
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        chart = json.loads(r.read())["chart"]
    if not chart.get("result"):
        raise ValueError(f"No data for {symbol}: {chart.get('error')}")
    res = chart["result"][0]
    q = res["indicators"]["quote"][0]
    out = []
    for i, ts in enumerate(res.get("timestamp") or []):
        o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
        if None in (o, h, l, c):
            continue
        out.append({"time": ts * 1000, "open": o, "high": h, "low": l, "close": c, "volume": q["volume"][i] or 0})
    if factor > 1:   # group consecutive bars (session-aware enough for trend and levels)
        grouped = []
        for k in range(0, len(out), factor):
            g = out[k:k + factor]
            grouped.append({"time": g[0]["time"], "open": g[0]["open"], "high": max(x["high"] for x in g),
                            "low": min(x["low"] for x in g), "close": g[-1]["close"],
                            "volume": sum(x["volume"] for x in g)})
        out = grouped
    return out[-1000:], res["meta"]


def nse_open_now():
    """NSE cash session: 9:15 to 15:30 IST, Monday to Friday (exchange holidays not included)."""
    t = time.gmtime(time.time() + 5.5 * 3600)
    minutes = t.tm_hour * 60 + t.tm_min
    return t.tm_wday < 5 and 555 <= minutes <= 930


def fx_open_now():
    """Spot forex trades from Sunday 22:00 to Friday 22:00 UTC (approximate)."""
    t = time.gmtime()
    if t.tm_wday == 5:
        return False
    if t.tm_wday == 4 and t.tm_hour >= 22:
        return False
    if t.tm_wday == 6 and t.tm_hour < 22:
        return False
    return True


def get(name, interval="4h", quote=None):
    """Return (label, candles, unit, kind, note) for any market."""
    kind, sym = classify(name)
    if kind == "crypto":
        import analyst
        label, pair = analyst.resolve_pair(name, quote)
        return label + " on CoinDCX", analyst.candles(pair, interval), ("INR" if label.endswith("INR") else "USDT"), \
            kind, "Crypto trades 24/7."
    cs, meta = yahoo_candles(sym, interval)
    unit = meta.get("currency") or ""
    label = f"{meta.get('symbol', sym)} ({meta.get('longName') or meta.get('shortName') or name})"
    if kind == "india":
        note = "NSE is OPEN now." if nse_open_now() else "NSE is CLOSED now; the last candle is from the last session."
    elif kind == "forex":
        note = ("Forex market is OPEN." if fx_open_now() else "Forex market is CLOSED for the weekend.") + \
               " Volume is not reported for spot forex."
    else:
        note = "Exchange hours vary; data may be delayed."
    return label, cs, unit, kind, note
