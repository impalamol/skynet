"""Skynet's news watch: global market news, scanned in the background, no keys.

Every 10 minutes it reads free RSS feeds (Google News searches, Economic Times
Markets, MarketWatch, Moneycontrol), removes duplicates, and scores each headline
by code for market impact and for which markets it touches. High-impact headlines
raise an alert. Recent headlines feed the analyst, the swarm council and briefings.
"""

import email.utils
import json
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "news-log.jsonl")
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
INTERVAL_SECONDS = 600
ALERT_SCORE = 7

GOOGLE_TOPICS = [
    "stock market", "Sensex OR Nifty OR RBI", "forex OR rupee OR dollar index", "Federal Reserve OR inflation OR CPI",
    "crude oil OR OPEC OR gold price", "bitcoin OR crypto market", "war OR sanctions OR tariffs economy",
    "recession OR GDP OR jobs report", "SEBI OR NSE OR budget India markets", "China economy OR ECB OR Bank of Japan",
]
FEEDS = [("Economic Times", "https://economictimes.indiatimes.com/markets/rssfeeds/1977021501.cms"),
         ("MarketWatch", "https://feeds.content.dowjones.io/public/rss/mw_topstories"),
         ("Moneycontrol", "https://www.moneycontrol.com/rss/marketreports.xml")]

# (pattern, impact points) - central banks, macro data, shocks
IMPACT = [
    (r"\bfed\b|federal reserve|fomc|powell", 4), (r"\brbi\b|reserve bank|repo rate", 4), (r"\becb\b|bank of japan|\bboj\b|bank of england", 3),
    (r"rate (hike|cut)|hikes rates|cuts rates|interest rate", 4), (r"\bcpi\b|inflation", 3), (r"\bgdp\b|recession", 3),
    (r"jobs report|payrolls|unemployment", 3), (r"\bwar\b|missile|attack|invasion|ceasefire|conflict", 4),
    (r"sanction|tariff|trade war|embargo", 4), (r"crash|plunge|tumble|sell-?off|meltdown|panic|slump", 3),
    (r"surge|soar|rall(y|ies)|record high|all-time high", 2), (r"\bopec\b|crude|oil price", 3),
    (r"default|bankrupt|collapse|insolven", 4), (r"budget|fiscal deficit|tax", 2), (r"election|poll result", 3),
    (r"\bsebi\b|\bsec\b|regulat|ban(s|ned)?\b", 2), (r"\betf\b", 2), (r"hack|exploit|breach", 3),
    (r"earnings|results|profit|guidance", 1), (r"\bfii\b|\bfpi\b|foreign investors|outflow|inflow", 2),
    (r"rupee|dollar index|\bdxy\b|yen|yuan|euro", 2), (r"gold", 1), (r"emergency|halt|circuit", 3),
]
MARKETS = {
    "india": r"sensex|nifty|\bnse\b|\bbse\b|\brbi\b|sebi|india|rupee|\bfii\b|\bfpi\b|reliance|tata|infosys|hdfc|adani",
    "forex": r"forex|rupee|dollar|\bdxy\b|euro|yen|yuan|pound|sterling|currency|\bfed\b|\becb\b|\bboj\b|rate (hike|cut)",
    "crypto": r"bitcoin|\bbtc\b|ether|crypto|blockchain|stablecoin|binance|coindcx|token",
    "us": r"wall street|s&p|nasdaq|dow|\bfed\b|treasury|us economy|u\.s\.",
    "commodities": r"crude|oil|opec|gold|silver|copper|natural gas|commodit",
}


def _fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15) as r:
        return r.read()


def _parse(raw, source):
    items = []
    for it in ET.fromstring(raw).iter("item"):
        title = (it.findtext("title") or "").strip()
        if not title:
            continue
        src = it.findtext("source") or source
        if " - " in title and source == "Google News":
            title, src = title.rsplit(" - ", 1)[0], title.rsplit(" - ", 1)[1]
        try:
            ts = email.utils.parsedate_to_datetime(it.findtext("pubDate")).timestamp()
        except Exception:
            ts = time.time()
        items.append({"title": title, "source": src.strip(), "link": it.findtext("link") or "", "time": ts})
    return items


def score(title):
    t = title.lower()
    impact = sum(points for rx, points in IMPACT if re.search(rx, t))
    tags = [m for m, rx in MARKETS.items() if re.search(rx, t)]
    return impact, tags


class NewsWatch:
    def __init__(self, on_alert=None):
        self.items = {}            # normalized title -> item
        self.on_alert = on_alert
        self.last_scan = 0.0
        self.running = False
        self._lock = threading.Lock()

    def start(self):
        if not self.running:
            self.running = True
            threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        first = True
        while self.running:
            try:
                self.scan(alert=not first)   # the first scan fills the list without a burst of alerts
            except Exception:
                pass
            first = False
            for _ in range(INTERVAL_SECONDS):
                if not self.running:
                    return
                time.sleep(1)

    def scan(self, alert=True):
        fresh = []
        sources = [("Google News", "https://news.google.com/rss/search?q=" + urllib.parse.quote(f"{q} when:1d")
                    + "&hl=en-IN&gl=IN&ceid=IN:en") for q in GOOGLE_TOPICS] + FEEDS
        for name, url in sources:
            try:
                for item in _parse(_fetch(url), name):
                    key = re.sub(r"\W+", " ", item["title"].lower()).strip()[:90]
                    if key in self.items or time.time() - item["time"] > 2 * 86400:
                        continue
                    item["impact"], item["tags"] = score(item["title"])
                    with self._lock:
                        self.items[key] = item
                    fresh.append(item)
            except Exception:
                continue
        self.last_scan = time.time()
        with self._lock:   # keep the newest 600
            if len(self.items) > 600:
                for k, _ in sorted(self.items.items(), key=lambda kv: kv[1]["time"])[:len(self.items) - 600]:
                    del self.items[k]
        if fresh:
            try:
                with open(LOG, "a", encoding="utf-8") as f:
                    for it in fresh:
                        f.write(json.dumps(it, ensure_ascii=False) + "\n")
            except OSError:
                pass
        if alert and self.on_alert:
            for it in sorted(fresh, key=lambda x: -x["impact"]):
                if it["impact"] >= ALERT_SCORE and time.time() - it["time"] < 3 * 3600:
                    self.on_alert(it)
        return fresh

    def top(self, market=None, hours=24, n=12):
        """Highest-impact recent headlines, optionally for one market (india, forex, crypto, us, commodities)."""
        cutoff = time.time() - hours * 3600
        with self._lock:
            pool = [it for it in self.items.values() if it["time"] >= cutoff and (not market or market in it["tags"])]
        pool.sort(key=lambda it: (it["impact"], it["time"]), reverse=True)
        return pool[:n]

    def briefing(self, market=None, hours=24, n=12):
        items = self.top(market, hours, n)
        if not items:
            return "No headlines collected yet. The first scan takes about a minute after startup."
        age = lambda ts: f"{int((time.time() - ts) / 3600)}h ago" if time.time() - ts >= 3600 else "under 1h ago"
        lines = [f"NEWS WATCH ({market or 'all markets'}, last {hours}h, top {len(items)} by impact). "
                 f"Last scan {int((time.time() - self.last_scan) / 60)} min ago."]
        for it in items:
            lines.append(f"- [impact {it['impact']}] [{', '.join(it['tags']) or 'general'}] {it['title']} "
                         f"({it['source']}, {age(it['time'])})")
        return "\n".join(lines)


watch = NewsWatch()
