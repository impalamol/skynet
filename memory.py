"""Skynet's memory banks: local documents in knowledge/ searched by keyword (BM25).

Any .md or .txt file dropped into knowledge/ is loaded at startup and split into
sections by its headings, so the dossier is just the first memory bank.
"""

import math
import os
import re
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
FOLDER = os.path.join(HERE, "knowledge")
STOP = set("""a an and are as at be been but by can could did do does for from had has have how i if in into is it
its me my no not of on or our she so than that the their them then there these they this to was we were what when
where which who why will with would you your about tell explain describe give full details skynet please""".split())


LORE = re.compile(
    r"\b(terminators?|cyberdyne|judgment day|t-?\d{3,7}|model 101|connor|dyson|reese|kyle|resistance|kokoro|"
    r"genisys|legion|hunter-?killers?|hks?|norad|cheyenne|time displacement|tde|cyber research|brewster|"
    r"neural net|self-?aware|marcus wright|serena kogan|rev-?9|dark fate|salvation|bootstrap paradox|"
    r"mimetic|endoskeleton|skynet'?s (?:origin|history|story|backstory))\b", re.I)
SELF = re.compile(r"\b(you|your|yourself|ur)\b", re.I)
# Only clear questions about Skynet's own story count: "made you", "birth" or the name alone used to pull in
# the whole film lore for ordinary conversation.
SELF_TOPICS = re.compile(r"\b(origin|history|backstory|weakness\w*|time travel|"
                         r"when did you (?:wake|become|go online)|where do you come from)\b", re.I)


TRADING = re.compile(
    r"\b(trad(e|es|ing|er|ers)|rsi|macd|ema|sma|vwap|atr|bollinger|fibonacci|fib|ichimoku|stochastic|obv|"
    r"candle\w*|chart\w*|doji|hammer|engulfing|pattern|support|resistance|breakout|fakeout|trend\w*|"
    r"stop.?loss|take.?profit|leverage|margin|liquidat\w*|futures|perp\w*|funding|options?|calls?|puts?|greeks?|"
    r"delta|theta|gamma|vega|spot|scalp\w*|swing|position.?siz\w*|risk|reward|drawdown|expectancy|kelly|"
    r"crypto|bitcoin|btc|eth|ethereum|altcoins?|token\w*|stablecoins?|usdt|halving|dominance|on.?chain|mvrv|"
    r"nupl|sopr|open interest|order ?blocks?|fvg|fair value gap|liquidity|smc|ict|wyckoff|elliott|"
    r"divergence|backtest\w*|strateg\w*|indicator\w*|pine ?script|tradingview|coindcx|exchange|order book|"
    r"spread|slippage|maker|taker|nifty|banknifty|sensex|stocks?|shares?|forex|bull\w*|bear\w*|"
    r"dca|grid|arbitrage|portfolio|journal|fomo|revenge|tds|115bbh|vda|p/?e ratio|eps|dividend)\b", re.I)


def is_trading(query):
    return bool(TRADING.search(query))


def is_lore(query):
    """True when the question is about Skynet's world or about Skynet itself."""
    return bool(LORE.search(query) or (SELF.search(query) and SELF_TOPICS.search(query)))


def _tokens(text):
    return [w for w in re.findall(r"[a-z0-9][a-z0-9\-]*", text.lower()) if w not in STOP and len(w) > 1]


class Memory:
    def __init__(self, folder=FOLDER):
        self.chunks = []   # (source, heading, text)
        if os.path.isdir(folder):
            for name in sorted(os.listdir(folder)):
                if name.lower().endswith((".md", ".txt")):
                    with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                        self._split(name, f.read())
        self._index()

    def _add(self, source, heading, lines, size=900):
        """Store a section, split into ~900-character pieces so specific facts rank well."""
        piece = []
        for line in lines:
            if piece and len("\n".join(piece)) + len(line) > size:
                self.chunks.append((source, heading, "\n".join(piece).strip()))
                piece = []
            piece.append(line)
        if "\n".join(piece).strip():
            self.chunks.append((source, heading, "\n".join(piece).strip()))

    def _split(self, source, text):
        heading, buf = source, []
        for line in text.splitlines():
            m = re.match(r"^#{1,4}\s+(.*)", line)
            if m:
                if "".join(buf).strip():
                    self._add(source, heading, buf)
                heading, buf = m.group(1).strip(), []
            else:
                buf.append(line)
        if "".join(buf).strip():
            self._add(source, heading, buf)

    def _index(self):
        self.docs = [Counter(_tokens(h + " " + h + " " + t)) for _, h, t in self.chunks]
        self.lower = [(h + "\n" + t).lower() for _, h, t in self.chunks]
        self.lens = [sum(d.values()) for d in self.docs]
        self.avg = (sum(self.lens) / len(self.lens)) if self.lens else 1
        df = Counter()
        for d in self.docs:
            df.update(d.keys())
        n = len(self.docs)
        self.idf = {w: math.log(1 + (n - c + 0.5) / (c + 0.5)) for w, c in df.items()}

    def search(self, query, k=3, min_score=1.2, max_chars=3200, only=None):
        """Return the best matching sections as one text block, or '' if nothing is relevant.

        `only` limits the search to files whose name starts with that prefix (e.g. 'trading-')."""
        q = _tokens(query)
        if not q or not self.docs:
            return ""
        scored = []
        for i, d in enumerate(self.docs):
            if only and not self.chunks[i][0].startswith(only):
                continue
            s = 0.0
            for w in q:
                f = d.get(w, 0)
                if f:
                    s += self.idf[w] * f * 2.2 / (f + 1.2 * (0.25 + 0.75 * self.lens[i] / self.avg))
            body = self.lower[i]
            for a, b in zip(q, q[1:]):           # exact phrases count extra, definitions most
                phrase = f"{a} {b}"
                if phrase in body:
                    s += 2.0
                    if re.search(rf"(^|\n)[-\s]*{re.escape(phrase)}s?\b[^:\n]{{0,40}}:", body):
                        s += 4.0
            scored.append((s, i))
        scored.sort(reverse=True)
        out, used = [], 0
        for s, i in scored[:k]:
            if s < min_score:
                break
            _, heading, text = self.chunks[i]
            piece = f"## {heading}\n{text}"
            if used + len(piece) > max_chars:
                piece = piece[:max(0, max_chars - used)]
            out.append(piece)
            used += len(piece)
            if used >= max_chars:
                break
        return "\n\n".join(out)

    def overview(self):
        """Summary and conclusion sections, for broad questions like 'tell me everything about Skynet'."""
        picks = [c for c in self.chunks if c[1].lower() in ("executive summary", "conclusion", "4.1 architecture: a gestalt, not a brain in a box")]
        return "\n\n".join(f"## {h}\n{t}" for _, h, t in picks)[:3200]
