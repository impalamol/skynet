"""Market data and chart links for TradingView and CoinDCX.

Live prices come from CoinDCX's public ticker (no account or key needed).
"""

import json
import urllib.request

COINS = {"bitcoin": "BTC", "btc": "BTC", "ethereum": "ETH", "ether": "ETH", "eth": "ETH", "solana": "SOL",
         "sol": "SOL", "dogecoin": "DOGE", "doge": "DOGE", "ripple": "XRP", "xrp": "XRP", "cardano": "ADA",
         "ada": "ADA", "polygon": "POL", "matic": "MATIC", "bnb": "BNB", "binance coin": "BNB", "tron": "TRX",
         "trx": "TRX", "litecoin": "LTC", "ltc": "LTC", "shiba": "SHIB", "shib": "SHIB", "pepe": "PEPE",
         "polkadot": "DOT", "dot": "DOT", "avalanche": "AVAX", "avax": "AVAX", "chainlink": "LINK", "link": "LINK",
         "toncoin": "TON", "ton": "TON", "usdt": "USDT", "tether": "USDT"}
INTERVALS = {"1m": "1", "1 minute": "1", "5m": "5", "5 minutes": "5", "15m": "15", "15 minutes": "15",
             "30m": "30", "1h": "60", "1 hour": "60", "hourly": "60", "2h": "120", "4h": "240", "4 hours": "240",
             "1d": "D", "daily": "D", "day": "D", "1w": "W", "weekly": "W", "week": "W", "monthly": "M"}


def coin(name):
    n = name.strip().lower()
    return COINS.get(n, n.upper())


TV_SPECIAL = {"^NSEI": "NSE:NIFTY", "^NSEBANK": "NSE:BANKNIFTY", "^BSESN": "BSE:SENSEX", "^CNXIT": "NSE:CNXIT",
              "^INDIAVIX": "NSE:INDIAVIX", "NIFTY_FIN_SERVICE.NS": "NSE:FINNIFTY", "GC=F": "TVC:GOLD",
              "SI=F": "TVC:SILVER", "CL=F": "TVC:USOIL", "BZ=F": "TVC:UKOIL", "NG=F": "NYMEX:NG1!",
              "DX-Y.NYB": "TVC:DXY", "^GSPC": "SP:SPX", "^IXIC": "NASDAQ:IXIC", "^DJI": "DJ:DJI", "^VIX": "TVC:VIX",
              "^TNX": "TVC:US10Y", "^N225": "TVC:NI225", "^FTSE": "TVC:UKX", "^GDAXI": "XETR:DAX", "^HSI": "TVC:HSI"}


def tradingview_symbol(symbol):
    """Map any market Skynet knows to TradingView's EXCHANGE:TICKER form."""
    import marketdata
    kind, sym = marketdata.classify(symbol)
    if kind == "crypto":
        return None
    if sym in TV_SPECIAL:
        return TV_SPECIAL[sym]
    if kind == "forex":
        pair = sym.replace("=X", "")
        return f"FX_IDC:{pair}" if "INR" in pair else f"FX:{pair}"
    if sym.endswith(".NS"):
        return "NSE:" + sym[:-3]
    if sym.endswith(".BO"):
        return "BSE:" + sym[:-3]
    return sym


def tradingview_url(symbol=None, interval=None):
    url = "https://www.tradingview.com/chart/"
    params = []
    if symbol:
        s = symbol.strip().upper()
        if ":" not in s and tradingview_symbol(symbol):
            s = tradingview_symbol(symbol)
        if ":" not in s:
            base = coin(s)
            if base in COINS.values() and not s.endswith(("USDT", "INR", "USD")):
                s = f"BINANCE:{base}USDT"
            elif s.endswith("USDT"):
                s = f"BINANCE:{s}"
        params.append(f"symbol={s}")
    if interval:
        params.append(f"interval={INTERVALS.get(interval.lower(), interval)}")
    return url + ("?" + "&".join(params) if params else "")


def coindcx_url(pair=None):
    if not pair:
        return "https://coindcx.com/"
    p = pair.strip().upper().replace("/", "").replace("-", "")
    if not p.endswith(("INR", "USDT")):
        p = coin(p) + "INR"
    return f"https://coindcx.com/trade/{p}"


def price(name, quote=None):
    """Spoken price report for a coin from CoinDCX's public ticker."""
    base = coin(name)
    req = urllib.request.Request("https://api.coindcx.com/exchange/ticker",
                                 headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    with urllib.request.urlopen(req, timeout=10) as r:
        ticker = {t["market"]: t for t in json.loads(r.read())}
    quotes = [quote.upper()] if quote else ["INR", "USDT"]
    lines = []
    for q in quotes:
        t = ticker.get(base + q)
        if t:
            last = float(t["last_price"])
            change = float(t.get("change_24_hour") or 0)
            sym = "rupees" if q == "INR" else "USDT"
            lines.append(f"{base} on CoinDCX: {last:,.2f} {sym}, {change:+.2f} percent in 24 hours.")
    return " ".join(lines) or f"Market {base} not found on CoinDCX."
