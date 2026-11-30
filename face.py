"""Skynet's face: a faceted machine mask with red optics, drawn in code with pygame.

Everything is procedural (no image files). Bright parts are drawn onto an
"emissive" layer that is added to the screen twice: once sharp, once blurred,
which gives the glow.
"""

import math
import random

import pygame

# ---------------------------------------------------------------- palette
BG = (4, 6, 9)
STATE_TINT = {
    "idle": (255, 38, 34),
    "speaking": (255, 52, 40),
    "thinking": (255, 120, 40),
    "listening": (255, 186, 60),
}

# ---------------------------------------------------------------- geometry
# (x, y, depth). Depth controls parallax when the head turns: the outline moves
# a little, the features in front move more, which reads as a 3D turn.
_OUT_R = [(0, -262), (105, -245), (178, -190), (210, -95), (205, 10),
          (180, 95), (140, 175), (75, 238), (0, 262)]
_INNER_R = {"f0": (0, -160), "fR": (110, -140), "bR": (150, -60), "cR": (140, 50),
            "n1": (0, -60), "n0": (0, 5), "mR": (90, 120), "jR": (60, 190), "ch": (0, 200)}
_TRIS_R = [("o0", "o1", "f0"), ("o1", "fR", "f0"), ("o1", "o2", "fR"), ("o2", "o3", "fR"),
           ("fR", "o3", "bR"), ("o3", "o4", "bR"), ("bR", "o4", "cR"), ("o4", "o5", "cR"),
           ("cR", "o5", "o6"), ("cR", "o6", "mR"), ("o6", "o7", "mR"), ("mR", "o7", "jR"),
           ("o7", "o8", "jR"), ("jR", "o8", "ch"), ("f0", "fR", "n1"), ("fR", "bR", "n1"),
           ("n1", "bR", "n0"), ("bR", "cR", "n0"), ("n0", "cR", "mR"), ("n0", "mR", "jR"),
           ("n0", "jR", "ch")]


def _build_mesh():
    nodes = {}
    for i, (x, y) in enumerate(_OUT_R):
        nodes[f"o{i}"] = (x, y, 0.35)
        if x:
            nodes[f"o{i}L"] = (-x, y, 0.35)
    for k, (x, y) in _INNER_R.items():
        nodes[k] = (x, y, 0.8)
        if x:
            nodes[k.replace("R", "L")] = (-x, y, 0.8)

    def mirror(name):
        if name.startswith("o"):
            return name + "L" if nodes[name][0] else name
        return name.replace("R", "L") if "R" in name else name

    tris = list(_TRIS_R) + [tuple(mirror(n) for n in t) for t in _TRIS_R]
    outline = [f"o{i}" for i in range(len(_OUT_R))] + \
              [f"o{i}L" for i in range(len(_OUT_R) - 2, 0, -1)]
    return nodes, tris, outline


NODES, TRIS, OUTLINE = _build_mesh()
HEX = "0123456789ABCDEF"


def _ease(cur, target, k):
    return cur + (target - cur) * k


class Face:
    def __init__(self):
        self.state = "idle"
        self.look = [0.0, 0.0]          # eased head turn, -1..1
        self.look_target = [0.0, 0.0]
        self.gaze = [0.0, 0.0]          # eased eye direction, -1..1
        self.gaze_target = [0.0, 0.0]
        self.mouth = 0.0                # eased mouth opening 0..1
        self.mouth_target = 0.0
        self.blink = 0.0
        self._next_blink = 2.5
        self._blink_t = -1.0
        self._wander_t = 0.0
        self.alert = 0.0                # flash when a human is detected
        self.emotion = 0.0              # eased expression: -1 anger .. 0 neutral .. +1 happy smile
        self.emotion_target = 0.0
        self._emotion_until = 0.0
        self._clock = 0.0
        self.tint = list(STATE_TINT["idle"])
        self._rain = []
        self._rain_size = None
        self._glyphs = {}
        self._font = None
        self._emissive = None

    # ------------------------------------------------------------ inputs
    def set_state(self, state):
        self.state = state

    def look_at(self, nx, ny):
        """Point head and eyes toward a normalized position (-1..1)."""
        self.look_target = [max(-1, min(1, nx)), max(-1, min(1, ny))]
        self.gaze_target = list(self.look_target)
        self._wander_t = 4.0

    def flash(self):
        self.alert = 1.0

    def emote(self, kind, secs=6.0):
        """Show an expression for a while: 'happy' (smile), 'angry', or 'neutral'."""
        self.emotion_target = {"happy": 1.0, "angry": -1.0}.get(kind, 0.0)
        self._emotion_until = self._clock + secs

    # ------------------------------------------------------------ update
    def update(self, dt, t):
        self._clock = t
        if self._emotion_until and t >= self._emotion_until:
            self.emotion_target, self._emotion_until = 0.0, 0.0
        self.emotion = _ease(self.emotion, self.emotion_target, min(1, dt * 5))
        tgt = STATE_TINT.get(self.state, STATE_TINT["idle"])
        if self.emotion > 0:              # smiling: optics warm toward amber
            tgt = tuple(c + (w - c) * self.emotion * 0.6 for c, w in zip(tgt, (255, 120, 70)))
        elif self.emotion < 0:            # anger: deep, saturated red
            tgt = tuple(c + (w - c) * -self.emotion for c, w in zip(tgt, (255, 0, 0)))
        self.tint = [_ease(c, g, min(1, dt * 4)) for c, g in zip(self.tint, tgt)]

        self._wander_t -= dt
        if self._wander_t <= 0:  # nobody to follow: scan the room
            self.gaze_target = [random.uniform(-0.8, 0.8), random.uniform(-0.4, 0.4)]
            self.look_target = [self.gaze_target[0] * 0.5, self.gaze_target[1] * 0.4]
            self._wander_t = random.uniform(1.5, 3.5)
        for i in range(2):
            self.look[i] = _ease(self.look[i], self.look_target[i], min(1, dt * 3))
            self.gaze[i] = _ease(self.gaze[i], self.gaze_target[i], min(1, dt * 9))
        self.mouth = _ease(self.mouth, self.mouth_target, min(1, dt * 18))
        self.alert = max(0.0, self.alert - dt * 0.8)

        # blink: shutter closes and reopens over 0.16 s
        if t >= self._next_blink and self._blink_t < 0:
            self._blink_t = 0.0
        if self._blink_t >= 0:
            self._blink_t += dt
            p = self._blink_t / 0.16
            self.blink = math.sin(min(1, p) * math.pi)
            if p >= 1:
                self._blink_t = -1.0
                self.blink = 0.0
                self._next_blink = t + random.uniform(2.5, 6.0)

    # ------------------------------------------------------------ drawing helpers
    def _font_for(self, size):
        if self._font is None or self._font.get_height() != size:
            self._font = pygame.font.SysFont("consolas", size)
        return self._font

    def _glyph(self, ch, color, size):
        key = (ch, color, size)
        if key not in self._glyphs:
            self._glyphs[key] = pygame.font.SysFont("consolas", size, bold=True).render(ch, True, color)
        return self._glyphs[key]

    # ------------------------------------------------------------ main draw
    def draw(self, surf, rect, t):
        W, H = surf.get_size()
        if self._emissive is None or self._emissive.get_size() != (W, H):
            self._emissive = pygame.Surface((W, H))
        em = self._emissive
        em.fill((0, 0, 0))

        s = min(rect.w / 760, rect.h / 760)
        cx, cy = rect.centerx, rect.centery - 10 * s
        lx, ly = self.look
        tint = tuple(int(c) for c in self.tint)
        dim = tuple(int(c * 0.35) for c in tint)

        def P(x, y, depth=1.0):
            # project a face-space point, adding parallax from the head turn
            return (cx + (x * (1 - abs(lx) * 0.08 * depth) + lx * 26 * depth) * s,
                    cy + (y + ly * 16 * depth) * s)

        def N(name):
            x, y, d = NODES[name]
            return P(x, y, d)

        self._draw_backdrop(surf, rect, s, t, tint)
        self._draw_hud_rings(em, cx, cy, s, t, tint, dim)

        # head: faceted fill, shaded by head turn so one side catches light
        for tri in TRIS:
            pts = [N(n) for n in tri]
            mx = sum(NODES[n][0] for n in tri) / 3
            my = sum(NODES[n][1] for n in tri) / 3
            light = 0.5 + 0.5 * math.tanh((-mx / 120) * (0.4 + lx) - my / 500)
            g = int(14 + 22 * light)
            pygame.draw.polygon(surf, (g + 4, g, g + 2), pts)
            pygame.draw.aalines(surf, (g + 22, g + 10, g + 12), True, pts)
        outline = [N(n) for n in OUTLINE]
        pygame.draw.aalines(em, tint, True, outline)
        pygame.draw.lines(em, dim, True, outline, max(2, int(4 * s)))

        self._draw_scanline(em, P, s, t, dim)
        self._draw_circuits(em, P, s, t, tint)

        # brows: angled plates that frown while thinking
        frown = {"thinking": 1.0, "listening": -0.4}.get(self.state, 0.3)
        frown += -self.emotion * 1.3 if self.emotion < 0 else -self.emotion * 0.8   # anger: hard V; smile: lifted
        for side in (-1, 1):
            inner = (side * 30, -88 + frown * 12)
            outer = (side * 140, -112 - frown * 4)
            pts = [P(*inner), P(*outer), P(outer[0] - side * 10, outer[1] + 14),
                   P(inner[0] + side * 6, inner[1] + 12)]
            pygame.draw.polygon(surf, (40, 34, 36), pts)
            pygame.draw.aalines(em, dim, True, pts)

        self._draw_eyes(surf, em, P, s, t, tint)
        self._draw_nose(surf, em, P, s, dim)
        self._draw_mouth(surf, em, P, s, t, tint)

        # forehead sensor: a diamond that pulses with the state
        pulse = 0.55 + 0.45 * math.sin(t * (6 if self.state == "thinking" else 2.2))
        fx, fy = P(0, -150)
        r = 9 * s
        diamond = [(fx, fy - r * 1.6), (fx + r, fy), (fx, fy + r * 1.6), (fx - r, fy)]
        pygame.draw.polygon(em, tuple(int(c * pulse) for c in tint), diamond)

        # compose glow: sharp emissive + two blurred copies
        surf.blit(em, (0, 0), special_flags=pygame.BLEND_ADD)
        for f in (4, 12):
            small = pygame.transform.smoothscale(em, (max(1, W // f), max(1, H // f)))
            surf.blit(pygame.transform.smoothscale(small, (W, H)), (0, 0), special_flags=pygame.BLEND_ADD)

        self._draw_mouth_grille(surf, P, s)

        if self.alert > 0:
            a = int(70 * self.alert)
            pygame.draw.rect(surf, (a, 0, 0), rect, max(2, int(6 * s)))

    # ------------------------------------------------------------ parts
    def _draw_backdrop(self, surf, rect, s, t, tint):
        # perspective floor grid
        hy = rect.y + rect.h * 0.74
        vx = rect.centerx
        col = (34, 6, 8)
        for i in range(-12, 13):
            pygame.draw.line(surf, col, (vx + i * 18 * s, hy), (vx + i * 160 * s, rect.bottom))
        off = (t * 0.35) % 1
        for j in range(10):
            p = ((j + off) / 10) ** 2
            y = hy + p * (rect.bottom - hy)
            pygame.draw.line(surf, col, (rect.x, y), (rect.right, y))

        # falling hex columns
        size = max(10, int(13 * s))
        if self._rain_size != (rect.w, rect.h, size):
            self._rain_size = (rect.w, rect.h, size)
            cols = max(8, int(rect.w / (size * 2.2)))
            self._rain = [{"x": rect.x + (i + 0.5) * rect.w / cols,
                           "y": random.uniform(0, rect.h), "v": random.uniform(20, 70),
                           "n": random.randint(4, 12), "seed": random.random()} for i in range(cols)]
        speed = 2.5 if self.state == "thinking" else 1.0
        for c in self._rain:
            c["y"] = (c["y"] + c["v"] * speed / 60) % (rect.h + c["n"] * size)
            for k in range(c["n"]):
                y = rect.y + c["y"] - k * size
                if rect.y <= y < rect.bottom:
                    ch = HEX[int((c["seed"] * 997 + k * 31 + t * 3) % 16)]
                    shade = 70 if k == 0 else max(14, 44 - k * 4)
                    surf.blit(self._glyph(ch, (shade, int(shade * 0.15), int(shade * 0.15)), size), (c["x"], y))

    def _draw_hud_rings(self, em, cx, cy, s, t, tint, dim):
        spin = {"thinking": 2.5, "listening": 1.6}.get(self.state, 1.0)
        R = 318 * s
        box = pygame.Rect(0, 0, R * 2, R * 2)
        box.center = (cx, cy)
        for k in range(6):  # rotating arc segments
            a0 = t * 0.4 * spin + k * math.pi / 3
            pygame.draw.arc(em, dim, box, a0, a0 + 0.62, max(1, int(3 * s)))
        R2 = 342 * s
        box2 = pygame.Rect(0, 0, R2 * 2, R2 * 2)
        box2.center = (cx, cy)
        for k in range(3):
            a0 = -t * 0.25 * spin + k * 2 * math.pi / 3
            pygame.draw.arc(em, tuple(int(c * 0.6) for c in tint), box2, a0, a0 + 0.35, max(1, int(2 * s)))
        for k in range(72):  # tick marks
            a = k * math.pi / 36
            r0 = (355 if k % 6 else 348) * s
            r1 = 362 * s
            col = (60, 10, 10) if k % 6 else dim
            pygame.draw.line(em, col, (cx + math.cos(a) * r0, cy + math.sin(a) * r0),
                             (cx + math.cos(a) * r1, cy + math.sin(a) * r1))
        # radar sweep
        a = t * 1.1 * spin
        pygame.draw.aaline(em, tuple(int(c * 0.5) for c in tint),
                           (cx + math.cos(a) * 300 * s, cy + math.sin(a) * 300 * s),
                           (cx + math.cos(a) * 366 * s, cy + math.sin(a) * 366 * s))

    def _half_width(self, y):
        pts = _OUT_R
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if y0 <= y <= y1:
                return x0 + (x1 - x0) * (y - y0) / max(1, y1 - y0)
        return 0

    def _draw_scanline(self, em, P, s, t, dim):
        y = -262 + ((t * 130) % 524)
        hw = self._half_width(y) * 0.96
        if hw > 4:
            pygame.draw.line(em, (dim[0] // 2, 6, 6), P(-hw, y, 0.5), P(hw, y, 0.5), max(1, int(2 * s)))

    def _draw_circuits(self, em, P, s, t, tint):
        paths = [[(-120, -10), (-150, 20), (-150, 80), (-120, 110)],
                 [(-60, 60), (-70, 90), (-110, 100), (-120, 160)],
                 [(-30, -200), (-60, -215), (-110, -215)]]
        for side in (1, -1):
            for i, path in enumerate(paths):
                pts = [P(x * side, y, 0.8) for x, y in path]
                pygame.draw.aalines(em, (70, 12, 12), False, pts)
                # a pulse of light travelling along each trace
                u = (t * 0.6 + i * 0.37 + (0.5 if side < 0 else 0)) % 1
                seg = u * (len(pts) - 1)
                k = min(int(seg), len(pts) - 2)
                f = seg - k
                px = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * f
                py = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * f
                pygame.draw.circle(em, tint, (px, py), max(1.5, 2.5 * s))

    def _draw_eyes(self, surf, em, P, s, t, tint):
        squint = {"thinking": 0.7, "listening": 1.15}.get(self.state, 1.0)
        squint *= 1 + min(0.0, self.emotion) * 0.45          # anger narrows the optics
        open_ = max(0.04, (1 - self.blink) * squint)
        a, b = 62, 18 * open_
        lower = 1 - max(0.0, self.emotion) * 0.65            # smile: lower lid rises (happy squint)
        for side in (-1, 1):
            ex, ey = side * 84, -52
            # angular slit, inner corner lower: a cold, focused look
            raw = [(-a, 0), (-a * 0.55, -b), (a * 0.7, -b * 0.9), (a, 0), (a * 0.55, b * lower),
                   (-a * 0.7, b * 0.9 * lower)]
            pts = []
            for x, y in raw:
                x *= side
                y += -x * side * 0.16  # inner corner (toward the nose) sits lower
                pts.append(P(ex + x, ey + y))
            pygame.draw.polygon(surf, (2, 2, 3), pts)

            # optic contents, masked to the slit shape
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            bx, by = int(min(xs)) - 2, int(min(ys)) - 2
            bw, bh = int(max(xs)) - bx + 4, int(max(ys)) - by + 4
            if bw < 2 or bh < 2:
                continue
            eye = pygame.Surface((bw, bh))
            eye.fill((0, 0, 0))
            gx = P(ex + self.gaze[0] * 22, ey + self.gaze[1] * 7)
            ox, oy = gx[0] - bx, gx[1] - by
            pygame.draw.circle(eye, tuple(int(c * 0.25) for c in tint), (ox, oy), 30 * s)
            for k in range(3):  # rotating iris segments
                r = 21 * s
                box = pygame.Rect(0, 0, r * 2, r * 2)
                box.center = (ox, oy)
                a0 = t * (3 if self.state == "thinking" else 1.2) * side + k * 2.1
                pygame.draw.arc(eye, tint, box, a0, a0 + 1.2, max(1, int(2 * s)))
            pygame.draw.circle(eye, tint, (ox, oy), 10 * s)
            pygame.draw.circle(eye, (255, 220, 200), (ox, oy), 4 * s)
            mask = pygame.Surface((bw, bh))
            mask.fill((0, 0, 0))
            pygame.draw.polygon(mask, (255, 255, 255), [(x - bx, y - by) for x, y in pts])
            eye.blit(mask, (0, 0), special_flags=pygame.BLEND_MULT)
            em.blit(eye, (bx, by), special_flags=pygame.BLEND_ADD)
            pygame.draw.aalines(em, tuple(int(c * 0.6) for c in tint), True, pts)

    def _draw_nose(self, surf, em, P, s, dim):
        pygame.draw.aaline(surf, (60, 50, 52), P(0, -60), P(0, 10))
        for side in (-1, 1):
            vent = [P(side * 8, 22), P(side * 22, 34), P(side * 20, 40), P(side * 6, 30)]
            pygame.draw.polygon(surf, (3, 3, 4), vent)
            pygame.draw.aalines(em, (50, 8, 8), True, vent)

    def _mouth_rect(self, P, s):
        h = 12 + self.mouth * 46
        x0, y0 = P(-86, 132 - h / 2)
        x1, y1 = P(86, 132 + h / 2)
        return pygame.Rect(int(x0), int(y0), int(x1 - x0), max(2, int(y1 - y0)))

    def _curve(self, u, s):
        """Vertical offset of the mouth at u (0..1 across): smile lifts the corners, anger drops them."""
        return -self.emotion * 20 * s * (2 * u - 1) ** 2

    def _draw_mouth(self, surf, em, P, s, t, tint):
        r = self._mouth_rect(P, s)
        n = 24
        top = [(r.x + i / n * r.w, r.y + self._curve(i / n, s)) for i in range(n + 1)]
        bottom = [(r.x + i / n * r.w, r.bottom + self._curve(i / n, s)) for i in range(n, -1, -1)]
        shape = top + bottom
        pygame.draw.polygon(surf, (2, 2, 3), shape)
        pygame.draw.lines(em, tuple(int(c * 0.45) for c in tint), True, shape, max(1, int(2 * s)))
        # voice waveform inside the slot, following the mouth's curve
        amp = (1.5 + self.mouth * (r.h / 2 - 2)) if self.state == "speaking" else 1.0 + math.sin(t * 2) * 0.6
        pts = []
        n = 48
        for i in range(n + 1):
            u = i / n
            env = math.sin(u * math.pi)
            y = (math.sin(u * 19 + t * 21) * 0.6 + math.sin(u * 41 - t * 33) * 0.4) * amp * env
            pts.append((r.x + u * r.w, r.centery + y + self._curve(u, s)))
        pygame.draw.lines(em, tint, False, pts, max(1, int(2 * s)))

    def _draw_mouth_grille(self, surf, P, s):
        r = self._mouth_rect(P, s)
        step = max(6, int(11 * s))
        for x in range(r.x + step, r.right - 2, step):
            off = self._curve((x - r.x) / max(1, r.w), s)
            pygame.draw.line(surf, (22, 18, 20), (x, r.y + 2 + off), (x, r.bottom - 3 + off), max(1, int(2 * s)))
