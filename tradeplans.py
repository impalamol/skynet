"""Top trade plans for the dashboard: every watchlist market, both directions, ranked continuously.

- Every 10 minutes (in the background) each watchlist market is analysed on the 1h chart with
  analyst.snapshot, which computes a LONG and a SHORT plan from real candles (entry near the
  nearest support / resistance, stop 1 ATR beyond it, target the opposite level).
- Each plan gets a CONFIDENCE score from a fixed rule checklist (trend alignment, reward-to-risk,
  RSI, MACD momentum, distance from entry). It is a checklist score, not a win probability.
- The five best plans are shown on the dashboard. READY means price is at the entry now (the paper
  desk's own entry rules would accept it); WAIT means price has not reached the entry yet.
- Plans are information, not orders. Nothing is bought or sold.
"""

import threading
import time

import analyst
import paper

INTERVAL = "1h"
REFRESH_MINUTES = 10
TOP = 5
MIN_R = 1.0


def confidence(snap, plan):
    """0-95 checklist score for one plan, with the reasons that built it."""
    side, price, a = plan["side"], snap["price"], snap["atr"] or 0
    rsi, hist = snap["rsi"] or 50, snap["macd_hist"] or 0
    score, why = 10, []
    trend_side = "LONG" if snap["trend"] == "UPTREND" else "SHORT" if snap["trend"] == "DOWNTREND" else None
    if trend_side == side:
        score += 30
        why.append("with trend")
    elif trend_side:
        score -= 10
        why.append("counter-trend")
    if plan["r"] >= 2:
        score += 20
    elif plan["r"] >= 1.5:
        score += 10
    if (side == "LONG" and hist > 0) or (side == "SHORT" and hist < 0):
        score += 15
        why.append("MACD agrees")
    if (side == "LONG" and 40 <= rsi <= 65) or (side == "SHORT" and 35 <= rsi <= 60):
        score += 10
    elif (side == "LONG" and rsi >= 70) or (side == "SHORT" and rsi <= 30):
        score -= 15
        why.append("RSI stretched")
    dist = abs(price - plan["entry"]) / a if a else 99
    if dist <= 0.5:
        score += 15
    elif dist > 2:
        score -= 10
    return max(0, min(95, score)), ", ".join(why)


class Planner:
    def __init__(self):
        self.plans = []           # best first: dicts ready for drawing
        self.updated = 0.0
        self.scanning = False
        self.error = ""
        self.running = False

    def scan(self):
        self.scanning = True
        found = []
        try:
            for name in paper.desk.state.get("watchlist", paper.WATCHLIST):
                try:
                    snap = analyst.snapshot(name, INTERVAL)
                except Exception:
                    continue
                if not snap.get("ok") or "CLOSED" in snap["session"] or paper.is_stale(snap):
                    continue          # a closed market's plan cannot be traded now
                ready = paper.find_setup(snap)
                for plan in snap["plans"]:
                    if plan["r"] < MIN_R:
                        continue
                    conf, why = confidence(snap, plan)
                    found.append({
                        "name": name, "market": snap["market"], "interval": INTERVAL, "side": plan["side"],
                        "entry": plan["entry"], "stop": plan["stop"], "target": plan["target"], "r": plan["r"],
                        "price": snap["price"], "confidence": conf, "why": why,
                        "ready": bool(ready and ready["side"] == plan["side"]), "ts": time.time()})
            found.sort(key=lambda p: (-p["confidence"], -p["r"]))
            self.plans = found[:TOP]
            self.updated = time.time()
            self.error = "" if found else "No plan at 1.0R or better right now."
        except Exception as e:
            self.error = f"Planner fault: {e}"[:60]
        finally:
            self.scanning = False

    def start(self):
        if self.running:
            return
        self.running = True

        def loop():
            time.sleep(20)                       # let the app finish starting first
            while self.running:
                self.scan()
                for _ in range(REFRESH_MINUTES * 60):
                    if not self.running:
                        return
                    time.sleep(1)
        threading.Thread(target=loop, daemon=True).start()


planner = Planner()
