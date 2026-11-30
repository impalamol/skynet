"""Skynet learns: from conversations, from its own trade plans, and from world news against the markets.

What "learning" means here (measured, not imagined):
1. FACTS about the creator, extracted from chats by the local brain (his songs, work, goals, people,
   preferences). Repeats strengthen a fact. Encrypted with the login key (learned.enc) and recalled
   into the brain's context when relevant. "what have you learned about me" / "forget fact 3".
2. PLAN OUTCOMES. Every top trade plan is recorded with its features, then checked against what the
   price really did (entry touched? target or stop first?). A logistic model is refit on the outcomes,
   so plan confidence becomes a measured win probability instead of a fixed checklist. On first run
   it replays ~40 days of hourly candles to start with real history instead of an empty record.
3. WORLD PATTERNS. Headline topics (rate cut, war, inflation, crypto ETF, RBI...) are matched to how
   BTC, NIFTY, gold, USD/INR and EUR/USD moved over the next 4 and 24 hours, against each market's
   normal drift. A pattern is reported only with enough events and a t-statistic of at least 2.

The language model itself is not retrained (a 4B model cannot be fine-tuned continuously on this PC);
what grows every day is the record it learns from. Predictions are probabilities with sample sizes,
never certainties.
"""

import json
import math
import os
import re
import secrets
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "learning.json")       # market learning (not personal)
FACTS_FILE = os.path.join(HERE, "learned.enc")   # facts about the creator (encrypted)
HORIZON_BARS = 48            # a plan has 48 hourly bars to trigger and resolve
MIN_SAMPLES = 40             # learned confidence is used only with this many triggered outcomes
TOPICS = {
    "rate cut": r"rate cuts?|cuts? (?:interest )?rates|cut (?:interest )?rates|easing",
    "rate hike": r"rate hikes?|hikes? (?:interest )?rates|tightening",
    "fed": r"\bfed\b|federal reserve|fomc|powell",
    "rbi": r"\brbi\b|reserve bank of india|repo rate",
    "inflation": r"\bcpi\b|inflation|prices rise",
    "jobs data": r"jobs report|payrolls|unemployment|jobless",
    "gdp/recession": r"\bgdp\b|recession|slowdown",
    "war/conflict": r"\bwar\b|missile|attack|invasion|conflict|airstrike|military",
    "ceasefire/peace": r"ceasefire|truce|peace (?:talks|deal)",
    "tariffs/sanctions": r"tariff|sanction|trade war|embargo",
    "oil": r"\bopec\b|crude|oil price|brent",
    "sell-off": r"crash|plunge|tumble|sell-?off|meltdown|panic|slump|rout",
    "rally/record": r"surge|soar|rall(?:y|ies)|record high|all-time high",
    "crypto etf": r"\betf\b.*(?:bitcoin|crypto|ether)|(?:bitcoin|crypto|ether).*\betf\b",
    "hack/exploit": r"hack|exploit|breach",
    "regulation": r"\bsebi\b|\bsec\b|regulat|crackdown|\bban(?:s|ned)?\b",
    "election": r"election|exit poll|poll result",
    "fii flows": r"\bfii\b|\bfpi\b|foreign investors|outflows?|inflows?",
    "dollar/rupee": r"rupee|dollar index|\bdxy\b|greenback",
    "budget/tax": r"budget|fiscal deficit|\btax(?:es)?\b",
    "earnings": r"earnings|quarterly results|q[1-4] results|guidance",
}
BASKET = ["btc", "nifty", "gold", "usdinr", "eurusd"]
FEATURES = ["bias", "with_trend", "against_trend", "macd_agrees", "rsi_ok", "rsi_stretched", "reward_r",
            "dist_atr", "long", "crypto", "india", "forex", "global"]


def _words(text):
    return {w for w in re.findall(r"\w+", text.lower()) if len(w) > 2}


# ---------------------------------------------------------------- 1. facts about the creator
class Facts:
    def __init__(self):
        self.key = None
        self.items = []          # {"text", "kind", "ts", "seen"}
        self.loaded_for = None

    def _load(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.items = []
        if os.path.exists(FACTS_FILE):
            with open(FACTS_FILE, "rb") as f:
                blob = f.read()
            try:
                self.items = json.loads(AESGCM(self.key).decrypt(blob[:12], blob[12:], b"skynet-facts"))
            except Exception:
                self.items = []          # written under another key: keep the file, start empty in memory
        self.loaded_for = self.key

    def ensure(self):
        if self.key is not None and self.loaded_for is not self.key:
            self._load()
        return self.key is not None

    def save(self):
        if self.key is None:
            return
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = secrets.token_bytes(12)
        blob = nonce + AESGCM(self.key).encrypt(nonce, json.dumps(self.items, ensure_ascii=False).encode(),
                                                b"skynet-facts")
        with open(FACTS_FILE + ".tmp", "wb") as f:
            f.write(blob)
        os.replace(FACTS_FILE + ".tmp", FACTS_FILE)

    def add(self, facts):
        """Merge new facts: a near-duplicate strengthens (and updates) the existing one."""
        if not self.ensure():
            return 0
        added = 0
        for f in facts:
            text = " ".join(str(f.get("fact", "")).split())[:240]
            if len(text) < 8:
                continue
            w = _words(text)
            twin = next((it for it in self.items
                         if len(w & _words(it["text"])) / max(1, len(w | _words(it["text"]))) >= 0.55), None)
            if twin:
                twin.update({"text": text, "ts": time.time(), "seen": twin["seen"] + 1})
            else:
                kind = re.split(r"[|/, ]", str(f.get("kind", "fact")).strip())[0][:20] or "fact"
                self.items.append({"text": text, "kind": kind, "ts": time.time(), "seen": 1})
                added += 1
        self.items = sorted(self.items, key=lambda it: (-it["seen"], -it["ts"]))[:400]
        self.save()
        return added

    def recall(self, query, k=6):
        """The facts most relevant to this message, plus the strongest ones."""
        if not self.ensure() or not self.items:
            return ""
        q = _words(query)
        scored = sorted(self.items, key=lambda it: (-len(q & _words(it["text"])), -it["seen"], -it["ts"]))
        chosen = [it for it in scored[:k] if q & _words(it["text"])]
        for it in sorted(self.items, key=lambda it: (-it["seen"], -it["ts"]))[:4]:
            if it not in chosen:
                chosen.append(it)
        return "\n".join(f"- {it['text']}" for it in chosen[:k + 2])

    def listing(self, n=15):
        if not self.ensure():
            return "Log in first."
        if not self.items:
            return "Nothing learned about you yet. I learn from our conversations as we talk."
        lines = [f"WHAT I HAVE LEARNED ABOUT YOU ({len(self.items)} facts, strongest first):"]
        lines += [f"{i}. {it['text']}" + (f"  (heard {it['seen']}x)" if it["seen"] > 1 else "")
                  for i, it in enumerate(self.items[:n], 1)]
        lines.append("Say 'forget fact' and a number to remove one.")
        return "\n".join(lines)

    def forget(self, n):
        if not self.ensure() or not 1 <= n <= len(self.items):
            return "No fact with that number."
        gone = self.items.pop(n - 1)
        self.save()
        return f"Forgotten: {gone['text']}"


EXTRACT_PROMPT = """You maintain long-term memory for Skynet, the personal AI of its creator, Amol.
From the conversation below, list DURABLE facts worth remembering about Amol: his life, work, songs and
projects, goals, plans, decisions, preferences, habits, people in his life, places, routines.
Skip greetings, questions, small talk, temporary moods, anything about Skynet itself, and anything already
obvious. Write each fact as one short third-person sentence starting with "Amol". At most 5 facts.
Reply with JSON only: {"facts": [{"fact": "...", "kind": "work|music|goal|preference|person|life|plan"}]}
or {"facts": []} when there is nothing durable."""


_FILLER = {"amol", "his", "him", "the", "and", "for", "with", "that", "this", "has", "have", "are", "was", "who",
           "writes", "likes", "wants", "plans", "usually", "typically", "prefers", "works", "about"}


def extract_facts(brain, transcript, said=None):
    """Facts from the conversation. With `said` (Amol's own words), a fact must share at least two
    real words with them, so nothing Skynet read out (news, reports) becomes a fact about Amol."""
    try:
        out = brain._json(EXTRACT_PROMPT, transcript[-4000:], max_tokens=400)
    except Exception:
        return []
    facts = out.get("facts", []) if isinstance(out, dict) else []
    facts = [f for f in facts if isinstance(f, dict) and str(f.get("fact", "")).lower().startswith(("amol", "he "))]
    if said is not None:
        mine = _words(said)
        facts = [f for f in facts if len((_words(str(f["fact"])) - _FILLER) & mine) >= 2]
    return facts


# ---------------------------------------------------------------- 2 + 3. market learning
def features(snap, plan, dist_atr):
    side = plan["side"]
    rsi, hist = snap.get("rsi") or 50, snap.get("macd_hist") or 0
    trend_side = "LONG" if snap["trend"] == "UPTREND" else "SHORT" if snap["trend"] == "DOWNTREND" else None
    kind = snap.get("kind", "")
    return {"bias": 1.0, "with_trend": float(trend_side == side), "against_trend": float(bool(trend_side) and trend_side != side),
            "macd_agrees": float((side == "LONG" and hist > 0) or (side == "SHORT" and hist < 0)),
            "rsi_ok": float((side == "LONG" and 40 <= rsi <= 65) or (side == "SHORT" and 35 <= rsi <= 60)),
            "rsi_stretched": float((side == "LONG" and rsi >= 70) or (side == "SHORT" and rsi <= 30)),
            "reward_r": min(plan["r"], 4.0) / 4.0, "dist_atr": min(dist_atr, 3.0) / 3.0,
            "long": float(side == "LONG"), "crypto": float(kind == "crypto"), "india": float(kind == "india"),
            "forex": float(kind == "forex"), "global": float(kind == "global")}


def outcome(plan, later):
    """Walk the candles after a plan. Returns (status, r): untriggered / win / loss / expired."""
    side, entry, stop, target = plan["side"], plan["entry"], plan["stop"], plan["target"]
    risk = abs(entry - stop) or 1e-9
    triggered = False
    for c in later:
        if not triggered:
            if (side == "LONG" and c["low"] <= entry) or (side == "SHORT" and c["high"] >= entry):
                triggered = True
            else:
                continue
        hit_stop = c["low"] <= stop if side == "LONG" else c["high"] >= stop
        hit_target = c["high"] >= target if side == "LONG" else c["low"] <= target
        if hit_stop:                      # both in one candle: assume the stop came first (conservative)
            return "loss", -1.0
        if hit_target:
            return "win", abs(target - entry) / risk
    if not triggered:
        return "untriggered", 0.0
    last = later[-1]["close"] if later else entry
    return "expired", ((last - entry) if side == "LONG" else (entry - last)) / risk


def _fit(X, y, l2=0.5, iters=400, lr=0.5):
    import numpy as np
    X, y = np.asarray(X, float), np.asarray(y, float)
    w = np.zeros(X.shape[1])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        grad = X.T @ (p - y) / len(y) + l2 * np.r_[0, w[1:]] / len(y)
        w -= lr * grad
    return w


def _logloss(X, y, w):
    import numpy as np
    p = np.clip(1 / (1 + np.exp(-np.asarray(X, float) @ w)), 1e-6, 1 - 1e-6)
    y = np.asarray(y, float)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


class Book:
    """Plans, outcomes, the learned model, headline events and the patterns found."""

    def __init__(self):
        self.lock = threading.Lock()
        self.state = {"plans": [], "events": [], "model": None, "patterns": [], "baseline": {},
                      "backfilled": 0, "updated": 0}
        try:
            with open(FILE, encoding="utf-8") as f:
                self.state.update(json.load(f))
        except Exception:
            pass
        self.running = False
        self.busy = ""

    def save(self):
        with self.lock:
            data = json.dumps(self.state)
        with open(FILE + ".tmp", "w", encoding="utf-8") as f:
            f.write(data)
        os.replace(FILE + ".tmp", FILE)

    # ------------------------------------------------------------ plans
    def record(self, plan):
        """A live top plan (from tradeplans): kept for checking later. Same market+side: once per 4 h."""
        with self.lock:
            recent = [p for p in self.state["plans"][-300:] if p["name"] == plan["name"] and p["side"] == plan["side"]
                      and plan["ts"] - p["ts"] < 4 * 3600]
            if recent:
                return
            self.state["plans"].append({k: plan[k] for k in ("name", "side", "entry", "stop", "target", "r", "ts",
                                                             "features", "interval")} |
                                       {"status": "pending", "result_r": None, "source": "live"})
            self.state["plans"] = self.state["plans"][-6000:]

    def predict(self, feats):
        m = self.state.get("model")
        if not m or m["n"] < MIN_SAMPLES or not m.get("useful"):
            return None
        z = sum(m["w"][i] * feats.get(f, 0.0) for i, f in enumerate(FEATURES))
        return 1 / (1 + math.exp(-z))

    def backfill(self, names, progress=lambda m: None):
        """Replay ~40 days of hourly candles: the plans Skynet would have made, and how they ended."""
        import analyst
        import marketdata
        out = []
        for name in names:
            try:
                market, cs, q, kind, note = marketdata.get(name, "1h")
            except Exception:
                continue
            progress(f"replaying {name}")
            for t in range(260, len(cs) - HORIZON_BARS, 6):
                try:
                    snap = analyst.snapshot(name, "1h", candles=(market, cs[:t], q, kind, note))
                except Exception:
                    continue
                if not snap.get("ok") or not snap["atr"]:
                    continue
                for plan in snap["plans"]:
                    if plan["r"] < 1.0:
                        continue
                    dist = abs(snap["price"] - plan["entry"]) / snap["atr"]
                    status, r = outcome(plan, cs[t:t + HORIZON_BARS])
                    out.append({"name": name, "side": plan["side"], "entry": plan["entry"], "stop": plan["stop"],
                                "target": plan["target"], "r": plan["r"], "ts": cs[t - 1]["time"] / 1000,
                                "interval": "1h", "features": features(snap, plan, dist), "status": status,
                                "result_r": r, "source": "history"})
        with self.lock:
            self.state["plans"] = [p for p in self.state["plans"] if p.get("source") != "history"] + out
            self.state["backfilled"] = time.time()
        return len(out)

    def resolve_plans(self):
        import marketdata
        cache = {}
        now = time.time()
        for p in self.state["plans"]:
            if p["status"] != "pending" or now - p["ts"] < 3600:
                continue
            if p["name"] not in cache:
                try:
                    cache[p["name"]] = marketdata.get(p["name"], "1h")[1]
                except Exception:
                    cache[p["name"]] = []
            later = [c for c in cache[p["name"]] if c["time"] / 1000 > p["ts"]][:HORIZON_BARS]
            if len(later) >= HORIZON_BARS or now - p["ts"] > 7 * 86400:
                p["status"], p["result_r"] = outcome(p, later)
            elif later:                         # can already be decided before the horizon
                status, r = outcome(p, later)
                if status in ("win", "loss"):
                    p["status"], p["result_r"] = status, r

    def refit(self):
        done = [p for p in self.state["plans"] if p["status"] in ("win", "loss", "expired")]
        if len(done) < 20:
            self.state["model"] = {"n": len(done), "useful": False}
            return
        done.sort(key=lambda p: p["ts"])
        X = [[p["features"].get(f, 0.0) for f in FEATURES] for p in done]
        y = [1.0 if p["result_r"] > 0 else 0.0 for p in done]
        cut = int(len(done) * 0.8)              # test on the newest 20%, never seen in training
        w = _fit(X[:cut], y[:cut])
        base = sum(y[:cut]) / max(1, cut)
        import numpy as np
        base_w = np.zeros(len(FEATURES))
        base_w[0] = math.log(max(1e-6, base) / max(1e-6, 1 - base))
        test_model, test_base = _logloss(X[cut:], y[cut:], w), _logloss(X[cut:], y[cut:], base_w)
        w_all = _fit(X, y)
        self.state["model"] = {"w": [float(v) for v in w_all], "n": len(done), "win_rate": sum(y) / len(y),
                               "avg_r": sum(p["result_r"] for p in done) / len(done),
                               "test_logloss": test_model, "base_logloss": test_base,
                               "useful": test_model < test_base, "fitted": time.time()}

    # ------------------------------------------------------------ world patterns
    def record_events(self, items):
        """Headlines (dicts with title, time, impact): one event per topic per 6 hours."""
        with self.lock:
            last = {}
            for e in self.state["events"]:
                for tp in e["topics"]:
                    last[tp] = max(last.get(tp, 0), e["ts"])
            seen = {e["title"] for e in self.state["events"][-3000:]}
            for it in sorted(items, key=lambda it: it.get("time", 0)):
                title = it.get("title", "")
                if title in seen or it.get("impact", 0) < 3:
                    continue
                topics = [tp for tp, rx in TOPICS.items() if re.search(rx, title.lower())]
                topics = [tp for tp in topics if it["time"] - last.get(tp, 0) >= 6 * 3600]
                if not topics:
                    continue
                for tp in topics:
                    last[tp] = it["time"]
                self.state["events"].append({"ts": it["time"], "title": title[:140], "topics": topics,
                                             "impact": it.get("impact", 0), "moves": None})
                seen.add(title)
            self.state["events"] = self.state["events"][-5000:]

    def resolve_events(self):
        import marketdata
        due = [e for e in self.state["events"] if e["moves"] is None and time.time() - e["ts"] > 26 * 3600]
        if not due and self.state["baseline"]:
            return
        series = {}
        for m in BASKET:
            try:
                series[m] = marketdata.get(m, "1h")[1]
            except Exception:
                series[m] = []
        base = {}
        for m, cs in series.items():                    # normal 4 h / 24 h drift of each market
            closes = [c["close"] for c in cs]
            for h in (4, 24):
                rets = [(closes[i + h] / closes[i] - 1) * 100 for i in range(0, len(closes) - h, 2)]
                if len(rets) > 30:
                    mu = sum(rets) / len(rets)
                    sd = (sum((r - mu) ** 2 for r in rets) / (len(rets) - 1)) ** 0.5
                    base[f"{m}:{h}"] = (mu, sd)
        self.state["baseline"] = base
        for e in due:
            moves = {}
            for m, cs in series.items():
                idx = next((i for i, c in enumerate(cs) if c["time"] / 1000 >= e["ts"]), None)
                if idx is None or idx + 24 >= len(cs):
                    continue
                p0 = cs[idx]["close"]
                moves[m] = [(cs[idx + 4]["close"] / p0 - 1) * 100, (cs[idx + 24]["close"] / p0 - 1) * 100]
            e["moves"] = moves if moves else {}

    def find_patterns(self):
        stats = {}
        for e in self.state["events"]:
            for tp in e["topics"]:
                for m, (r4, r24) in (e["moves"] or {}).items():
                    for h, r in ((4, r4), (24, r24)):
                        stats.setdefault((tp, m, h), []).append(r)
        found = []
        for (tp, m, h), rets in stats.items():
            mu_sd = self.state["baseline"].get(f"{m}:{h}")
            if len(rets) < 8 or not mu_sd or not mu_sd[1]:
                continue
            mean = sum(rets) / len(rets)
            t = (mean - mu_sd[0]) / (mu_sd[1] / math.sqrt(len(rets)))
            up = sum(1 for r in rets if r > 0) / len(rets)
            if abs(t) >= 2:
                found.append({"topic": tp, "market": m, "hours": h, "n": len(rets), "mean": mean, "up": up, "t": t})
        found.sort(key=lambda f: -abs(f["t"]))
        self.state["patterns"] = found[:40]

    # ------------------------------------------------------------ the loop
    def cycle(self, names, news_items):
        try:
            if time.time() - self.state.get("backfilled", 0) > 7 * 86400:
                self.busy = "replaying market history"
                self.backfill(names, progress=lambda m: setattr(self, "busy", m))
            self.busy = "checking plan outcomes"
            self.resolve_plans()
            self.refit()
            self.busy = "matching headlines to market moves"
            self.record_events(news_items)
            self.resolve_events()
            self.find_patterns()
            self.state["updated"] = time.time()
            self.save()
        finally:
            self.busy = ""

    def start(self, names_fn, news_fn, minutes=10):
        if self.running:
            return
        self.running = True

        def loop():
            time.sleep(45)
            while self.running:
                try:
                    self.cycle(names_fn(), news_fn())
                except Exception:
                    pass
                for _ in range(minutes * 60):
                    if not self.running:
                        return
                    time.sleep(1)
        threading.Thread(target=loop, daemon=True).start()

    # ------------------------------------------------------------ reports
    def summary(self):
        m = self.state.get("model") or {}
        resolved = sum(1 for p in self.state["plans"] if p["status"] != "pending")
        return {"plans": len(self.state["plans"]), "resolved": resolved, "patterns": len(self.state["patterns"]),
                "events": len(self.state["events"]), "model_n": m.get("n", 0), "useful": m.get("useful", False)}

    def report(self):
        m = self.state.get("model") or {}
        plans = self.state["plans"]
        live = [p for p in plans if p.get("source") == "live"]
        trig = [p for p in plans if p["status"] in ("win", "loss", "expired")]
        lines = ["LEARNING REPORT"]
        if self.busy:
            lines.append(f"Working now: {self.busy}.")
        lines.append(f"Trade plans studied: {len(plans)} ({len(live)} live, {len(plans) - len(live)} replayed from "
                     f"history). Triggered and finished: {len(trig)}.")
        if m.get("n", 0) >= 20 and "win_rate" in m:
            lines.append(f"Measured: {m['win_rate'] * 100:.0f}% of triggered plans won, average {m['avg_r']:+.2f}R per plan.")
            lines.append(("The learned model predicts outcomes better than the plain average on unseen recent data, so "
                          "dashboard confidence now uses it." if m.get("useful") else
                          "The learned model does not yet beat the plain average on unseen data, so I do not trust it "
                          "for confidence yet. That is the honest result, not a failure of effort."))
            wins = sorted(zip(FEATURES[1:], m.get("w", [0] * len(FEATURES))[1:]), key=lambda kv: -abs(kv[1]))[:3]
            if m.get("useful"):
                lines.append("Strongest signals: " + ", ".join(f"{k.replace('_', ' ')} ({'helps' if v > 0 else 'hurts'})"
                                                             for k, v in wins) + ".")
        else:
            lines.append("Not enough finished plans to measure yet.")
        ev = self.state["events"]
        lines.append(f"Headline events tracked: {len(ev)} ({sum(1 for e in ev if e['moves'] is not None)} with market "
                     f"moves measured).")
        pats = self.state["patterns"]
        if pats:
            lines.append("Patterns found (t >= 2, at least 8 events):")
            for p in pats[:6]:
                lines.append(f"- After '{p['topic']}' headlines, {p['market'].upper()} moved {p['mean']:+.2f}% on average "
                             f"over {p['hours']} h (up {p['up'] * 100:.0f}% of {p['n']} times).")
        else:
            lines.append("No statistically meaningful news pattern yet. They need weeks of headlines; the record grows "
                         "every 10 minutes while I run.")
        return "\n".join(lines)

    def outlook(self, news_items):
        """What may come next: today's headline topics against learned patterns, plus learned plan odds."""
        now = time.time()
        today = {}
        for it in news_items:
            if now - it.get("time", 0) < 24 * 3600 and it.get("impact", 0) >= 3:
                for tp, rx in TOPICS.items():
                    if re.search(rx, it.get("title", "").lower()):
                        today[tp] = today.get(tp, 0) + 1
        lines = ["OUTLOOK (probabilities from my measured record, not certainties)"]
        if today:
            top = sorted(today.items(), key=lambda kv: -kv[1])[:5]
            lines.append("Today's dominant headline topics: " + ", ".join(f"{k} ({v})" for k, v in top) + ".")
            hits = [p for p in self.state["patterns"] if p["topic"] in today]
            for p in hits[:5]:
                lines.append(f"- Historically after '{p['topic']}', {p['market'].upper()} averaged {p['mean']:+.2f}% "
                             f"in {p['hours']} h (up {p['up'] * 100:.0f}% of {p['n']} cases).")
            if not hits:
                lines.append("None of today's topics has a measured pattern yet, so I make no news-based call.")
        else:
            lines.append("No high-impact headlines in the last 24 hours.")
        m = self.state.get("model") or {}
        if m.get("useful"):
            lines.append(f"Trade plans: the learned model is active ({m['n']} outcomes); see the dashboard WIN % on "
                         f"each plan.")
        lines.append("Markets are mostly noise in the short run. Treat this as context, not a forecast to bet on.")
        return "\n".join(lines)


facts = Facts()
book = Book()
