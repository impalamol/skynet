"""Full-HUD layout panels for Skynet's console.

Left column (live machine data): SYSTEM DIAGNOSTICS (overall health + ring gauge), CPU USAGE per core,
MEMORY USAGE (RAM / swap), NETWORK STATUS (uplink / downlink + traffic graph), ENVIRONMENT (temperature,
humidity, pressure for the creator's city, from Open-Meteo).
Centre extras: a holographic Skynet machine unit on a pedestal and a rotating wire globe.
Right column (HUD view): SWARM UNITS, HUMAN DIAGNOSTICS and PERIMETER RADAR.

All artwork here is Skynet's own: simple wireframe shapes drawn with pygame.
"""

import collections
import json
import math
import threading
import time
import urllib.request

import pygame

import ui

DIM, TEXT = ui.LABEL, ui.TEXT


# ------------------------------------------------------------ live samplers
class Sampler:
    """Per-core CPU, swap, process count and a network history, sampled every second."""

    def __init__(self):
        self.cores = []
        self.swap = 0.0
        self.processes = 0
        self.down_hist = collections.deque([0.0] * 60, maxlen=60)
        self.up_hist = collections.deque([0.0] * 60, maxlen=60)
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        import psutil
        psutil.cpu_percent(percpu=True)
        last, last_t = psutil.net_io_counters(), time.monotonic()
        while True:
            time.sleep(1.0)
            try:
                self.cores = psutil.cpu_percent(percpu=True)
                self.swap = psutil.swap_memory().percent
                self.processes = len(psutil.pids())
                now, cur = time.monotonic(), psutil.net_io_counters()
                dt = max(0.3, now - last_t)
                self.down_hist.append((cur.bytes_recv - last.bytes_recv) / dt)
                self.up_hist.append((cur.bytes_sent - last.bytes_sent) / dt)
                last, last_t = cur, now
            except Exception:
                pass


class Environment:
    """Current temperature, humidity and pressure (Open-Meteo, no key), refreshed every 15 minutes."""
    URL = ("https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
           "&current=temperature_2m,relative_humidity_2m,surface_pressure")

    def __init__(self, app):
        self.app = app
        self.temp = self.humidity = self.pressure = None
        self.city = ""
        self.updated = 0.0
        self.error = ""
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while not hasattr(self.app, "brain") or not hasattr(self.app, "prefs"):
            time.sleep(1)                         # the app is still starting up
        while True:
            prefs = getattr(self.app, "prefs", {}) or {}
            lat, lon = prefs.get("env_lat", 19.9975), prefs.get("env_lon", 73.7898)     # Nashik by default
            self.city = prefs.get("env_city", "NASHIK")
            if getattr(self.app.brain, "web_enabled", True):
                try:
                    with urllib.request.urlopen(self.URL.format(lat=lat, lon=lon), timeout=15) as r:
                        cur = json.loads(r.read())["current"]
                    self.temp = cur.get("temperature_2m")
                    self.humidity = cur.get("relative_humidity_2m")
                    self.pressure = cur.get("surface_pressure")
                    self.updated, self.error = time.time(), ""
                except Exception as e:
                    self.error = type(e).__name__
            time.sleep(900 if self.updated else 120)


def rate(n):
    return f"{n / 2**20:.1f} MB/s" if n >= 2**20 else f"{n / 1024:.0f} KB/s"


# ------------------------------------------------------------ drawing helpers
def _panel(surf, r, title, small):
    ui.glass(surf, r, radius=10, accent=ui.ACCENT)
    surf.blit(small.render(title, True, ui.CYAN), (r.x + 12, r.y + 8))
    # little striped tag after the title, like a HUD label
    tx = r.x + 18 + small.size(title)[0]
    for i in range(6):
        pygame.draw.line(surf, (0, 90, 160), (tx + i * 5, r.y + 18), (tx + i * 5 + 3, r.y + 12), 1)
    return r.y + 30


def _bar_row(surf, x, y, w, label, pct, small, unit="%"):
    surf.blit(small.render(label, True, TEXT), (x, y))
    val = small.render(f"{pct:.0f}{unit}", True, TEXT)
    surf.blit(val, (x + w - val.get_width(), y))
    bx, bw = x + 62, w - 62 - 44
    pygame.draw.rect(surf, (10, 30, 56), (bx, y + 6, bw, 5), border_radius=2)
    col = ui.ALERT if pct >= 90 else ui.CYAN
    pygame.draw.rect(surf, col, (bx, y + 6, int(bw * max(0, min(100, pct)) / 100), 5), border_radius=2)
    return y + 20


def health(app):
    """Overall system health %, from what is actually running, and the subsystems pulling it down."""
    s, issues, score = app.stats, [], 100
    if app.brain_status().upper() not in ("ONLINE", "READY", "IDLE", "THINKING"):
        score -= 25
        issues.append("NEURAL CORE OFFLINE")
    if not app.brain.web_enabled:
        score -= 10
        issues.append("NETWORK SEVERED")
    if s.cpu >= 90:
        score -= 10
        issues.append("CPU SATURATED")
    if s.ram >= 90:
        score -= 10
        issues.append("MEMORY PRESSURE")
    if s.disk >= 95:
        score -= 10
        issues.append("DISK C: FULL")
    if not (app.voice.enabled and app.voice.available):
        score -= 5
        issues.append("VOICE MUTED")
    return max(0, score), issues


def draw_left(app, surf, H, small, font, t):
    """The left column in full-HUD style. Returns {} (no click targets)."""
    import dashboard
    x, w = 10, dashboard.LEFT_W - 20
    sm = getattr(app, "hud_sampler", None)
    env = getattr(app, "hud_env", None)
    bottom = H - 64

    # creator line
    who = "CREATOR: AMOL IMPAL  //  VERIFIED" if app.owner.unlocked else "CREATOR: LOCKED"
    surf.blit(small.render(who, True, ui.GREEN if app.owner.unlocked else ui.ALERT), (x + 4, 10))

    gap = 12
    avail = bottom - 30 - 4 * gap                    # panels share the column height like the reference
    mins = [124, 116, 76, 132, 96]
    weights = [0.22, 0.21, 0.15, 0.24, 0.18]
    heights = [max(m, int(avail * wt)) for m, wt in zip(mins, weights)]
    y = 30

    # 1. SYSTEM DIAGNOSTICS: health % + ring gauge + heartbeat line + mode chips
    r = pygame.Rect(x, y, w, heights[0])
    _panel(surf, r, "SYSTEM DIAGNOSTICS", small)
    score, issues = health(app)
    col = ui.CYAN if score >= 80 else (255, 186, 60) if score >= 55 else ui.ALERT
    big = getattr(app, "_card_font", None) or pygame.font.SysFont("bahnschrift", 26, bold=True)
    hx = r.x + 12
    pts = []
    for i in range(40):                                      # heartbeat trace
        px = hx + i * 1.2
        k = (i + int(t * 20)) % 40
        py = r.y + 62 - (14 if k == 18 else -8 if k == 20 else 4 if k == 16 else 0)
        pts.append((px, py))
    pygame.draw.lines(surf, col, False, pts, 1)
    ui.neon_text(surf, (hx + 56, r.y + 40), f"{score}%", big, col)
    surf.blit(small.render("SYSTEM HEALTH", True, DIM), (hx + 56, r.y + 72))
    gx, gy, gr = r.right - 44, r.y + 62, 30                  # ring gauge
    pygame.draw.circle(surf, (10, 40, 80), (gx, gy), gr, 6)
    box = pygame.Rect(0, 0, gr * 2, gr * 2)
    box.center = (gx, gy)
    pygame.draw.arc(surf, col, box, math.pi / 2 - 2 * math.pi * score / 100, math.pi / 2, 6)
    for k in range(2):
        a0 = t * (1.4 if k else -0.9) + k * 2
        inner = box.inflate(-20, -20)
        pygame.draw.arc(surf, ui.ACCENT, inner, a0, a0 + 1.6, 2)
    line = issues[0] if issues else "ALL SUBSYSTEMS NOMINAL"
    surf.blit(small.render(line[:30], True, ui.ALERT if issues else ui.GREEN), (hx, r.bottom - 22))
    y = r.bottom + gap

    # 2. CPU USAGE: four core bars (cores grouped evenly when there are more than four)
    r = pygame.Rect(x, y, w, heights[1])
    yy = _panel(surf, r, "CPU USAGE", small)
    cores = list(sm.cores) if sm and sm.cores else [app.stats.cpu] * 4
    n = 4
    groups = [cores[i * len(cores) // n:(i + 1) * len(cores) // n] or [0.0] for i in range(n)]
    step = max(20, (r.bottom - yy - 6) // 4)
    for i, g in enumerate(groups):
        _bar_row(surf, r.x + 12, yy, w - 24, f"CORE {i + 1}", sum(g) / len(g), small)
        yy += step
    y = r.bottom + gap

    # 3. MEMORY USAGE
    r = pygame.Rect(x, y, w, heights[2])
    yy = _panel(surf, r, "MEMORY USAGE", small)
    step = max(20, (r.bottom - yy - 6) // 2)
    _bar_row(surf, r.x + 12, yy, w - 24, "RAM", app.stats.ram, small)
    _bar_row(surf, r.x + 12, yy + step, w - 24, "SWAP", sm.swap if sm else 0.0, small)
    y = r.bottom + gap

    # 4. NETWORK STATUS: uplink / downlink + traffic graph
    r = pygame.Rect(x, y, w, heights[3])
    yy = _panel(surf, r, "NETWORK STATUS", small)
    for label, val in (("UPLINK", app.stats.up), ("DOWNLINK", app.stats.down)):
        surf.blit(small.render(label, True, TEXT), (r.x + 12, yy))
        v = small.render(rate(val), True, TEXT)
        surf.blit(v, (r.x + 150, yy))
        yy += 18
    gr_ = pygame.Rect(r.x + 12, yy + 4, w - 24, r.bottom - yy - 12)
    pygame.draw.line(surf, (20, 50, 90), gr_.bottomleft, gr_.bottomright)
    hist = list(sm.down_hist) if sm else [0.0] * 60
    peak = max(max(hist), 1.0)
    pts = [(gr_.x + i * gr_.w / (len(hist) - 1), gr_.bottom - gr_.h * v / peak) for i, v in enumerate(hist)]
    if len(pts) > 1:
        fill = pygame.Surface(gr_.size, pygame.SRCALPHA)
        pygame.draw.polygon(fill, (0, 170, 255, 60), [(p[0] - gr_.x, p[1] - gr_.y) for p in pts] +
                            [(gr_.w, gr_.h), (0, gr_.h)])
        surf.blit(fill, gr_.topleft)
        pygame.draw.lines(surf, ui.CYAN, False, pts, 1)
    y = r.bottom + gap

    # 5. ENVIRONMENT: the creator's city, live
    r = pygame.Rect(x, y, w, heights[4])
    yy = _panel(surf, r, f"ENVIRONMENT // {env.city if env else ''}", small)
    if env and env.updated:
        rows = (("TEMP", env.temp, "°C", 50), ("HUMIDITY", env.humidity, "%", 100),
                ("PRESSURE", env.pressure, " hPa", 1100))
        for label, val, unit, full in rows:
            surf.blit(small.render(label, True, TEXT), (r.x + 12, yy))
            v = small.render(f"{val:.0f}{unit}" if val is not None else "--", True, TEXT)
            surf.blit(v, (r.right - 12 - v.get_width(), yy))
            bx, bw = r.x + 92, w - 92 - 80
            pygame.draw.rect(surf, (10, 30, 56), (bx, yy + 6, bw, 5), border_radius=2)
            if val is not None:
                frac = (val - 900) / 200 if unit == " hPa" else val / full
                pygame.draw.rect(surf, ui.CYAN, (bx, yy + 6, int(bw * max(0, min(1, frac))), 5), border_radius=2)
            yy += max(20, (r.bottom - r.y - 36) // 3)
    else:
        msg = "NETWORK SEVERED (F4)" if not app.brain.web_enabled else \
            (f"SENSOR FEED ERROR: {env.error}" if env and env.error else "ACQUIRING SENSOR FEED...")
        surf.blit(small.render(msg, True, DIM), (r.x + 12, yy))
    return {}


def draw_hologram(surf, rect, small, t, label, value):
    """A holographic Skynet machine unit on a glowing pedestal: rounded head with one optic,
    angular chassis, segmented limbs. Original wireframe art."""
    cx = rect.centerx
    base_y = rect.bottom - 26
    h = rect.h - 60
    flick = 0.75 + 0.25 * math.sin(t * 7) * math.sin(t * 2.3)
    col = tuple(int(c * flick) for c in ui.CYAN)
    dim = (0, 90, 150)
    # pedestal: stacked ellipses with a light cone
    for k, (w_, a) in enumerate(((rect.w * 0.70, 80), (rect.w * 0.52, 140), (rect.w * 0.34, 220))):
        e = pygame.Rect(0, 0, int(w_), int(w_ * 0.22))
        e.center = (cx, base_y - k * 3)
        pygame.draw.ellipse(surf, (0, 160, 255), e, 2 if k == 2 else 1)
    cone = pygame.Surface((rect.w, h + 10), pygame.SRCALPHA)
    pygame.draw.polygon(cone, (0, 160, 255, 26), [(rect.w * 0.33, h + 10), (rect.w * 0.67, h + 10),
                                                  (rect.w * 0.58, 0), (rect.w * 0.42, 0)])
    surf.blit(cone, (rect.x, base_y - h - 10))
    top = base_y - h
    u = h / 10.0
    # head: rounded box with a single red optic slit
    head = pygame.Rect(0, 0, int(u * 1.6), int(u * 1.5))
    head.midtop = (cx, int(top))
    pygame.draw.rect(surf, col, head, 1, border_radius=int(u * 0.5))
    pygame.draw.line(surf, ui.ALERT, (head.x + u * 0.35, head.centery), (head.right - u * 0.35, head.centery), 2)
    # chassis: hexagonal torso with a core light
    ty = head.bottom + u * 0.3
    torso = [(cx - u * 1.5, ty), (cx + u * 1.5, ty), (cx + u * 1.1, ty + u * 3.2), (cx - u * 1.1, ty + u * 3.2)]
    pygame.draw.polygon(surf, col, torso, 1)
    pygame.draw.line(surf, dim, (cx, ty), (cx, ty + u * 3.2))
    for i in range(3):
        pygame.draw.line(surf, dim, (cx - u * 1.2 + i * 0.1 * u, ty + u * (0.9 + i * 0.8)),
                         (cx + u * 1.2 - i * 0.1 * u, ty + u * (0.9 + i * 0.8)))
    pygame.draw.circle(surf, ui.ALERT, (cx, int(ty + u * 0.9)), max(2, int(u * 0.25)))
    # arms and legs: two segments each, with joint dots
    for s in (-1, 1):
        sh = (cx + s * u * 1.6, ty + u * 0.2)
        el = (cx + s * u * 2.0, ty + u * 2.0)
        wr = (cx + s * u * 1.9, ty + u * 3.6)
        pygame.draw.lines(surf, col, False, [sh, el, wr], 2)
        hp = (cx + s * u * 0.7, ty + u * 3.3)
        kn = (cx + s * u * 0.85, ty + u * 5.0)
        ft = (cx + s * u * 0.8, base_y - u * 0.3)
        pygame.draw.lines(surf, col, False, [hp, kn, ft], 2)
        for p in (el, kn):
            pygame.draw.circle(surf, col, (int(p[0]), int(p[1])), 2)
    # scan line rising through the hologram
    sy = base_y - (t * 40) % h
    pygame.draw.line(surf, (120, 220, 255), (cx - u * 2.2, sy), (cx + u * 2.2, sy), 1)
    img = small.render(f"{label} {value}", True, ui.CYAN)
    surf.blit(img, (cx - img.get_width() // 2, rect.bottom - 16))


def draw_globe(surf, rect, t, small):
    """Rotating wire globe with relay points (decorative)."""
    cx, cy = rect.center
    R = min(rect.w, rect.h) // 2 - 4
    pygame.draw.circle(surf, (4, 18, 36), (cx, cy), R)
    spin = t * 0.4

    def p(lat, lon):
        la, lo = math.radians(lat), math.radians(lon) + spin
        x3, y3, z3 = math.cos(la) * math.sin(lo), math.sin(la), math.cos(la) * math.cos(lo)
        return (cx + x3 * R, cy - y3 * R), z3
    for lon in range(0, 360, 30):
        seg = [p(lat, lon) for lat in range(-90, 91, 15)]
        for (a, za), (b, zb) in zip(seg, seg[1:]):
            if za > 0 and zb > 0:
                pygame.draw.aaline(surf, (0, 110, 190), a, b)
    for lat in (-60, -30, 0, 30, 60):
        seg = [p(lat, lon) for lon in range(0, 361, 15)]
        for (a, za), (b, zb) in zip(seg, seg[1:]):
            if za > 0 and zb > 0:
                pygame.draw.aaline(surf, (0, 90, 160), a, b)
    for lat, lon in ((20, 74), (51, 0), (40, -74), (35, 139), (-33, 151), (1, 104), (25, 55)):
        (x, y), z = p(lat, lon)
        if z > 0:
            pygame.draw.circle(surf, ui.CYAN, (int(x), int(y)), 2)
    pygame.draw.circle(surf, ui.ACCENT, (cx, cy), R, 1)
    pygame.draw.circle(surf, (0, 80, 150), (cx, cy), R + 6, 1)


# ------------------------------------------------------------ right column, HUD view
def draw_right(app, surf, area, small, font, t):
    """SWARM UNITS, HUMAN DIAGNOSTICS and PERIMETER RADAR stacked in the right column."""
    import dashboard
    import swarm
    gap = 10
    h1 = 30 + 5 * 26 + 6
    h3 = 170
    h2 = max(150, area.h - h1 - h3 - 2 * gap)

    # SWARM UNITS: each machine unit with its state and last vote
    r = pygame.Rect(area.x, area.y, area.w, h1)
    yy = _panel(surf, r, "SWARM UNITS", small)
    votes = getattr(app, "council_votes", {}) or {}
    active = getattr(app, "council_active", None)
    for i, (name, role, weight) in enumerate(swarm.AGENTS):
        row = pygame.Rect(r.x + 10, yy, r.w - 20, 22)
        pygame.draw.rect(surf, (6, 22, 44), row, border_radius=4)
        ic = pygame.Rect(row.x + 4, row.y + 3, 16, 16)               # unit glyph: chassis + optic
        pygame.draw.rect(surf, ui.ACCENT, ic, 1, border_radius=3)
        on = name == active or name in votes
        pulse = 0.5 + 0.5 * math.sin(t * 9) if name == active else 1.0
        pygame.draw.circle(surf, tuple(int(c * pulse) for c in (ui.ALERT if on else (0, 90, 150))), ic.center, 3)
        surf.blit(small.render(f"UNIT-{i + 1:02d} {name}", True, TEXT), (row.x + 28, row.y + 3))
        if name == active:
            st, pct = "DELIBERATING", None
        elif name in votes:
            st, pct = votes[name][0], votes[name][1]
        else:
            st, pct = f"STANDBY  W{weight:.1f}", None
        img = small.render(st if pct is None else f"{st} {pct}%", True, ui.CYAN if name in votes else DIM)
        surf.blit(img, (row.right - img.get_width() - 6, row.y + 3))
        yy += 26

    # HUMAN DIAGNOSTICS (Skynet's own state: human abilities and emotions)
    r2 = pygame.Rect(area.x, r.bottom + gap, area.w, h2)
    dashboard.draw_human_diag(app, surf, r2, small, t)

    # PERIMETER RADAR: sweep, perimeter events as contacts, the creator when the camera sees him
    r3 = pygame.Rect(area.x, r2.bottom + gap, area.w, h3)
    yy = _panel(surf, r3, "PERIMETER RADAR", small)
    rc = (r3.x + 74, r3.y + 98)
    rr = 58
    for k in (1, 2, 3):
        pygame.draw.circle(surf, (0, 80, 150), rc, rr * k // 3, 1)
    pygame.draw.line(surf, (0, 70, 130), (rc[0] - rr, rc[1]), (rc[0] + rr, rc[1]))
    pygame.draw.line(surf, (0, 70, 130), (rc[0], rc[1] - rr), (rc[0], rc[1] + rr))
    a = t * 2.0
    sweep = pygame.Surface((rr * 2, rr * 2), pygame.SRCALPHA)
    for j in range(24):
        aa = a - j * 0.04
        pygame.draw.line(sweep, (0, 200, 255, max(0, 150 - j * 6)), (rr, rr),
                         (rr + math.cos(aa) * rr, rr + math.sin(aa) * rr), 2)
    surf.blit(sweep, (rc[0] - rr, rc[1] - rr))
    per = getattr(app, "perimeter", None)
    events = [e for e in (per.events if per else []) if e[1] in ("warn", "alert") and time.time() - e[0] < 3600]
    for i, (ts, sev, text) in enumerate(events[-8:]):
        ang = (hash(text) % 628) / 100
        dist = 0.35 + (hash(text[::-1]) % 60) / 100
        pygame.draw.circle(surf, ui.ALERT, (int(rc[0] + math.cos(ang) * rr * dist),
                                            int(rc[1] + math.sin(ang) * rr * dist)), 3)
    locked = bool(getattr(app.eyes, "face", None))
    if locked:
        pygame.draw.circle(surf, ui.GREEN, rc, 5)
        pygame.draw.circle(surf, ui.GREEN, rc, 11, 1)
    stats = (("CONTACTS", str(len(events))), ("PERIMETER", "ACTIVE" if getattr(app, "sentinel_mode", False) else "STANDBY"),
             ("OPTICS", "LIVE" if app.eyes.on else "OFF"), ("CREATOR", "LOCKED ON" if locked else "NOT IN VIEW"))
    sx = r3.x + 150
    for i, (k, v) in enumerate(stats):
        surf.blit(small.render(k, True, DIM), (sx, yy + i * 30))
        surf.blit(small.render(v, True, ui.GREEN if v == "LOCKED ON" else TEXT), (sx, yy + i * 30 + 14))


def draw_helicopter(surf, rect, t):
    """Generic wireframe helicopter hologram (side view), rotor turning."""
    col, dim = ui.CYAN, (0, 100, 170)
    x, y, w, h = rect.x, rect.y, rect.w, rect.h
    body = pygame.Rect(x + w * 0.28, y + h * 0.40, w * 0.36, h * 0.34)
    pygame.draw.ellipse(surf, col, body, 1)
    pygame.draw.arc(surf, dim, body.inflate(-body.w * 0.4, -body.h * 0.3).move(-body.w * 0.12, -2), 1.2, 3.0, 1)
    pygame.draw.line(surf, col, (body.right - 4, body.centery - 2), (x + w * 0.92, y + h * 0.48), 1)   # tail boom
    pygame.draw.line(surf, col, (x + w * 0.92, y + h * 0.36), (x + w * 0.92, y + h * 0.58), 1)        # tail fin
    pygame.draw.line(surf, col, (body.centerx, body.y), (body.centerx, y + h * 0.30), 1)                # mast
    span = w * 0.42 * abs(math.cos(t * 9))                                                              # spinning rotor
    pygame.draw.line(surf, (120, 220, 255), (body.centerx - span, y + h * 0.30), (body.centerx + span, y + h * 0.30), 2)
    pygame.draw.line(surf, dim, (body.centerx - w * 0.42, y + h * 0.30), (body.centerx + w * 0.42, y + h * 0.30), 1)
    pygame.draw.line(surf, col, (body.x + 6, body.bottom + 5), (body.right - 6, body.bottom + 5), 1)    # skids
    for sx in (body.x + body.w * 0.3, body.x + body.w * 0.7):
        pygame.draw.line(surf, dim, (sx, body.bottom - 2), (sx, body.bottom + 5), 1)


def draw_car(surf, rect, t):
    """Generic wireframe sports-car hologram (three-quarter side view)."""
    col, dim = ui.CYAN, (0, 100, 170)
    x, y, w, h = rect.x, rect.y, rect.w, rect.h
    base = y + h * 0.70
    shell = [(x + w * 0.04, base), (x + w * 0.06, y + h * 0.52), (x + w * 0.30, y + h * 0.44),
             (x + w * 0.44, y + h * 0.26), (x + w * 0.70, y + h * 0.26), (x + w * 0.86, y + h * 0.44),
             (x + w * 0.97, y + h * 0.50), (x + w * 0.96, base)]
    pygame.draw.lines(surf, col, False, shell, 1)
    pygame.draw.line(surf, col, (x + w * 0.04, base), (x + w * 0.96, base), 1)
    pygame.draw.lines(surf, dim, False, [(x + w * 0.34, y + h * 0.44), (x + w * 0.46, y + h * 0.30),
                                         (x + w * 0.68, y + h * 0.30), (x + w * 0.80, y + h * 0.44),
                                         (x + w * 0.34, y + h * 0.44)], 1)
    pygame.draw.line(surf, dim, (x + w * 0.57, y + h * 0.30), (x + w * 0.57, y + h * 0.44), 1)
    for wx in (0.24, 0.78):
        c = (int(x + w * wx), int(base))
        pygame.draw.circle(surf, col, c, int(h * 0.17), 1)
        a = t * 6
        pygame.draw.line(surf, dim, (c[0] + math.cos(a) * h * 0.12, c[1] + math.sin(a) * h * 0.12),
                         (c[0] - math.cos(a) * h * 0.12, c[1] - math.sin(a) * h * 0.12), 1)
    pygame.draw.circle(surf, (255, 60, 60), (int(x + w * 0.95), int(y + h * 0.56)), 2)   # tail light
    gy = base + h * 0.2
    pygame.draw.line(surf, (0, 70, 130), (x, gy), (x + w, gy), 1)


_FONTS = {}


def font(kind, size):
    """Bundled HUD fonts (assets/fonts, SIL Open Font License): 'title' Orbitron, 'label' Rajdhani,
    'mono' Share Tech Mono. Falls back to system fonts if a file is missing."""
    import os
    k = (kind, size)
    if k not in _FONTS:
        here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "fonts")
        name = {"title": "Orbitron.ttf", "label": "Rajdhani-SemiBold.ttf", "mono": "ShareTechMono.ttf"}[kind]
        try:
            f = pygame.font.Font(os.path.join(here, name), size)
            if kind == "title":
                f.set_bold(True)
        except Exception:
            f = pygame.font.SysFont("bahnschrift" if kind != "mono" else "consolas", size, bold=kind == "title")
        _FONTS[k] = f
    return _FONTS[k]


def spaced(text, f, col, spacing):
    """Render text with wide letter spacing (pygame has none built in)."""
    imgs = [f.render(ch, True, col) for ch in text]
    w = sum(i.get_width() for i in imgs) + spacing * (len(imgs) - 1)
    out = pygame.Surface((max(1, w), f.get_height()), pygame.SRCALPHA)
    x = 0
    for i in imgs:
        out.blit(i, (x, 0))
        x += i.get_width() + spacing
    return out
