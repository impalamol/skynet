"""Standing missions: jobs Skynet runs on its own schedule once the creator has approved them.

    "every day at 21:00 sort downloads by date modified"
    "every 2 hours scan the markets"
    "every monday at 09:30 free space"

Each mission is an ordinary Skynet command (powers.parse must understand it). Missions that need
authorization (deletions, emptying the recycle bin...) are never run unattended: when they fall due
they wait for the creator's Y/N. Missions are stored in prefs.json under "standing_missions".
"""

import datetime
import re
import time

DAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SCHEDULE = re.compile(
    r"(?:skynet[\s,]*)?(?:schedule |standing mission:? |mission:? )?"
    r"(?:every (?P<n>\d+) (?P<unit>minutes?|hours?)|every (?P<day>day|" + "|".join(DAYS) + r")"
    r"(?: at (?P<hh>\d{1,2})[:.](?P<mm>\d{2})))\s*[:,-]?\s*(?:run |do )?(?P<cmd>.+)", re.I)
DEFAULTS = [
    {"every": "day", "at": "21:30", "cmd": "system status", "label": "Evening self-check"},
    {"every_min": 120, "cmd": "scan the markets", "label": "Watchlist sweep"},
]


def parse_schedule(text):
    """'every day at 21:00 sort downloads by date' -> mission dict, or None."""
    m = SCHEDULE.fullmatch(text.strip(" .!?"))
    if not m:
        return None
    cmd = m.group("cmd").strip()
    if m.group("n"):
        n = int(m.group("n")) * (60 if m.group("unit").lower().startswith("hour") else 1)
        if n < 15:
            return {"error": "Standing missions run at most every 15 minutes."}
        return {"every_min": n, "cmd": cmd, "label": cmd}
    hh, mm = int(m.group("hh")), int(m.group("mm"))
    if hh > 23 or mm > 59:
        return {"error": "Invalid time."}
    return {"every": m.group("day").lower(), "at": f"{hh:02d}:{mm:02d}", "cmd": cmd, "label": cmd}


def describe(m):
    if "every_min" in m:
        n = m["every_min"]
        when = f"every {n // 60} hours" if n % 60 == 0 and n >= 60 else f"every {n} minutes"
    else:
        when = f"every {m['every']} at {m['at']}"
    return f"{m.get('label') or m['cmd']} ({when}: {m['cmd']})"


def due(m, now=None):
    """True when the mission should run now; updates nothing (the caller stamps 'last')."""
    now = now or datetime.datetime.now()
    last = m.get("last", 0)
    if "every_min" in m:
        return time.time() - last >= m["every_min"] * 60
    hh, mm = map(int, m["at"].split(":"))
    if m["every"] != "day" and DAYS[now.weekday()] != m["every"]:
        return False
    target = now.replace(hour=hh, minute=mm, second=0, microsecond=0)
    if now < target or now - target > datetime.timedelta(hours=2):     # missed by >2h: skip today
        return False
    return datetime.datetime.fromtimestamp(last).date() != now.date() if last else True
