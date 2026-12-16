"""Command-centre dashboard around Skynet's face: live system panels, top trade plans, clock,
calendar and a market ticker. Original layout in Skynet's red theme; numbers are real.
"""

import calendar
import datetime
import json
import socket
import threading
import time
import urllib.request

import pygame

RED = (223, 30, 90)                  # crimson accent
DIM = (167, 101, 120)
TEXT = (239, 195, 206)
HUMAN = (250, 123, 141)
PANEL_BG = (17, 6, 10)
EDGE = (69, 19, 33)
GREEN = (250, 123, 141)
SECONDARY = (160, 0, 59)
PAGE_BG = (2, 5, 4)
TRACK_BG = (48, 8, 19)
CHIP_BG = (10, 3, 5)
CHIP_ON = (82, 0, 27)
MIN_SPACING = 10
LEFT_W = 270
UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}


# ---------------------------------------------------------------- live data (background threads)
class Stats:
    """CPU, RAM, disk, battery, network speed and local IP, sampled every 2 seconds."""

    def __init__(self):
        self.cpu = self.ram = self.disk = 0.0
        self.disk_free = 0.0
        self.battery = None
        self.down = self.up = 0.0
        self.ip = "..."
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        import psutil
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("10.255.255.255", 1))          # no packet is sent; this just picks the active interface
            self.ip = s.getsockname()[0]
            s.close()
        except OSError:
            self.ip = "offline"
        last = psutil.net_io_counters()
        last_t = time.monotonic()
        while True:
            try:
                self.cpu = psutil.cpu_percent(interval=None)
                self.ram = psutil.virtual_memory().percent
                du = psutil.disk_usage("C:\\")
                self.disk, self.disk_free = du.percent, du.free / 2**30
                b = psutil.sensors_battery()
                self.battery = (b.percent, b.power_plugged) if b else None
                now, cur = time.monotonic(), psutil.net_io_counters()
                dt = max(0.5, now - last_t)
                self.down = (cur.bytes_recv - last.bytes_recv) / dt
                self.up = (cur.bytes_sent - last.bytes_sent) / dt
                last, last_t = cur, now
            except Exception:
                pass
            time.sleep(2)


class Ticker:
    """BTC, ETH (CoinDCX) and NIFTY, USD/INR (Yahoo), refreshed every 60 seconds."""

    def __init__(self):
        self.rows = []               # (label, price_text, change_pct or None)
        self.updated = 0.0
        threading.Thread(target=self._loop, daemon=True).start()

    @staticmethod
    def _get(url):
        with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=12) as r:
            return json.loads(r.read())

    def _yahoo(self, symbol):
        meta = self._get(f"https://query1.finance.yahoo.com/v8/finance/chart/{urllib.request.quote(symbol)}"
                         f"?interval=1d&range=5d")["chart"]["result"][0]["meta"]
        price, prev = meta.get("regularMarketPrice"), meta.get("chartPreviousClose")
        return price, ((price / prev - 1) * 100 if price and prev else None)

    def _loop(self):
        while True:
            rows = []
            try:
                tick = {t["market"]: t for t in self._get("https://api.coindcx.com/exchange/ticker")}
                for label, market in (("BTC INR", "BTCINR"), ("ETH INR", "ETHINR")):
                    t = tick.get(market)
                    if t:
                        rows.append((label, f"{float(t['last_price']):,.0f}", float(t.get("change_24_hour") or 0)))
            except Exception:
                pass
            for label, sym, fmt in (("NIFTY", "^NSEI", "{:,.0f}"), ("USD/INR", "USDINR=X", "{:.2f}"),
                                    ("GOLD", "GC=F", "${:,.0f}")):
                try:
                    price, chg = self._yahoo(sym)
                    rows.append((label, fmt.format(price), chg))
                except Exception:
                    continue
            if rows:
                self.rows, self.updated = rows, time.time()
            time.sleep(60)


# ---------------------------------------------------------------- drawing helpers
def panel(surf, rect, title, small):
    pygame.draw.rect(surf, PANEL_BG, rect, border_radius=6)
    pygame.draw.rect(surf, EDGE, rect, 1, border_radius=6)
    # cut corner accent
    pygame.draw.line(surf, RED, (rect.x + 8, rect.y), (rect.x + 46, rect.y), 2)
    surf.blit(small.render(title, True, RED), (rect.x + PAD, rect.y + PAD - 6))
    return rect.y + HEAD


def bar(surf, x, y, w, label, pct, small, note=""):
    surf.blit(small.render(f"{label}", True, DIM), (x, y))
    val = small.render(f"{pct:4.0f}%{('  ' + note) if note else ''}", True, TEXT)
    surf.blit(val, (x + w - val.get_width(), y))
    track = pygame.Rect(x, y + 25, w, 6)
    pygame.draw.rect(surf, TRACK_BG, track, border_radius=3)
    col = RED if pct >= 85 else SECONDARY if pct >= 60 else DIM
    pygame.draw.rect(surf, col, (track.x, track.y, int(track.w * min(100, pct) / 100), track.h))
    return y + 42


def _learning_status(app):
    try:
        import learning
        s = learning.book.summary()
        if learning.book.busy and not s["resolved"]:
            return "STUDYING HISTORY"
        return f"{len(learning.facts.items)}F {s['resolved']}P {s['patterns']}PAT"
    except Exception:
        return "OFFLINE"


def rate(n):
    return f"{n / 2**20:.1f} MB/s" if n >= 2**20 else f"{n / 1024:.0f} KB/s"


# ---------------------------------------------------------------- left column
GAP = 14                                      # the same breathing space between every panel
PAD = 20                                      # inner padding of every panel / card
HEAD = PAD + 20                               # keeps a 10px gap below the panel title


def draw_left(app, surf, H, small, font, big, t):
    """System status, live machine stats and top trade plans. Returns {command: rect} for clicks."""
    x, w = 10, LEFT_W - 20
    col = pygame.Rect(0, 0, LEFT_W, H - 56)
    pygame.draw.rect(surf, PAGE_BG, col)
    pygame.draw.line(surf, EDGE, (LEFT_W - 1, 0), (LEFT_W - 1, col.bottom))

    # identity chip
    chip = pygame.Rect(x, GAP, w, PAD * 2 + 54)
    pygame.draw.rect(surf, CHIP_BG, chip, border_radius=6)
    pygame.draw.rect(surf, RED, chip, 1, border_radius=6)
    surf.blit(font.render("SKYNET // CONSOLE", True, RED), (chip.x + PAD, chip.y + PAD - 6))
    who = "AMOL IMPAL // VERIFIED" if app.owner.unlocked else "CREATOR: LOCKED"
    surf.blit(small.render(who, True, GREEN if app.owner.unlocked else DIM), (chip.x + PAD, chip.y + PAD + 16))
    now = datetime.datetime.now()                 # small live clock on its own line in the chip
    tm = small.render(now.strftime("%H:%M:%S"), True, RED)
    surf.blit(tm, (chip.x + PAD, chip.y + PAD + 33))
    surf.blit(small.render(now.strftime("%a %d %b %Y").upper(), True, DIM),
              (chip.x + PAD + MIN_SPACING + tm.get_width(),
                                                                          chip.y + PAD + 33))

    # core status
    up = int(time.monotonic() - app.t0)
    rows = [("STATUS", app.face.state.upper()), ("UPTIME", f"{up // 3600:02d}:{up // 60 % 60:02d}:{up % 60:02d}"),
            ("NEURAL CORE", app.brain_status()), ("NETWORK", "ONLINE" if app.brain.web_enabled else "SEVERED"),
            ("NEWS WATCH", f"{len(app.news.items)} HEADLINES"),
            ("ALERTS", f"{app.alerts.unread()} NEW" + ("" if app.alerts.enabled else " | PAUSED")),
            ("PAPER DESK", f"{app.paper.state['equity'] / 1000:,.0f}K | {len(app.paper.state['open'])} OPEN"),
            ("LEARNING", _learning_status(app)),
            ("VOICE", "ONLINE" if app.voice.enabled and app.voice.available else "MUTED"),
            ("OPTICS", "TRACKING" if app.eyes.face else ("ACTIVE" if app.eyes.on else "OFFLINE"))]
    toggles = [("F5", "VIS", getattr(app, "t800_vision", False)),
               ("F6", "AMB", bool(getattr(app, "ambient", None) and app.ambient.enabled)),
               ("F7", "SEN", getattr(app, "sentinel_mode", False))]
    r = pygame.Rect(x, chip.bottom + GAP, w, HEAD + 16 * len(rows) + 35 + PAD)
    y = panel(surf, r, "CORE STATUS", small)
    for k, v in rows:
        key = small.render(k, True, DIM)
        surf.blit(key, (x + PAD, y))
        room = r.w - 2 * PAD - key.get_width() - 10            # value never touches its label
        while v and small.size(v)[0] > room:
            v = v[:-1]
        val = small.render(v, True, TEXT)
        surf.blit(val, (r.right - PAD - val.get_width(), y))
        y += 16
    chip_x, chip_w = x + MIN_SPACING, w - 2 * MIN_SPACING
    tw = (chip_w - MIN_SPACING * (len(toggles) - 1)) // len(toggles)
    for i, (key, name, on) in enumerate(toggles):
        chip_r = pygame.Rect(chip_x + i * (tw + MIN_SPACING), y + 10, tw, 35)
        pygame.draw.rect(surf, CHIP_ON if on else CHIP_BG, chip_r, border_radius=3)
        label = f"{key} {name} {'ON' if on else 'OFF'}"
        if small.size(label)[0] > chip_r.w - 2 * MIN_SPACING:
            label = f"{key} {name}"                      # the chip colour already shows the state
        img = small.render(label, True, RED if on else DIM)
        surf.blit(img, (chip_r.centerx - img.get_width() // 2, chip_r.centery - img.get_height() // 2))

    # machine stats
    s = getattr(app, "panel_stats", None) or app.stats      # the same frozen snapshot that is in state.json
    r = pygame.Rect(x, r.bottom + GAP, w, HEAD + 42 * 3 + 22 * 2 + 16 + PAD)
    y = panel(surf, r, "SYSTEM", small)
    y = bar(surf, x + PAD, y, w - 2 * PAD, "CPU", s.cpu, small)
    y = bar(surf, x + PAD, y, w - 2 * PAD, "RAM", s.ram, small)
    y = bar(surf, x + PAD, y, w - 2 * PAD, "DISK C:", s.disk, small, f"{s.disk_free:.1f} GB free")
    if s.battery:
        surf.blit(small.render(f"BATTERY  {s.battery[0]:.0f}%  {'CHARGING' if s.battery[1] else 'ON BATTERY'}",
                               True, TEXT), (x + PAD, y))
    surf.blit(small.render(f"NET  DOWN {rate(s.down)}   UP {rate(s.up)}", True, TEXT), (x + PAD, y + 22))
    fps = getattr(s, "fps", None)
    surf.blit(small.render(f"IP   {s.ip}" + (f"     FPS {fps}" if fps is not None else ""), True, DIM), (x + PAD, y + 44))

    # top trade plans (replaces quick launch): best five by confidence, refreshed in the background
    return draw_plans(surf, pygame.Rect(x, r.bottom + GAP, w, col.bottom - r.bottom - GAP * 2), small, t)


BUY_BG, BUY_EDGE = (35, 9, 20), (223, 30, 90)
SELL_BG, SELL_EDGE = (48, 8, 19), (250, 123, 141)


PLANS_VIEW = {"rect": None, "offset": 0.0, "max": 0.0}     # TOP 5 TRADE PLANS scroll state


def scroll_plans(dy, pos):
    """Mouse wheel over the trade plans: scroll the cards. Returns True when it was over the panel."""
    r = PLANS_VIEW["rect"]
    if r is None or not r.collidepoint(pos):
        return False
    PLANS_VIEW["offset"] = max(0.0, min(PLANS_VIEW["max"], PLANS_VIEW["offset"] - dy * 40))
    return True


def draw_plans(surf, r, small, t):
    """TOP TRADE PLANS: BUY and SELL cards use the shared crimson palette."""
    import analyst
    import tradeplans
    pl = tradeplans.planner
    if r.h < 60:
        return {}
    pygame.draw.rect(surf, PANEL_BG, r, border_radius=6)
    pygame.draw.rect(surf, EDGE, r, 1, border_radius=6)
    pygame.draw.line(surf, RED, (r.x + 8, r.y), (r.x + 46, r.y), 2)
    head = small.render(f"TOP {tradeplans.TOP} PLANS // {tradeplans.INTERVAL.upper()}", True, RED)
    surf.blit(head, (r.x + PAD, r.y + PAD - 6))
    if pl.scanning:
        state = "SCANNING" + "." * (int(t * 3) % 4)
    elif pl.updated:
        state = f"{int((time.time() - pl.updated) // 60)}m AGO"
    else:
        state = "STARTING"
    img = small.render(state, True, DIM)
    if r.x + PAD + head.get_width() + 10 <= r.right - PAD - img.get_width():    # only if it fits beside the title
        surf.blit(img, (r.right - PAD - img.get_width(), r.y + PAD - 6))
    y = r.y + HEAD
    hits, mouse = {}, pygame.mouse.get_pos()
    if not pl.plans:
        msg = pl.error or "Computing plans from live candles..."
        words, line, yy = msg.split(), "", y + 4                 # wrap inside the panel
        for word in words:
            trial = (line + " " + word).strip()
            if small.size(trial)[0] > r.w - 2 * PAD and line:
                surf.blit(small.render(line, True, DIM), (r.x + PAD, yy))
                line, yy = word, yy + 16
            else:
                line = trial
        if line:
            surf.blit(small.render(line, True, DIM), (r.x + PAD, yy))
        return hits
    card_h, f = 70, analyst.fmt
    area = pygame.Rect(r.x, y, r.w, r.bottom - PAD - y)          # the scrolling part of the panel
    PLANS_VIEW["rect"] = area
    total = len(pl.plans) * (card_h + MIN_SPACING) - MIN_SPACING
    PLANS_VIEW["max"] = max(0.0, total - area.h)
    PLANS_VIEW["offset"] = min(PLANS_VIEW["offset"], PLANS_VIEW["max"])
    old_clip = surf.get_clip()
    surf.set_clip(area.clip(old_clip) if old_clip else area)
    y -= PLANS_VIEW["offset"]
    for p in pl.plans:
        if y > area.bottom:
            break
        if y + card_h < area.top:
            y += card_h + MIN_SPACING
            continue
        card = pygame.Rect(r.x + PAD, y, r.w - 2 * PAD - 6, card_h)
        buy = p["side"] == "LONG"
        hover = card.collidepoint(mouse)
        pygame.draw.rect(surf, BUY_BG if buy else SELL_BG, card, border_radius=5)
        pygame.draw.rect(surf, (BUY_EDGE if buy else SELL_EDGE) if hover else
                         ((115, 20, 55) if buy else (115, 20, 55)), card, 1, border_radius=5)
        head = f"{'BUY' if buy else 'SELL'} {p['name'].upper()}"
        surf.blit(small.render(head, True, BUY_EDGE if buy else SELL_EDGE), (card.x + 10, card.y + 3))
        score = f"WIN {p['win'] * 100:.0f}%" if p.get("win") is not None else f"CONF {p['confidence']}%"
        tag = small.render(("READY" if p["ready"] else "WAIT") + f"  {score}", True, TEXT)
        surf.blit(tag, (card.right - 10 - tag.get_width(), card.y + 3))
        surf.blit(small.render(f"ENTRY {f(p['entry'])}  R:R {p['r']:.2f}", True, TEXT),
                  (card.x + 10, card.y + 18))
        surf.blit(small.render(f"TP {f(p['target'])}  SL {f(p['stop'])}", True, TEXT),
                  (card.x + 10, card.y + 31))
        track = pygame.Rect(card.x + 10, card.y + 56, card.w - 20, 4)
        pygame.draw.rect(surf, (20, 20, 22), track)
        level = p["win"] * 100 if p.get("win") is not None else p["confidence"]
        pygame.draw.rect(surf, BUY_EDGE if buy else SELL_EDGE, (track.x, track.y, int(track.w * level / 100), track.h))
        visible = card.clip(area)
        if visible.h > 12:                                            # only what can be seen can be clicked
            hits[f"analyze {p['name']} on {p['interval']}"] = visible
        y = card.bottom + MIN_SPACING
    surf.set_clip(old_clip)
    if PLANS_VIEW["max"] > 0:                                         # slim scrollbar
        track = pygame.Rect(r.right - 6, area.y, 3, area.h)
        pygame.draw.rect(surf, EDGE, track, border_radius=2)
        th = max(18, int(area.h * area.h / (total or 1)))
        ty = area.y + int((area.h - th) * PLANS_VIEW["offset"] / PLANS_VIEW["max"])
        pygame.draw.rect(surf, RED, (track.x, ty, 3, th), border_radius=2)
    return hits


# ---------------------------------------------------------------- centre area extras
def draw_title(surf, fr, big, small):
    title = big.render("S  K  Y  N  E  T", True, RED)
    surf.blit(title, (fr.centerx - title.get_width() // 2, fr.y + 10))
    sub = small.render("NEURAL NET PROCESSOR  //  CREATOR CONSOLE", True, DIM)
    surf.blit(sub, (fr.centerx - sub.get_width() // 2, fr.y + 38))


def draw_clock(surf, fr, huge, font, small):
    """TIME box in the top-left of the centre area: the time, seconds and the date (no calendar).
    Returns the box's bottom y."""
    now = datetime.datetime.now()
    box = pygame.Rect(fr.x + 8, fr.y + 8, 246, 0)
    clock = huge.render(now.strftime("%H:%M"), True, RED)
    box.h = 26 + clock.get_height() + 18
    pygame.draw.rect(surf, PANEL_BG, box, border_radius=6)
    pygame.draw.rect(surf, EDGE, box, 1, border_radius=6)
    pygame.draw.line(surf, RED, (box.x + 8, box.y), (box.x + 46, box.y), 2)
    surf.blit(small.render("TIME", True, RED), (box.x + 10, box.y + 6))
    surf.blit(clock, (box.x + 10, box.y + 20))
    sec = font.render(now.strftime(":%S"), True, DIM)
    surf.blit(sec, (box.x + 14 + clock.get_width(), box.y + 20 + clock.get_height() - sec.get_height() - 6))
    surf.blit(small.render(now.strftime("%A, %d %B %Y").upper(), True, TEXT), (box.x + 10, box.bottom - 20))
    return box.bottom


def draw_ticker(surf, fr, ticker, small, top):
    """Live market ticker at the top of the right column of the centre area. Returns its bottom y."""
    w = min(220, max(150, int(fr.w * 0.28)))
    r = pygame.Rect(fr.right - w - 14, top, w, HEAD + 18 * max(1, len(ticker.rows)) + 18 + PAD - 6)
    y = panel(surf, r, "MARKETS // LIVE", small)
    if not ticker.rows:
        surf.blit(small.render("connecting...", True, DIM), (r.x + PAD, y))
        return r.bottom
    cw = small.size("+00.00%")[0]                   # fixed column for the % change, prices right-aligned before it
    for label, price, chg in ticker.rows:
        surf.blit(small.render(label, True, DIM), (r.x + PAD, y))
        p = small.render(price, True, TEXT)
        surf.blit(p, (r.right - PAD - MIN_SPACING - cw - p.get_width(), y))
        if chg is not None:
            c = small.render(f"{chg:+.2f}%", True, GREEN if chg >= 0 else RED)
            surf.blit(c, (r.right - PAD - c.get_width(), y))
        y += 18
    age = int((time.time() - ticker.updated) / 60)
    surf.blit(small.render(f"updated {age} min ago" if age else "updated just now", True, DIM), (r.x + PAD, y))
    return r.bottom
