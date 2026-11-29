"""Skynet's paper-trading desk: virtual money, live prices, honest scoring.

Skynet proves his logic here before he may touch real money on CoinDCX.

Rules of the desk (all enforced in code):
- Virtual account of 1,00,000 (all results are tracked in R, so markets in INR, USD and USDT mix cleanly).
- 1% of equity risked per trade; position size from the stop distance.
- Fees and slippage charged on every trade (estimates per market type, see COST).
- Stops and targets are checked against real candle highs and lows; if both are touched in the
  same candle, the stop is assumed to have hit first (the conservative choice).
- Swarm forecasts are logged and scored against what price actually did.
- The graduation gate (READY) decides when live trading may even be discussed.

Strategy "Skynet logic v1" (autopilot): trade only in the direction of the trend, only near a
support (long) or resistance (short) level, only when reward-to-risk is at least 1.5R, with RSI
not stretched against the trade, one position per market, at most 4 open, and a stop for the day
after -3R.
"""

import json
import os
import threading
import time

import analyst

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "paper.json")
START_EQUITY = 100_000.0
RISK_PCT = 1.0
COST = {"crypto": 0.0012, "india": 0.0006, "forex": 0.0002, "global": 0.0005}  # per side, fee + slippage
MIN_R = 1.5
MAX_OPEN = 4
DAILY_LOSS_R = -3.0
MAX_HOLD_BARS = 48
READY = {"trades": 100, "expectancy": 0.10, "profit_factor": 1.3, "max_dd": 15.0}
WATCHLIST = ["btc", "eth", "sol", "nifty", "banknifty", "reliance", "usdinr", "eurusd", "gold"]
INTERVAL = "1h"
BAR_MS = {"15m": 900_000, "1h": 3_600_000, "4h": 14_400_000, "1d": 86_400_000}


def is_stale(snap):
    """True when the newest candle is old (market closed for the weekend or a holiday, or a feed gap)."""
    bar = BAR_MS.get(snap["interval"], 3_600_000)
    return time.time() * 1000 - snap["last_time"] > 3 * bar


def find_setup(snap):
    """Skynet logic v1 on one analyst snapshot. Returns a plan dict, or None when no valid setup:
    trend-aligned, price within 0.5 ATR of the level, RSI not stretched against the trade, >= MIN_R."""
    want = "LONG" if snap["trend"] == "UPTREND" else "SHORT" if snap["trend"] == "DOWNTREND" else None
    plan = next((p for p in snap["plans"] if p["side"] == want), None)
    if not plan or not snap["atr"]:
        return None
    price, a = snap["price"], snap["atr"]
    if abs(price - plan["entry"]) > 0.5 * a:
        return None
    if (want == "LONG" and (price <= plan["stop"] or (snap["rsi"] or 50) >= 70)) or \
       (want == "SHORT" and (price >= plan["stop"] or (snap["rsi"] or 50) <= 30)):
        return None
    r_live = abs(plan["target"] - price) / abs(price - plan["stop"])
    if r_live < MIN_R:
        return None
    return {"side": want, "entry": price, "stop": plan["stop"], "target": plan["target"], "r": r_live,
            "reason": f"{snap['trend'].lower()} pullback to level, {r_live:.2f}R"}


class PaperDesk:
    def __init__(self, notify=lambda msg: None):
        self.notify = notify
        self.lock = threading.Lock()
        self.autopilot = False
        self.state = {"equity": START_EQUITY, "open": [], "closed": [], "forecasts": [],
                      "watchlist": list(WATCHLIST), "interval": INTERVAL}
        if os.path.exists(STATE):
            try:
                with open(STATE, encoding="utf-8") as f:
                    self.state.update(json.load(f))
            except Exception:
                pass

    def save(self):
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=1)

    # ------------------------------------------------------------ trades
    def _open(self, snap, side, entry, stop, target, reason, source):
        risk_amt = self.state["equity"] * RISK_PCT / 100
        units = risk_amt / abs(entry - stop)
        trade = {"id": int(time.time() * 1000), "name": snap["name"], "market": snap["market"],
                 "kind": snap["kind"], "interval": snap["interval"], "side": side, "entry": entry, "stop": stop,
                 "target": target, "units": units, "risk": risk_amt, "opened": time.time(),
                 "opened_bar": snap["last_time"], "reason": reason, "source": source}
        with self.lock:
            self.state["open"].append(trade)
            self.save()
        msg = (f"Paper {side} opened on {snap['market']}: entry {analyst.fmt(entry)}, stop {analyst.fmt(stop)}, "
               f"target {analyst.fmt(target)}, {abs(target - entry) / abs(entry - stop):.2f}R planned.")
        self.notify(msg)
        return msg

    def manual(self, name, side, interval=None):
        """Creator-ordered paper trade at the current price with stop and target from structure."""
        snap = analyst.snapshot(name, interval or self.state["interval"])
        if not snap.get("ok"):
            return snap["text"]
        if any(t["name"] == name for t in self.state["open"]):
            return f"A paper position on {snap['market']} is already open."
        if "CLOSED" in snap["session"]:
            return f"{snap['market']}: market closed. A paper fill at a stale price would corrupt the record. Retry when it opens."
        price, a = snap["price"], snap["atr"] or snap["price"] * 0.01
        if side == "LONG":
            stop = (snap["support"][0] - 0.5 * a) if snap["support"] else price - 1.5 * a
            stop = min(stop, price - 0.5 * a)
            target = next((r for r in snap["resistance"] if (r - price) >= 1.5 * (price - stop)), price + 2 * (price - stop))
        else:
            stop = (snap["resistance"][0] + 0.5 * a) if snap["resistance"] else price + 1.5 * a
            stop = max(stop, price + 0.5 * a)
            target = next((s for s in snap["support"] if (price - s) >= 1.5 * (stop - price)), price - 2 * (stop - price))
        return self._open(snap, side, price, stop, target, "creator order", "manual")

    def close(self, name=None, reason="creator order"):
        closed = []
        for t in list(self.state["open"]):
            if name and t["name"] != name:
                continue
            snap = analyst.snapshot(t["name"], "15m")
            closed.append(self._close(t, snap["price"] if snap.get("ok") else t["entry"], reason))
        return "\n".join(closed) or "No matching open paper positions."

    def _close(self, t, price, reason):
        cost = COST.get(t["kind"], 0.001)
        direction = 1 if t["side"] == "LONG" else -1
        gross = (price - t["entry"]) * direction * t["units"]
        fees = (t["entry"] + price) * cost * t["units"]
        pnl = gross - fees
        r = pnl / t["risk"]
        with self.lock:
            if t in self.state["open"]:
                self.state["open"].remove(t)
            self.state["equity"] += pnl
            self.state["closed"].append({**t, "exit": price, "closed": time.time(), "pnl": pnl, "r": r,
                                         "exit_reason": reason})
            self.save()
        msg = (f"Paper {t['side']} on {t['market']} closed ({reason}) at {analyst.fmt(price)}: "
               f"{r:+.2f}R, {pnl:+,.2f}. Equity {self.state['equity']:,.2f}.")
        self.notify(msg)
        return msg

    def check_open(self):
        """Walk real candles since each trade opened and close on stop, target or time limit."""
        for t in list(self.state["open"]):
            try:
                import marketdata
                _, cs, *_ = marketdata.get(t["name"], "15m")
            except Exception:
                continue
            bars = [c for c in cs if c["time"] >= t["opened_bar"]]
            for c in bars:
                long_ = t["side"] == "LONG"
                hit_stop = c["low"] <= t["stop"] if long_ else c["high"] >= t["stop"]
                hit_tgt = c["high"] >= t["target"] if long_ else c["low"] <= t["target"]
                if hit_stop:
                    self._close(t, t["stop"], "stop hit")
                    break
                if hit_tgt:
                    self._close(t, t["target"], "target hit")
                    break
            else:
                hold_ms = MAX_HOLD_BARS * BAR_MS.get(t["interval"], 3_600_000)
                if bars and bars[-1]["time"] - t["opened_bar"] > hold_ms:
                    self._close(t, bars[-1]["close"], "time limit")

    # ------------------------------------------------------------ autopilot
    def today_r(self):
        day = time.strftime("%Y-%m-%d")
        return sum(t["r"] for t in self.state["closed"] if time.strftime("%Y-%m-%d", time.localtime(t["closed"])) == day)

    def scan(self):
        """One autopilot pass over the watchlist with Skynet logic v1."""
        self.check_open()
        self.score_forecasts()
        if self.today_r() <= DAILY_LOSS_R:
            return "Daily loss limit reached. No new paper trades today."
        opened = []
        for name in self.state["watchlist"]:
            if len(self.state["open"]) >= MAX_OPEN:
                break
            if any(t["name"] == name for t in self.state["open"]):
                continue
            try:
                snap = analyst.snapshot(name, self.state["interval"])
            except Exception:
                continue
            if not snap.get("ok") or "CLOSED" in snap["session"] or is_stale(snap):
                continue
            setup = find_setup(snap)
            if not setup:
                continue
            opened.append(self._open(snap, setup["side"], setup["entry"], setup["stop"], setup["target"],
                                     setup["reason"], "autopilot v1"))
        return "\n".join(opened) or "Scan complete. No setup met Skynet logic v1."

    def start(self, minutes=15):
        if self.autopilot:
            return "Paper autopilot already running."
        self.autopilot = True

        def loop():
            while self.autopilot:
                try:
                    self.scan()
                except Exception:
                    pass
                for _ in range(minutes * 60):
                    if not self.autopilot:
                        return
                    time.sleep(1)
        threading.Thread(target=loop, daemon=True).start()
        return (f"Paper autopilot engaged. Scanning {', '.join(self.state['watchlist'])} on "
                f"{self.state['interval']} every {minutes} minutes.")

    def stop(self):
        self.autopilot = False
        return "Paper autopilot disengaged. Open paper positions are still monitored when you ask for status."

    # ------------------------------------------------------------ forecasts
    def log_forecast(self, name, interval, verdict, probs, price, atr_value, horizon_bars):
        with self.lock:
            self.state["forecasts"].append({"name": name, "interval": interval, "verdict": verdict, "probs": probs,
                                            "price": price, "atr": atr_value, "time": time.time(),
                                            "due": time.time() + horizon_bars * BAR_MS.get(interval, 14_400_000) / 1000,
                                            "outcome": None})
            self.save()

    def score_forecasts(self):
        for f in self.state["forecasts"]:
            if f["outcome"] or time.time() < f["due"]:
                continue
            try:
                snap = analyst.snapshot(f["name"], "15m")
            except Exception:
                continue
            move = snap["price"] - f["price"]
            band = 0.5 * (f["atr"] or f["price"] * 0.01)
            f["outcome"] = "UP" if move > band else "DOWN" if move < -band else "SIDEWAYS"
            f["correct"] = f["outcome"] == f["verdict"]
        self.save()

    # ------------------------------------------------------------ reporting
    def stats(self):
        closed = self.state["closed"]
        n = len(closed)
        wins = [t["r"] for t in closed if t["r"] > 0]
        losses = [t["r"] for t in closed if t["r"] <= 0]
        expectancy = sum(t["r"] for t in closed) / n if n else 0.0
        pf = (sum(wins) / abs(sum(losses))) if losses and sum(losses) else (float("inf") if wins else 0.0)
        peak, equity, max_dd = START_EQUITY, START_EQUITY, 0.0
        for t in sorted(closed, key=lambda x: x["closed"]):
            equity += t["pnl"]
            peak = max(peak, equity)
            max_dd = max(max_dd, (peak - equity) / peak * 100)
        scored = [f for f in self.state["forecasts"] if f["outcome"]]
        acc = sum(1 for f in scored if f.get("correct")) / len(scored) * 100 if scored else None
        return {"trades": n, "win_rate": len(wins) / n * 100 if n else 0.0, "expectancy": expectancy,
                "profit_factor": pf, "max_dd": max_dd, "equity": self.state["equity"],
                "open": len(self.state["open"]), "forecasts_scored": len(scored),
                "forecasts_pending": len(self.state["forecasts"]) - len(scored), "forecast_accuracy": acc}

    def ready(self):
        s = self.stats()
        checks = [(s["trades"] >= READY["trades"], f"closed trades {s['trades']} of {READY['trades']} required"),
                  (s["expectancy"] >= READY["expectancy"], f"expectancy {s['expectancy']:+.2f}R (need {READY['expectancy']:+.2f}R)"),
                  (s["profit_factor"] >= READY["profit_factor"], f"profit factor {s['profit_factor']:.2f} (need {READY['profit_factor']})"),
                  (s["max_dd"] <= READY["max_dd"], f"max drawdown {s['max_dd']:.1f}% (limit {READY['max_dd']}%)")]
        passed = all(ok for ok, _ in checks)
        lines = [f"GRADUATION GATE: {'PASSED' if passed else 'NOT PASSED'}."]
        lines += [f"- {'PASS' if ok else 'FAIL'}: {text}" for ok, text in checks]
        lines.append("Live trading on CoinDCX stays locked until every check passes. Even then each live order "
                     "will need the creator's confirmation." if not passed else
                     "The paper record qualifies. Live trading still requires the creator's explicit decision, "
                     "small size first, and confirmation of every order.")
        return "\n".join(lines)

    def report(self):
        self.check_open()
        self.score_forecasts()
        s = self.stats()
        lines = [f"PAPER DESK. Equity {s['equity']:,.2f} (started {START_EQUITY:,.0f}). "
                 f"Autopilot {'ENGAGED' if self.autopilot else 'OFF'}.",
                 f"Closed trades {s['trades']}, win rate {s['win_rate']:.1f}%, expectancy {s['expectancy']:+.2f}R, "
                 f"profit factor {s['profit_factor']:.2f}, max drawdown {s['max_dd']:.1f}%.",
                 f"Swarm forecasts scored {s['forecasts_scored']}, pending {s['forecasts_pending']}, accuracy "
                 f"{'n/a' if s['forecast_accuracy'] is None else format(s['forecast_accuracy'], '.1f') + '%'}."]
        for t in self.state["open"]:
            lines.append(f"OPEN {t['side']} {t['market']}: entry {analyst.fmt(t['entry'])}, stop "
                         f"{analyst.fmt(t['stop'])}, target {analyst.fmt(t['target'])} ({t['source']}).")
        for t in self.state["closed"][-5:]:
            lines.append(f"CLOSED {t['side']} {t['market']}: {t['r']:+.2f}R ({t['exit_reason']}).")
        if s["trades"] < 30:
            lines.append("Sample too small for conclusions. Results under 30 trades are mostly noise.")
        return "\n".join(lines)

    def reset(self):
        with self.lock:
            self.state.update({"equity": START_EQUITY, "open": [], "closed": [], "forecasts": []})
            self.save()
        return "Paper desk reset to 1,00,000."


desk = PaperDesk()
