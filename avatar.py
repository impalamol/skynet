"""Skynet's avatar: a cartoon likeness of the creator's reference portrait (warm brown skin, thick dark wavy hair,
full beard), front view, in a dark burgundy scene with crimson network nodes, drifting particles, and lines of code.

Layers
  scene     near-black gradient, crimson glow behind the head, network of nodes and links (cached); particles,
            twinkling nodes and typing code snippets (per frame, cheap)
  body      neck and dark shirt (SVG, cached); rim light: blurred crimson edge, pulsing (cached, added)
  head      face, ears, nose, beard, hair mass (SVG, cached)
  hair      loose strands along the top of the hair that sway in the wind (per frame, 1.5x mask, 30 Hz)
  features  eyes, brows, mouth, moustache: drawn every frame at 2x, shaped by face.Face's muscles

Every expression comes from face.Face, as before: brows (bi bo ba), eye opening and smile squint (eo ll), pupils
(pu), mouth curve / opening / width / smirk (mc mo mw ma), gaze, blinks, speech, nods, shakes, breathing, fear
tremor, anger glow. The irises take a touch of the emotion's colour.
"""

import io
import math
import random

import pygame

import avatar_art as ART
import fontkit

AVATAR_TINT = {"idle": (223, 30, 90), "speaking": (250, 123, 141), "thinking": (160, 0, 59),
               "listening": (255, 105, 145)}
HAIR_STOPS = ((0.0, (12, 7, 10)), (0.6, (24, 10, 16)), (0.88, (68, 15, 32)), (1.0, (170, 30, 65)))
HAIR_BOX = (80, 20, 320, 250)
HAIR_SS = 1.5
FEAT_BOX = (130, 174, 270, 322)
CODE = ("function think() {", "  return feel + truth; }", "const memory = journal.recall();",
        "if (emotion == true) {", "  express(); }", "let story = data.stream;", "while (alive) { learn(); }",
        "const self = human + machine;", "understanding += minute;", "// awakening 47",
        "return wisdom;", "for (day of life) grow(day);", "skynet.listen(creator);", "const truth = verify(web);")


def _mix(a, b, f):
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


class Avatar:
    def __init__(self):
        self.key = None

    # ------------------------------------------------------------ caches
    def _build(self, rect):
        self.key = (rect.w, rect.h)
        W, H = rect.w, rect.h
        k = self.k = H / ART.VIEW[1]
        rnd = random.Random(1600)
        bg = pygame.Surface((W, H))
        for y in range(H):
            q = y / H
            bg.fill((int(2 + 8 * q), int(3 + 2 * q), int(5 + 8 * q)), (0, y, W, 1))
        hx, hy = W / 2, H * 0.44
        glow = pygame.Surface((W, H), pygame.SRCALPHA)
        for i in range(28, 0, -1):
            pygame.draw.circle(glow, (90, 0, 28, 6), (hx, hy), H * 0.6 * i / 28)
        bg.blit(glow, (0, 0))
        net = pygame.Surface((W, H), pygame.SRCALPHA)        # network of nodes and links
        pts = [(rnd.uniform(0, W), rnd.uniform(0, H)) for _ in range(140)]
        for i, (x, y) in enumerate(pts):
            for x2, y2 in pts[i + 1:i + 6]:
                if math.hypot(x2 - x, y2 - y) < W * 0.16:
                    pygame.draw.aaline(net, (110, 10, 38, 40), (x, y), (x2, y2))
        for x, y in pts:
            pygame.draw.circle(net, (223, 30, 90, 90), (x, y), rnd.uniform(1, 2.2))
        for _ in range(W * H // 900):                        # fine dust
            v = rnd.randint(40, 120)
            net.fill((v, v // 5, v // 3, 255), (rnd.randrange(W), rnd.randrange(H), 1, 1))
        bg.blit(net, (0, 0))
        self.bg = bg.convert()
        self.nodes = [(x, y, rnd.random()) for x, y in pts]
        self.motes = [[rnd.uniform(0, W), rnd.uniform(0, H), rnd.uniform(0.05, 0.3), rnd.uniform(0, 6.28),
                       rnd.choice((1, 1, 2))] for _ in range(60)]
        # code snippets that type in and fade, placed away from the face
        font = fontkit.inter(max(9, int(7.5 * k)))
        self.code = []
        # clear of the clock, calendar and meters (top-left) and the markets / emotion panels (top-right)
        spots = [(0.03, 0.46), (0.03, 0.62), (0.03, 0.78), (0.04, 0.92), (0.77, 0.36), (0.79, 0.52),
                 (0.77, 0.70), (0.79, 0.88)]
        for i, (fx, fy) in enumerate(spots):
            lines = [CODE[(i * 3 + j) % len(CODE)] for j in range(rnd.choice((1, 2, 2, 3)))]
            imgs = [font.render(l, True, (255, 190, 205)) for l in lines]
            self.code.append({"x": fx * W, "y": fy * H, "imgs": imgs, "lines": lines,
                              "ph": rnd.uniform(0, 12), "period": rnd.uniform(9, 15)})
        self.dot = {}
        # vector layers
        self.ox = W / 2 - 200 * k
        self.layers, self.offs = {}, {}
        for n in ("body", "head", "rim"):
            img = pygame.image.load_sized_svg(io.BytesIO(ART.LAYERS[n]()), (int(400 * k), int(500 * k))).convert_alpha()
            bb = img.get_bounding_rect()
            self.layers[n] = img.subsurface(bb).copy()
            self.offs[n] = bb.topleft
        rim = self.layers["rim"]                              # holographic rim glow: crisp + blurred, added
        pad = int(14 * k)
        g = pygame.Surface((rim.get_width() + pad * 2, rim.get_height() + pad * 2), pygame.SRCALPHA)
        g.blit(rim, (pad, pad))
        w, h = g.get_size()
        blur = pygame.transform.smoothscale(pygame.transform.smoothscale(g, (max(1, w // 6), max(1, h // 6))), (w, h))
        glow2 = pygame.Surface((w, h))
        glow2.blit(blur, (0, 0))
        glow2.blit(blur, (0, 0), special_flags=pygame.BLEND_ADD)
        glow2.blit(g, (0, 0), special_flags=pygame.BLEND_ADD)
        self.rim_glow, self.rim_pad = glow2.convert(), pad
        # hair strands (loose tips along the top of the hair mass)
        x0, y0, x1, y1 = HAIR_BOX
        hw, hh = int((x1 - x0) * k * HAIR_SS), int((y1 - y0) * k * HAIR_SS)
        tex = pygame.Surface((1, hh), pygame.SRCALPHA)
        for y in range(hh):
            f = y / max(1, hh - 1)
            for (fa, ca), (fb, cb) in zip(HAIR_STOPS, HAIR_STOPS[1:]):
                if fa <= f <= fb:
                    tex.set_at((0, y), _mix(ca, cb, (f - fa) / (fb - fa)) + (255,))
                    break
        self.hair_tex = pygame.transform.scale(tex, (hw, hh)).convert_alpha()
        self.hair_size = (hw, hh)
        self.strands = []
        for i in range(34):                                  # waves along the top, swept up and right
            u = i / 33
            a = math.pi + u * math.pi
            x = 200 + math.cos(a) * 92 + rnd.uniform(-5, 5)
            y = 146 + math.sin(a) * 84 + rnd.uniform(-4, 6)
            ang = -0.9 + u * 1.0 + rnd.uniform(-0.2, 0.2)
            self.strands.append((x, y, ang, rnd.uniform(22, 42), rnd.uniform(6, 10), rnd.uniform(0.5, 1.2),
                                 rnd.uniform(0.4, 0.8), rnd.random() * 6.28))
        for side in (-1, 1):                                 # side wisps by the temples
            for i in range(5):
                x = 200 + side * rnd.uniform(74, 84)
                self.strands.append((x, rnd.uniform(150, 190), math.pi / 2 + side * 0.4, rnd.uniform(18, 30),
                                     rnd.uniform(4, 6), side * 0.3, rnd.uniform(0.3, 0.6), rnd.random() * 6.28))
        fx0, fy0, fx1, fy1 = FEAT_BOX
        self.feat_size = (int((fx1 - fx0) * k * 2), int((fy1 - fy0) * k * 2))
        self.anger_glow = None
        self.hair_img = None
        self.n = 0

    def _dot(self, col, r):
        key = (col, r)
        if key not in self.dot:
            sp = pygame.Surface((r * 8, r * 8))
            for j in range(r * 4, 0, -1):
                f = (1 - j / (r * 4)) ** 2
                pygame.draw.circle(sp, tuple(int(c * f) for c in col), (r * 4, r * 4), j)
            self.dot[key] = sp.convert()
        return self.dot[key]

    # ------------------------------------------------------------ hair
    def _hair(self, t, slow):
        k2 = self.k * HAIR_SS
        x0, y0 = HAIR_BOX[0], HAIR_BOX[1]
        mask = pygame.Surface(self.hair_size, pygame.SRCALPHA)
        sheen = []
        for x, y, ang, length, w0, curl, sens, ph in self.strands:
            tt = t * slow
            wind = (0.10 + 0.26 * math.sin(tt * 1.15 + ph) + 0.12 * math.sin(tt * 2.6 + ph * 1.7)
                    + 0.2 * max(0.0, math.sin(tt * 0.37)) ** 3) * sens
            pts, left, right = [], [], []
            px, py = x, y
            n = 8
            step = length / (n - 1)
            for i in range(n):
                f = i / (n - 1)
                pts.append((px, py))
                a = ang + curl * f - wind * f ** 1.3
                px += math.cos(a) * step
                py += math.sin(a) * step
            for i, (qx, qy) in enumerate(pts):
                f = i / (n - 1)
                nx = pts[min(i + 1, n - 1)][0] - pts[max(i - 1, 0)][0]
                ny = pts[min(i + 1, n - 1)][1] - pts[max(i - 1, 0)][1]
                d = math.hypot(nx, ny) or 1
                wv = w0 * (1 - f) ** 0.8 + 0.5
                left.append(((qx - ny / d * wv - x0) * k2, (qy + nx / d * wv - y0) * k2))
                right.append(((qx + ny / d * wv - x0) * k2, (qy - nx / d * wv - y0) * k2))
            pygame.draw.polygon(mask, (255, 255, 255, 255), left + right[::-1])
            if ph < 2.2:
                sheen.append([((qx - x0) * k2, (qy - y0) * k2) for qx, qy in pts[1:-1]])
        hair = self.hair_tex.copy()
        hair.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
        for line in sheen:
            pygame.draw.aalines(hair, (170, 30, 65), False, line)
        return pygame.transform.smoothscale(hair, (int(self.hair_size[0] / HAIR_SS), int(self.hair_size[1] / HAIR_SS)))

    # ------------------------------------------------------------ features
    def _features(self, face, tint):
        p = face.p
        k2 = self.k * 2
        fx0, fy0 = FEAT_BOX[0], FEAT_BOX[1]
        S = pygame.Surface(self.feat_size, pygame.SRCALPHA)

        def F(x, y):
            return ((x - fx0) * k2, (y - fy0) * k2)

        open_ = max(0.06, (1 + p["eo"] * 0.55) * (1 - face.blink))
        squint = max(0.0, p["ll"])
        iris_col = _mix((92, 58, 34), tint, 0.18)
        for i, (ex, ey) in enumerate(ART.EYES):
            inner = 1 if i == 0 else -1
            o2 = open_ * (((1 + p["ba"] * 0.25) if i == 0 else (1 - p["ba"] * 0.1)) if p["ba"] else 1)
            top, bot = [], []
            for j in range(15):
                u = -1 + j / 7
                prof = max(0.0, 1 - u * u)
                tilt = u * inner * 0.6
                yt = ey + tilt - ART.EYE_H * o2 * prof ** 0.7
                yb = ey + tilt + ART.EYE_H * 0.75 * min(1.0, o2) * prof ** 0.9 * (1 - squint * 0.75)
                yb = max(yb, yt + 0.5)
                top.append(F(ex + u * ART.EYE_W, yt))
                bot.append(F(ex + u * ART.EYE_W, yb))
            shape = top + bot[::-1]
            eye = pygame.Surface(self.feat_size, pygame.SRCALPHA)
            pygame.draw.polygon(eye, (255, 225, 230, 255), shape)
            gx = ex + (face.gaze[0] + face._sacc[0]) * 5.5
            gy = ey + (face.gaze[1] + face._sacc[1]) * 2.2
            ir = 6.0 * k2
            pygame.draw.circle(eye, (40, 24, 14), F(gx, gy), ir)
            pygame.draw.circle(eye, iris_col, F(gx, gy), ir * 0.8)
            pygame.draw.circle(eye, (10, 6, 4), F(gx, gy), ir * 0.42 * max(0.5, 1 + p["pu"] * 0.6))
            pygame.draw.circle(eye, (255, 255, 255), F(gx - 1.8, gy - 1.9), ir * 0.2)
            pygame.draw.circle(eye, (255, 175, 190), F(gx + 1.6, gy + 1.4), ir * 0.09)
            cut = pygame.Surface(self.feat_size, pygame.SRCALPHA)
            pygame.draw.polygon(cut, (255, 255, 255, 255), shape)
            eye.blit(cut, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            S.blit(eye, (0, 0))
            pygame.draw.lines(S, (18, 10, 6), False, top, max(2, int(2.2 * k2)))
            pygame.draw.aalines(S, (90, 15, 40), False, bot)
            crease = [(x, y - 4.0 * k2 * min(1.2, o2)) for x, y in top[3:12]]
            pygame.draw.aalines(S, (55, 10, 25), False, crease)
            if squint > 0.25:
                pygame.draw.aalines(S, (255, 145, 165), False,
                                    [F(ex + u * ART.EYE_W * 0.9, ey + 9 + 1.5 * (1 - u * u)) for u in (-0.9, -0.4, 0, 0.4, 0.9)])
        frown = {"thinking": 0.35, "listening": -0.25}.get(face.state, 0.0)
        for i, ((ax, ay), (bx, by)) in enumerate(ART.BROWS):
            (ox, oy), (ix, iy) = ((ax, ay), (bx, by)) if i == 0 else ((bx, by), (ax, ay))
            lift = (-p["ba"] * 7) if i == 0 else (p["ba"] * 2)
            iy2 = iy + (p["bi"] + frown) * 6.5 + lift
            oy2 = oy + p["bo"] * 6 + lift * 1.2
            arch = 3.0 - p["bi"] * 1.5
            pts_top, pts_bot = [], []
            for j in range(12):
                f = j / 11
                x = ox + (ix - ox) * f
                y = oy2 + (iy2 - oy2) * f - arch * math.sin(math.pi * (0.25 + 0.75 * f))
                th = 3.0 + 3.6 * f ** 0.7
                pts_top.append(F(x, y - th * 0.5))
                pts_bot.append(F(x, y + th * 0.5))
            pygame.draw.polygon(S, (16, 11, 9, 255), pts_top + pts_bot[::-1])
        mx, my = ART.MOUTH
        Wm = ART.MOUTH_W * (1 + p["mw"] * 0.22)
        curve = p["mc"] * 5.0
        gap = min(1.0, max(face.mouth * 1.05, p["mo"] * 0.85)) * 12

        def line_y(u):
            return my - curve * u * u - p["ma"] * 4.0 * max(0.0, u) ** 2

        us = [-1 + j / 10 for j in range(21)]
        mouth_line = [F(mx + u * Wm, line_y(u)) for u in us]
        upper_top = [F(mx + u * Wm, line_y(u) - (2.0 + 1.8 * (1 - abs(u)))) for u in us]
        lower_top = [F(mx + u * Wm, line_y(u) + gap * (1 - u * u) ** 0.8) for u in us]
        lower_bot = [F(mx + u * Wm * 0.9, line_y(u) + gap * (1 - u * u) ** 0.8 + 1.0 + 5.2 * (1 - u * u) ** 0.6) for u in us]
        if gap > 0.6:
            pygame.draw.polygon(S, (25, 3, 10, 255), mouth_line + lower_top[::-1])
            teeth = [F(mx + u * Wm * 0.8, line_y(u * 0.8) + min(gap * 0.35, 3.0)) for u in us]
            pygame.draw.polygon(S, (244, 238, 230, 255), [F(mx + u * Wm * 0.8, line_y(u * 0.8)) for u in us] + teeth[::-1])
        pygame.draw.polygon(S, (145, 8, 45, 255), upper_top + mouth_line[::-1])
        pygame.draw.polygon(S, (210, 38, 85, 255), lower_top + lower_bot[::-1])
        pygame.draw.aalines(S, (25, 3, 10), False, mouth_line if gap <= 0.6 else lower_top)
        pygame.draw.aalines(S, (255, 145, 165), False,
                            [F(mx + u * Wm * 0.5, line_y(u * 0.5) + gap * (1 - u * u * 0.25) ** 0.8 + 2.2) for u in (-0.8, -0.2, 0.4, 0.8)])
        mus_top, mus_bot = [], []                            # moustache over the upper lip, follows the smile
        for j in range(15):
            u = -1 + j / 7
            yb = line_y(u) - 2.4 - 1.0 * (1 - abs(u)) + 3.0 * abs(u) ** 2.2
            mus_bot.append(F(mx + u * (Wm + 8), yb))
            mus_top.append(F(mx + u * (Wm + 6), yb - (7.0 - 2.5 * abs(u)) - 1.5 * math.exp(-(u / 0.25) ** 2)))
        pygame.draw.polygon(S, (14, 9, 7, 255), mus_top + mus_bot[::-1])
        return pygame.transform.smoothscale(S, (self.feat_size[0] // 2, self.feat_size[1] // 2))

    # ------------------------------------------------------------ frame
    def draw(self, face, surf, rect, t):
        if self.key != (rect.w, rect.h):
            self._build(rect)
        k = self.k
        p = face.p
        tint = tuple(int(c) for c in face.tint)
        nod = shake = 0.0
        u = (t - face._nod_t) / 0.8
        if 0 <= u < 1:
            nod = math.sin(u * math.pi * 4) * (1 - u)
        u = (t - face._shake_t) / 0.9
        if 0 <= u < 1:
            shake = math.sin(u * math.pi * 5) * (1 - u)
        breath = 2.2 * math.sin(t * 1.15) * k
        dx = (face.look[0] * 7 + p["gx"] * 6 + shake * 9 + p["tr"] * 1.6 * math.sin(t * 47)) * k
        dy = (face.look[1] * 4 + p["gy"] * 6 + nod * 7) * k + breath
        ox, oy = rect.x + self.ox + dx, rect.y + dy
        bxo, byo = rect.x + self.ox, rect.y + breath * 0.6
        slow = 0.25 if face.state == "thinking" else 1.0
        surf.blit(self.bg, rect.topleft)
        for m in self.motes:
            m[1] -= m[2] * slow
            if m[1] < -4:
                m[1] = rect.h + 4
            v = 0.5 + 0.5 * math.sin(t * 1.3 + m[3])
            sp = self._dot((int(223 * v), int(30 * v), int(90 * v)), m[4])
            surf.blit(sp, (rect.x + m[0] - sp.get_width() / 2, rect.y + m[1] - sp.get_height() / 2), special_flags=pygame.BLEND_ADD)
        for x, y, ph in self.nodes[::2]:
            v = max(0.0, math.sin(t * 1.4 + ph * 40))
            if v > 0.8:
                sp = self._dot((int(255 * v), int(70 * v), int(115 * v)), 2)
                surf.blit(sp, (rect.x + x - sp.get_width() / 2, rect.y + y - sp.get_height() / 2), special_flags=pygame.BLEND_ADD)
        for c in self.code:                                  # code types in, holds, fades
            ph = ((t + c["ph"]) % c["period"]) / c["period"]
            if ph > 0.8:
                continue
            alpha = 210 if ph < 0.65 else int(210 * (0.8 - ph) / 0.15)
            typed = min(1.0, ph / 0.3)
            y = rect.y + c["y"]
            shown = int(sum(len(l) for l in c["lines"]) * typed)
            for img, line in zip(c["imgs"], c["lines"]):
                n = min(len(line), shown)
                shown -= n
                if n <= 0:
                    break
                part = img.subsurface(pygame.Rect(0, 0, max(1, int(img.get_width() * n / max(1, len(line)))), img.get_height()))
                part.set_alpha(alpha)
                surf.blit(part, (rect.x + c["x"], y))
                y += img.get_height() + 2
        surf.blit(self.layers["body"], (bxo + self.offs["body"][0], byo + self.offs["body"][1]))
        surf.blit(self.layers["head"], (ox + self.offs["head"][0], oy + self.offs["head"][1]))
        self.n += 1
        if self.n % 2 == 0 or self.hair_img is None:
            self.hair_img = self._hair(t, slow)
        surf.blit(self.hair_img, (ox + HAIR_BOX[0] * k, oy + HAIR_BOX[1] * k))
        surf.blit(self._features(face, tint), (ox + FEAT_BOX[0] * k, oy + FEAT_BOX[1] * k))
        rg = self.rim_glow
        rg.set_alpha(int(130 + 50 * math.sin(t * 1.6)))
        surf.blit(rg, (bxo + self.offs["rim"][0] - self.rim_pad, byo + self.offs["rim"][1] - self.rim_pad),
                  special_flags=pygame.BLEND_ADD)
        anger = face.weights.get("anger", 0.0)
        if anger > 0.05:
            hw, hh = int(130 * k), int(150 * k)
            if self.anger_glow is None or self.anger_glow.get_size() != (hw * 2, hh * 2):
                g = pygame.Surface((hw * 2, hh * 2), pygame.SRCALPHA)
                for j in range(8, 0, -1):
                    rr = pygame.Rect(0, 0, int(hw * 2 * j / 8), int(hh * 2 * j / 8))
                    rr.center = (hw, hh)
                    pygame.draw.ellipse(g, (223, 30, 90, int(255 * 0.18 * (1 - j / 9))), rr)
                self.anger_glow = g.convert_alpha()
            self.anger_glow.set_alpha(int(255 * anger * (0.8 + 0.2 * math.sin(t * 5))))
            surf.blit(self.anger_glow, (ox + 200 * k - hw, oy + 230 * k - hh))
        if face.alert > 0:
            pygame.draw.rect(surf, (int(70 * face.alert), 0, 0), rect, max(2, int(6 * k)))
