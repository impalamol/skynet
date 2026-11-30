"""Autonomy: Skynet fetches live data and runs its own analysis instead of answering from guesses.

1. plan(text): a plain question that needs data becomes Skynet commands, decided by code (fast and
   reliable even when the small local model is not):
     "should I buy BTC?"            -> forecast btc   (swarm council probabilities)
     "is nifty bullish on daily?"   -> analyze nifty on daily
     "how is ETH looking"           -> analyze eth
     "how is the market today"      -> news, analyze btc / analyze nifty
     "why is my PC slow"            -> system status, running apps
   The brain then answers the ORIGINAL question from the fetched results.

2. Watch (unprompted): while the creator is logged in, Skynet runs its own rounds in the background:
   it analyzes each watched market in turn and checks the PC's health, and reports only what is
   notable (strong trend, overbought/oversold, disk almost full, memory pressure). Results also go
   to the mission log. It never trades or changes anything; it observes and reports.
"""

import re
import time

CRYPTO = ("btc", "bitcoin", "eth", "ethereum", "ether", "sol", "solana", "xrp", "ripple", "bnb", "doge", "dogecoin",
          "ada", "cardano", "matic", "polygon", "trx", "tron", "ltc", "litecoin", "shib", "pepe", "dot", "polkadot",
          "avax", "avalanche", "link", "chainlink", "ton", "toncoin")
INDIAN = ("bank nifty", "banknifty", "fin nifty", "finnifty", "nifty", "sensex", "india vix")
GLOBAL = ("gold", "silver", "crude", "crude oil", "dxy", "nasdaq", "s&p 500", "dow")
_ALIAS = {"bitcoin": "btc", "ethereum": "eth", "ether": "eth", "solana": "sol", "ripple": "xrp", "dogecoin": "doge",
          "cardano": "ada", "polygon": "matic", "tron": "trx", "litecoin": "ltc", "polkadot": "dot",
          "avalanche": "avax", "chainlink": "link", "toncoin": "ton", "banknifty": "bank nifty",
          "finnifty": "fin nifty", "crude oil": "crude"}
ASSETS = sorted(CRYPTO + INDIAN + GLOBAL, key=len, reverse=True)
ASSET_RX = re.compile(r"\b(" + "|".join(re.escape(a) for a in ASSETS) + r")\b", re.I)
STOCK_RX = re.compile(r"\b([a-z][a-z&.-]{1,20}) (?:stock|shares?|share price)\b", re.I)
TF_RX = re.compile(r"\b(1m|5m|15m|30m|1h|2h|4h|6h|8h|1d|3d|1w|daily|weekly|hourly)\b", re.I)

DECIDE = re.compile(r"\b(?:should|shall|can|could|would) (?:i|we)\b.*\b(?:buy|sell|hold|short|long|enter|exit|"
                    r"invest|book profit|take profit|average)\b|\b(?:good|right|best) time to (?:buy|sell|enter|exit|invest)"
                    r"|\b(?:buy or sell|sell or hold|buy or hold)\b", re.I)
PREDICT = re.compile(r"\b(?:predict(?:ion)?|forecast|will .{0,30}\b(?:go|reach|rise|fall|drop|pump|dump|crash|"
                     r"break|hit|touch)|going (?:up|down)|next move|where is .{0,20} heading|price target)\b", re.I)
LOOK = re.compile(r"\b(?:bullish|bearish|outlook|trend|support|resistance|breakout|breakdown|overbought|oversold|"
                  r"rsi|macd|ema|levels?|setup|analysis|analy[sz]e|technical|chart|momentum|view on|"
                  r"how(?:'s| is| are)? .{0,20}(?:doing|looking|moving|performing)|what about|update on|status of|"
                  r"check)\b", re.I)
PRICE = re.compile(r"\b(?:price|rate|trading at|how much is|what(?:'s| is) .{0,12} at|quote)\b", re.I)
MARKET = re.compile(r"\b(?:market|markets|crypto|stock market|share market|dalal street)\b", re.I)
MARKET_Q = re.compile(r"\b(?:today|now|update|happening|news|overview|mood|sentiment|doing|look(?:ing)?|"
                      r"going on|condition|situation|crash|rally|why .{0,20}(?:up|down|falling|rising))\b", re.I)
PC = re.compile(r"\b(?:pc|computer|laptop|system|machine|windows)\b", re.I)
PC_Q = re.compile(r"\b(?:slow|lag(?:gy|ging)?|hang(?:ing)?|freez|hot|heat|health|healthy|ok|okay|fine|problem|"
                  r"issue|performance|stuck|crash|ram|memory|cpu)\b", re.I)
DISK_Q = re.compile(r"\b(?:storage|disk|drive|space)\b.*\b(?:full|left|low|free|remaining)\b|"
                    r"\b(?:full|low) (?:storage|disk|space)\b", re.I)
NOT_A_QUESTION = re.compile(r"^\s*(?:what is (?:a|an|the meaning of)|define|explain what|meaning of|"
                            r"tell me a (?:joke|story)|write|compose)\b", re.I)


def _asset(text):
    m = ASSET_RX.search(text)
    if m:
        a = m.group(1).lower()
        return _ALIAS.get(a, a)
    m = STOCK_RX.search(text)
    return m.group(1).lower() if m else None


def _tf(text):
    m = TF_RX.search(text)
    return f" on {m.group(1).lower()}" if m else ""


def plan(text):
    """Commands that fetch the data this question needs, or [] when it is ordinary conversation."""
    t = text.strip()
    if len(t) > 400 or NOT_A_QUESTION.match(t):
        return []
    asset, tf = _asset(t), _tf(t)
    if asset:
        if DECIDE.search(t) or PREDICT.search(t):
            return [f"forecast {asset}{tf}"]
        if PRICE.search(t) and not LOOK.search(t):
            # live ticker for crypto; other markets get the analysis, which includes the price
            return [f"price of {asset}"] if asset in CRYPTO else [f"analyze {asset}{tf}"]
        if LOOK.search(t) or re.search(r"\?\s*$", t):
            return [f"analyze {asset}{tf}"]
    if MARKET.search(t) and MARKET_Q.search(t):
        indian = re.search(r"\b(?:indian|india|nse|bse|share market|stock market|dalal|nifty|sensex)\b", t, re.I)
        crypto = re.search(r"\bcrypto\b", t, re.I)
        cmds = ["news"]
        if crypto or not indian:
            cmds.append("analyze btc")
        if indian or not crypto:
            cmds.append("analyze nifty")
        return cmds
    if DISK_Q.search(t):
        return ["free space"]
    if PC.search(t) and PC_Q.search(t):
        return ["system status", "running apps"]
    return []


# ------------------------------------------------------------ unprompted watch
WATCH_EVERY = 20 * 60          # one autonomous round every 20 minutes of being logged in
DEFAULT_WATCH = ["btc", "eth", "nifty", "sol", "bank nifty"]


def notable(asset, snap):
    """A short report when an analysis is worth the creator's attention, else ''. Judged from the
    numbers the analysis code computed (analyst.snapshot), never from the model."""
    if not snap or not snap.get("ok"):
        return ""
    reasons = []
    rsi, price = snap.get("rsi"), snap.get("price")
    if rsi is not None:
        if rsi >= 72:
            reasons.append(f"RSI {rsi:.0f}, overbought")
        elif rsi <= 28:
            reasons.append(f"RSI {rsi:.0f}, oversold")
    text = snap.get("text", "").lower()
    if "bullish cross" in text or "bearish cross" in text:
        reasons.append("MACD " + ("bullish" if "bullish cross" in text else "bearish") + " cross")
    sup, res = snap.get("support"), snap.get("resistance")
    if price and res and price > res:
        reasons.append(f"trading above resistance {res:,.4g}")
    elif price and sup and price < sup:
        reasons.append(f"broke below support {sup:,.4g}")
    elif price and res and abs(price / res - 1) < 0.006:
        reasons.append(f"testing resistance {res:,.4g}")
    elif price and sup and abs(price / sup - 1) < 0.006:
        reasons.append(f"testing support {sup:,.4g}")
    if not reasons:
        return ""
    trend = snap.get("trend", "")
    return (f"{asset.upper()} {snap.get('interval', '')}: " + "; ".join(reasons) +
            (f". Trend {trend.lower()}." if trend else ".") + f" Price {price:,.6g}.")


def pc_findings():
    """PC health problems worth reporting, measured with psutil."""
    out = []
    try:
        import psutil
        vm = psutil.virtual_memory()
        if vm.percent >= 90:
            top = max(((p.info["name"], p.info["memory_info"].rss if p.info["memory_info"] else 0)
                       for p in psutil.process_iter(["name", "memory_info"])), key=lambda x: x[1], default=("?", 0))
            out.append(f"Memory at {vm.percent:.0f}%. Largest user: {top[0]} ({top[1] / 2**30:.1f} GB).")
        for part in psutil.disk_partitions(all=False):
            if "cdrom" in (part.opts or "") or not part.fstype:
                continue
            try:
                du = psutil.disk_usage(part.mountpoint)
            except Exception:
                continue
            if du.total < 8 * 2**30 or part.mountpoint.startswith(("/opt", "/mnt", "/snap", "/boot")):
                continue                     # tiny or system/read-only volumes: not the creator's drives
            if du.percent >= 92:
                out.append(f"Drive {part.mountpoint} is {du.percent:.0f}% full ({du.free / 2**30:.1f} GB free).")
        if hasattr(psutil, "sensors_battery"):
            b = psutil.sensors_battery()
            if b and not b.power_plugged and b.percent <= 15:
                out.append(f"Battery at {b.percent:.0f}% and not charging.")
    except Exception:
        pass
    return out


def watchlist(prefs):
    """Markets the autonomous watch covers: the paper desk's watchlist if set, else the defaults."""
    wl = prefs.get("auto_watchlist")
    if isinstance(wl, list) and wl:
        return [str(a).lower() for a in wl][:10]
    return list(DEFAULT_WATCH)


def round_robin(prefs, n):
    wl = watchlist(prefs)
    return wl[n % len(wl)]


def stamp():
    return time.strftime("%H:%M")
