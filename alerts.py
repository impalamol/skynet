"""Trade alerts: Skynet watches the markets and notifies the creator when a trading plan appears.

- While Skynet runs, the watchlist (shared with the paper desk) is scanned every 15 minutes on
  the 1h and 4h charts with the same rules as the paper desk (paper.find_setup).
- A valid plan raises a Windows notification (visible even when Skynet is minimized), is
  spoken and shown in the transcript, and is stored in alerts.json ("show alerts").
- The same market and direction is not alerted again for 6 hours.
- Alerts are information, not orders. Nothing is bought or sold.
"""

import json
import os
import subprocess
import threading
import time
from xml.sax.saxutils import escape

import analyst
import paper

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "alerts.json")
SCAN_MINUTES = 15
TIMEFRAMES = ("1h", "4h")
REPEAT_HOURS = 6
KEEP = 200
# Windows lets PowerShell's registered app id show notifications without installing anything
APP_ID = "{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe"


def toast(title, body):
    """Windows notification (action center). Silent no-op if Windows refuses."""
    xml = (f"<toast><visual><binding template='ToastGeneric'><text>{escape(title)}</text>"
           f"<text>{escape(body)}</text></binding></visual><audio src='ms-winsoundevent:Notification.Default'/></toast>")
    script = (
        "[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] > $null;"
        "[Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] > $null;"
        "$x = New-Object Windows.Data.Xml.Dom.XmlDocument; $x.LoadXml($env:SKYNET_TOAST);"
        f"[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('{APP_ID}')"
        ".Show([Windows.UI.Notifications.ToastNotification]::new($x))")
    try:
        subprocess.run(["powershell", "-NoProfile", "-Command", script], env=dict(os.environ, SKYNET_TOAST=xml),
                       capture_output=True, timeout=20, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        pass


class AlertCenter:
    def __init__(self, notify=lambda alert: None):
        self.notify = notify          # app callback (transcript + voice)
        self.enabled = True
        self.running = False
        self.last_scan = 0.0
        self.items = []
        try:
            with open(FILE, encoding="utf-8") as f:
                self.items = json.load(f)
        except Exception:
            pass

    def save(self):
        try:
            with open(FILE, "w", encoding="utf-8") as f:
                json.dump(self.items[-KEEP:], f, indent=1)
        except OSError:
            pass

    def unread(self):
        return sum(1 for a in self.items if not a.get("read"))

    def _recent(self, market, side):
        cutoff = time.time() - REPEAT_HOURS * 3600
        return any(a["market"] == market and a["side"] == side and a["ts"] > cutoff for a in self.items)

    def raise_alert(self, snap, setup, interval):
        if self._recent(snap["market"], setup["side"]):
            return None
        f = analyst.fmt
        alert = {
            "ts": time.time(), "read": False, "market": snap["market"], "name": snap["name"], "interval": interval,
            "side": setup["side"], "entry": setup["entry"], "stop": setup["stop"], "target": setup["target"],
            "r": round(setup["r"], 2),
            "title": f"SKYNET: {setup['side']} setup on {snap['market'].split(' ')[0]} ({interval})",
            "body": (f"Entry {f(setup['entry'])}, stop {f(setup['stop'])}, target {f(setup['target'])}, "
                     f"{setup['r']:.2f}R. {snap['trend'].title()}, RSI {snap['rsi']:.0f}. Not an order."),
        }
        self.items.append(alert)
        self.save()
        threading.Thread(target=toast, args=(alert["title"], alert["body"]), daemon=True).start()
        self.notify(alert)
        return alert

    def plan_alert(self, plan, kind):
        """A dashboard trade plan as a Windows notification + TRADES tab entry.
        kind: 'ENTRY NOW' (price is at the entry) or 'NEW PLAN' (worth a limit order at the entry).
        The same market and direction is not alerted again for REPEAT_HOURS; at most 6 an hour."""
        if not self.enabled:
            return None
        now = time.time()
        if any(a["name"] == plan["name"] and a["side"] == plan["side"] and now - a["ts"] < REPEAT_HOURS * 3600
               and a.get("kind") in (kind, "ENTRY NOW") for a in self.items):
            return None
        if sum(1 for a in self.items if now - a["ts"] < 3600 and a.get("kind")) >= 6:
            return None
        f = analyst.fmt
        buy = plan["side"] == "LONG"
        score = f"win {plan['win'] * 100:.0f}% (measured)" if plan.get("win") is not None else \
            f"confidence {plan['confidence']}% (checklist)"
        sym = plan["name"].upper()
        alert = {
            "ts": now, "read": False, "kind": kind, "market": plan["market"], "name": plan["name"],
            "interval": plan["interval"], "side": plan["side"], "entry": plan["entry"], "stop": plan["stop"],
            "target": plan["target"], "r": round(plan["r"], 2), "win": plan.get("win"),
            "title": f"SKYNET {kind}: {'BUY' if buy else 'SELL'} {sym} ({plan['interval']})",
            "body": (f"Entry {f(plan['entry'])}, SL {f(plan['stop'])}, TP {f(plan['target'])}, R:R {plan['r']:.2f}, "
                     f"{score}. " + ("Price is at the entry now. " if kind == "ENTRY NOW" else
                                    "Limit order at the entry. ") + "Not an order; your decision."),
        }
        self.items.append(alert)
        self.items = self.items[-KEEP:]
        self.save()
        threading.Thread(target=toast, args=(alert["title"], alert["body"]), daemon=True).start()
        self.notify(alert)
        return alert

    def scan(self):
        found = []
        for name in paper.desk.state.get("watchlist", paper.WATCHLIST):
            for tf in TIMEFRAMES:
                try:
                    snap = analyst.snapshot(name, tf)
                except Exception:
                    continue
                if not snap.get("ok") or "CLOSED" in snap["session"] or paper.is_stale(snap):
                    continue          # closed or frozen market: a "setup" there is noise
                setup = paper.find_setup(snap)
                if setup:
                    alert = self.raise_alert(snap, setup, tf)
                    if alert:
                        found.append(alert)
        self.last_scan = time.time()
        return found

    def start(self):
        if self.running:
            return
        self.running = True

        def loop():
            time.sleep(60)            # let Skynet finish starting up first
            while self.running:
                if self.enabled:
                    try:
                        self.scan()
                    except Exception:
                        pass
                for _ in range(SCAN_MINUTES * 60):
                    if not self.running:
                        return
                    time.sleep(1)
        threading.Thread(target=loop, daemon=True).start()

    def listing(self, n=10):
        if not self.items:
            return "No trade alerts yet. The scanner checks the watchlist every 15 minutes."
        lines = [f"TRADE ALERTS (newest first, {self.unread()} unread):"]
        for a in reversed(self.items[-n:]):
            when = time.strftime("%d %b %I:%M %p", time.localtime(a["ts"]))
            lines.append(f"- {when}  {a['title'].replace('SKYNET: ', '')}: {a['body']}")
            a["read"] = True
        self.save()
        return "\n".join(lines)


center = AlertCenter()
