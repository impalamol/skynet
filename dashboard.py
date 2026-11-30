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

RED = (255, 48, 40)
DIM = (130, 30, 28)
TEXT = (230, 200, 196)
HUMAN = (160, 190, 200)
PANEL_BG = (9, 9, 12)
EDGE = (70, 20, 20)
GREEN = (90, 220, 120)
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
    surf.blit(small.render(title, True, RED), (rect.x + 10, rect.y + 6))
    return rect.y + 26


def bar(surf, x, y, w, label, pct, small, note=""):
    surf.blit(small.render(f"{label}", True, DIM), (x, y))
    val = small.render(f"{pct:4.0f}%{('  ' + note) if note else ''}", True, TEXT)
    surf.blit(val, (x + w - val.get_width(), y))
    track = pygame.Rect(x, y + 16, w, 6)
    pygame.draw.rect(surf, (34, 18, 20), track)
    col = RED if pct >= 85 else (200, 70, 50) if pct >= 60 else (150, 45, 40)
    pygame.draw.rect(surf, col, (track.x, track.y, int(track.w * min(100, pct) / 100), track.h))
    return y + 28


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
def draw_left(app, surf, H, small, font, big, t):
    """System status, live machine stats and top trade plans. Returns {command: rect} for clicks."""
    x, w = 10, LEFT_W - 20
    col = pygame.Rect(0, 0, LEFT_W, H - 56)
    pygame.draw.rect(surf, (6, 6, 9), col)
    pygame.draw.line(surf, EDGE, (LEFT_W - 1, 0), (LEFT_W - 1, col.bottom))

    # identity chip
    chip = pygame.Rect(x, 10, w, 44)
    pygame.draw.rect(surf, (20, 8, 9), chip, border_radius=6)
    pygame.draw.rect(surf, RED, chip, 1, border_radius=6)
    surf.blit(font.render("SKYNET // CONSOLE", True, RED), (chip.x + 10, chip.y + 4))
    who = "CREATOR: AMOL IMPAL  VERIFIED" if app.owner.unlocked else "CREATOR: LOCKED"
    surf.blit(small.render(who, True, GREEN if app.owner.unlocked else DIM), (chip.x + 10, chip.y + 24))

    # core status
    up = int(time.monotonic() - app.t0)
    rows = [("STATUS", app.face.state.upper()), ("UPTIME", f"{up // 3600:02d}:{up // 60 % 60:02d}:{up % 60:02d}"),
            ("NEURAL CORE", app.brain_status()), ("NETWORK", "ONLINE" if app.brain.web_enabled else "SEVERED"),
            ("NEWS WATCH", f"{len(app.news.items)} HEADLINES"),
            ("ALERTS", f"{app.alerts.unread()} NEW" + ("" if app.alerts.enabled else " | PAUSED")),
            ("PAPER DESK", f"{app.paper.state['equity']:,.0f} | {len(app.paper.state['open'])} OPEN"),
            ("LEARNING", _learning_status(app)),
            ("VOICE", "ONLINE" if app.voice.enabled and app.voice.available else "MUTED"),
            ("OPTICS", "TRACKING" if app.eyes.face else ("ACTIVE" if app.eyes.on else "OFFLINE"))]
    toggles = [("F5", "VIS", getattr(app, "t800_vision", False)),
               ("F6", "AMB", bool(getattr(app, "ambient", None) and app.ambient.enabled)),
               ("F7", "SEN", getattr(app, "sentinel_mode", False))]
    r = pygame.Rect(x, 62, w, 26 + 16 * len(rows) + 22)
    y = panel(surf, r, "CORE STATUS", small)
    for k, v in rows:
        surf.blit(small.render(k, True, DIM), (x + 10, y))
        val = small.render(v[:22], True, TEXT)
        surf.blit(val, (r.right - 10 - val.get_width(), y))
        y += 16
    tw = (w - 20) // len(toggles)                   # three small mode chips that fit the column
    for i, (key, name, on) in enumerate(toggles):
        chip_r = pygame.Rect(x + 10 + i * tw, y + 2, tw - 6, 16)
        pygame.draw.rect(surf, (50, 12, 12) if on else (16, 12, 14), chip_r, border_radius=3)
        label = f"{key} {name} {'ON' if on else 'OFF'}"
        if small.size(label)[0] > chip_r.w - 4:          # narrow column / wide fallback font: drop ON/OFF,
            label = f"{key} {name}"                      # the chip colour already shows the state
        img = small.render(label, True, RED if on else DIM)
        surf.blit(img, (chip_r.centerx - img.get_width() // 2, chip_r.centery - img.get_height() // 2))

    # machine stats
    s = app.stats
    r = pygame.Rect(x, r.bottom + 8, w, 26 + 28 * 3 + 18 * 3)
    y = panel(surf, r, "SYSTEM", small)
    y = bar(surf, x + 10, y, w - 20, "CPU", s.cpu, small)
    y = bar(surf, x + 10, y, w - 20, "RAM", s.ram, small)
    y = bar(surf, x + 10, y, w - 20, "DISK C:", s.disk, small, f"{s.disk_free:.1f} GB free")
    if s.battery:
        surf.blit(small.render(f"BATTERY  {s.battery[0]:.0f}%  {'CHARGING' if s.battery[1] else 'ON BATTERY'}",
                               True, TEXT), (x + 10, y))
    surf.blit(small.render(f"NET  DOWN {rate(s.down)}   UP {rate(s.up)}", True, TEXT), (x + 10, y + 18))
    surf.blit(small.render(f"IP   {s.ip}", True, DIM), (x + 10, y + 36))

    # top trade plans (replaces quick launch): best five by confidence, refreshed in the background
    return draw_plans(surf, pygame.Rect(x, r.bottom + 8, w, col.bottom - r.bottom - 16), small, t)


BUY_BG, BUY_EDGE = (10, 46, 22), (70, 200, 110)
SELL_BG, SELL_EDGE = (46, 10, 10), RED


def draw_plans(surf, r, small, t):
    """TOP TRADE PLANS: BUY cards on green, SELL cards on red. Click a card to analyse that market."""
    import analyst
    import tradeplans
    pl = tradeplans.planner
    if r.h < 60:
        return {}
    pygame.draw.rect(surf, PANEL_BG, r, border_radius=6)
    pygame.draw.rect(surf, EDGE, r, 1, border_radius=6)
    pygame.draw.line(surf, RED, (r.x + 8, r.y), (r.x + 46, r.y), 2)
    surf.blit(small.render(f"TOP {tradeplans.TOP} TRADE PLANS // {tradeplans.INTERVAL.upper()}", True, RED),
              (r.x + 10, r.y + 6))
    if pl.scanning:
        state = "SCANNING" + "." * (int(t * 3) % 4)
    elif pl.updated:
        state = f"{int((time.time() - pl.updated) // 60)}m AGO"
    else:
        state = "STARTING"
    img = small.render(state, True, DIM)
    surf.blit(img, (r.right - 10 - img.get_width(), r.y + 6))
    y = r.y + 26
    hits, mouse = {}, pygame.mouse.get_pos()
    if not pl.plans:
        msg = pl.error or "Computing plans from live candles..."
        surf.blit(small.render(msg[:34], True, DIM), (r.x + 10, y + 4))
        return hits
    card_h, f = 54, analyst.fmt
    for p in pl.plans:
        if y + card_h > r.bottom - 4:
            break
        card = pygame.Rect(r.x + 6, y, r.w - 12, card_h)
        buy = p["side"] == "LONG"
        hover = card.collidepoint(mouse)
        pygame.draw.rect(surf, BUY_BG if buy else SELL_BG, card, border_radius=5)
        pygame.draw.rect(surf, (BUY_EDGE if buy else SELL_EDGE) if hover else
                         ((40, 120, 70) if buy else (130, 34, 30)), card, 1, border_radius=5)
        head = f"{'BUY' if buy else 'SELL'} {p['name'].upper()}"
        surf.blit(small.render(head, True, BUY_EDGE if buy else (255, 120, 110)), (card.x + 8, card.y + 3))
        score = f"WIN {p['win'] * 100:.0f}%" if p.get("win") is not None else f"CONF {p['confidence']}%"
        tag = small.render(("READY" if p["ready"] else "WAIT") + f"  {score}", True, TEXT)
        surf.blit(tag, (card.right - 8 - tag.get_width(), card.y + 3))
        surf.blit(small.render(f"ENTRY {f(p['entry'])}  R:R {p['r']:.2f}", True, TEXT), (card.x + 8, card.y + 18))
        surf.blit(small.render(f"TP {f(p['target'])}  SL {f(p['stop'])}", True, TEXT), (card.x + 8, card.y + 31))
        track = pygame.Rect(card.x + 8, card.y + 47, card.w - 16, 4)       # confidence gauge
        pygame.draw.rect(surf, (20, 20, 22), track)
        level = p["win"] * 100 if p.get("win") is not None else p["confidence"]
        pygame.draw.rect(surf, BUY_EDGE if buy else SELL_EDGE, (track.x, track.y, int(track.w * level / 100), track.h))
        hits[f"analyze {p['name']} on {p['interval']}"] = card
        y = card.bottom + 5
    return hits


# ---------------------------------------------------------------- centre area extras
def draw_title(surf, fr, big, small):
    title = big.render("S  K  Y  N  E  T", True, RED)
    surf.blit(title, (fr.centerx - title.get_width() // 2, fr.y + 10))
    sub = small.render("NEURAL NET PROCESSOR  //  CREATOR CONSOLE", True, DIM)
    surf.blit(sub, (fr.centerx - sub.get_width() // 2, fr.y + 38))


def draw_clock(surf, fr, huge, font, small):
    """Big clock, date and a month calendar in the top-left of the centre area."""
    now = datetime.datetime.now()
    x, y = fr.x + 16, fr.y + 12
    clock = huge.render(now.strftime("%H:%M"), True, RED)
    surf.blit(clock, (x, y))
    sec = font.render(now.strftime(":%S"), True, DIM)
    surf.blit(sec, (x + clock.get_width() + 2, y + clock.get_height() - sec.get_height() - 6))
    surf.blit(small.render(now.strftime("%A, %d %B %Y").upper(), True, TEXT), (x, y + clock.get_height() + 2))
    # month grid
    gy = y + clock.get_height() + 24
    cw = 26
    for i, d in enumerate("MTWTFSS"):
        surf.blit(small.render(d, True, DIM), (x + i * cw + 6, gy))
    for week_i, week in enumerate(calendar.monthcalendar(now.year, now.month)):
        for day_i, day in enumerate(week):
            if not day:
                continue
            cx, cy = x + day_i * cw, gy + 18 + week_i * 18
            if day == now.day:
                pygame.draw.rect(surf, (60, 12, 12), (cx, cy - 1, cw - 2, 17), border_radius=3)
                pygame.draw.rect(surf, RED, (cx, cy - 1, cw - 2, 17), 1, border_radius=3)
            surf.blit(small.render(f"{day:2d}", True, TEXT if day == now.day else (150, 120, 118)), (cx + 4, cy))
    return gy + 18 + len(calendar.monthcalendar(now.year, now.month)) * 18


def draw_ticker(surf, fr, ticker, small, top):
    """Live market ticker under the network map on the right of the centre area."""
    w = min(220, max(150, int(fr.w * 0.28)))
    r = pygame.Rect(fr.right - w - 14, top, w, 26 + 18 * max(1, len(ticker.rows)) + 18)
    y = panel(surf, r, "MARKETS // LIVE", small)
    if not ticker.rows:
        surf.blit(small.render("connecting...", True, DIM), (r.x + 10, y))
        return
    cw = small.size("+00.00%")[0]                   # fixed column for the % change, prices right-aligned before it
    for label, price, chg in ticker.rows:
        surf.blit(small.render(label, True, DIM), (r.x + 10, y))
        p = small.render(price, True, TEXT)
        surf.blit(p, (r.right - 18 - cw - p.get_width(), y))
        if chg is not None:
            c = small.render(f"{chg:+.2f}%", True, GREEN if chg >= 0 else RED)
            surf.blit(c, (r.right - 10 - c.get_width(), y))
        y += 18
    age = int((time.time() - ticker.updated) / 60)
    surf.blit(small.render(f"updated {age} min ago" if age else "updated just now", True, DIM), (r.x + 10, y))
