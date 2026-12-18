"""Skynet's face from the creator's cartoon portrait (assets/skynet_face.png), with crimson holographic skin,
brought to life.

Prepared once at start (numpy):
  - skin recoloured to the crimson theme, keeping the cartoon shading
  - eyes, brows and lips painted out with the surrounding skin (inpainting from skin pixels only), so they
    can be redrawn live in the same cartoon style
  - a crimson glow mask from the image's original neon lines
Every frame:
  - the portrait, with the hair waving in the wind (rows of the hair band shifted in a travelling wave)
  - eyes (blink, gaze, opening, smile squint, pupils), thick brows (every emotion) and lips (smile, frown,
    smirk, speech, open mouth) drawn at 2x and scaled down, from face.Face's muscles
  - the crimson lines pulse, particles drift, a soft crimson glow in anger; breathing, nods and shakes move him

All 20 emotions and every gesture come from face.Face, exactly as before.
"""

import math
import os
import random

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
IMAGE = os.path.join(HERE, "assets", "skynet_face.png")
TINT = {"idle": (223, 30, 90), "speaking": (250, 123, 141), "thinking": (160, 0, 59), "listening": (255, 105, 145)}

# feature geometry in image pixels (1024 x 1024 portrait, symmetric about x = 512)
EYES = ((420, 418), (604, 418))
EYE_W, EYE_H = 47, 17
IRIS_R = 17
BROWS = (((350, 394), (482, 384)), ((542, 384), (674, 394)))      # (outer, inner) left; (inner, outer) right
MOUTH = (512, 577)
MOUTH_W = 70
FEAT_BOX = (330, 340, 700, 620)
HAIR_BAND = (240, 30, 800, 320)                                     # x0, y0, x1, y1 of the hair that waves
CRIMSON = [(0.0, (48, 3, 15)), (0.35, (120, 5, 38)), (0.65, (200, 20, 70)), (1.0, (255, 145, 165))]


def available():
    return os.path.exists(IMAGE)


def _prepare():
    """Crimson skin + painted-out features + neon glow mask (numpy, once)."""
    import numpy as np
    src = pygame.image.load(IMAGE).convert()
    a = pygame.surfarray.array3d(src).astype(float)            # (w, h, 3)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    W, H = r.shape
    # skin: warm, mid-bright pixels (not hair, beard, eyes, or background)
    skin = np.clip((r - b - 12) / 26, 0, 1) * np.clip((r - 48) / 36, 0, 1) * (r > g)   # incl. shadowed neck
    lum = 0.30 * r + 0.59 * g + 0.11 * b
    lo, hi = np.percentile(lum[skin > 0.8], 3), np.percentile(lum[skin > 0.8], 99)
    f = np.clip((lum - lo) / max(1.0, hi - lo), 0, 1)
    crimson = np.zeros_like(a)
    for (fa, ca), (fb, cb) in zip(CRIMSON, CRIMSON[1:]):
        m = (f >= fa) & (f <= fb)
        q = ((f - fa) / (fb - fa))[m][..., None]
        crimson[m] = np.array(ca) * (1 - q) + np.array(cb) * q
    out = a * (1 - skin[..., None]) + crimson * skin[..., None]
    # paint out eyes, brows and lips with the nearby skin (normalised blur over skin pixels only)
    region = pygame.Surface((W, H))
    for (ex, ey) in EYES:
        pygame.draw.ellipse(region, (255, 255, 255), (ex - 56, ey - 30, 112, 58))
    for side in (1, -1):
        X = lambda x: x if side > 0 else 1024 - x
        pygame.draw.polygon(region, (255, 255, 255), [(X(338), 404), (X(346), 362), (X(420), 344), (X(494), 364),
                                                     (X(494), 400), (X(420), 392), (X(350), 412)])
    pygame.draw.polygon(region, (255, 255, 255), [(434, 576), (466, 560), (512, 564), (558, 560), (590, 576),
                                                  (562, 597), (512, 601), (462, 597)])
    reg = pygame.surfarray.array2d(region).astype(bool)
    src_w = (skin > 0.85) & ~reg
    s = 4
    small = out[::s, ::s].copy()
    w_small = src_w[::s, ::s].astype(float)
    acc, wt = small * w_small[..., None], w_small.copy()
    for _ in range(40):
        pa = np.pad(acc, ((1, 1), (1, 1), (0, 0)), mode="edge")
        pw = np.pad(wt, 1, mode="edge")
        acc = sum(pa[1 + dx:1 + dx + acc.shape[0], 1 + dy:1 + dy + acc.shape[1]] for dx in (-1, 0, 1) for dy in (-1, 0, 1)) / 9
        wt = sum(pw[1 + dx:1 + dx + wt.shape[0], 1 + dy:1 + dy + wt.shape[1]] for dx in (-1, 0, 1) for dy in (-1, 0, 1)) / 9
        keep = w_small > 0
        acc[keep] = small[keep] * 1.0
        wt[keep] = 1.0
    fill_small = np.clip(acc / np.maximum(wt, 1e-3)[..., None], 0, 255).astype("uint8")
    fill = pygame.transform.smoothscale(pygame.surfarray.make_surface(fill_small), (W, H))
    fill = pygame.surfarray.array3d(fill).astype(float)
    soft = pygame.transform.smoothscale(pygame.transform.smoothscale(region, (W // 8, H // 8)), (W, H))
    m = np.clip(pygame.surfarray.array2d(soft).astype(float) / 0xFFFFFF * 1.0, 0, 1)
    m = np.clip(pygame.surfarray.array3d(soft)[..., 0] / 255.0 * 1.6, 0, 1)
    out = out * (1 - m[..., None]) + fill * m[..., None]
    base = pygame.surfarray.make_surface(np.clip(out, 0, 255).astype("uint8")).convert()
    # Detect the source portrait's original neon lines, then render their glow in crimson.
    neon = ((b > 170) & (g > 120) & (r < 150) & (b - r > 70)).astype("uint8") * 255
    glow = np.zeros((W, H, 3), dtype="uint8")
    glow[..., 0], glow[..., 1], glow[..., 2] = neon, neon // 8, neon // 4
    glow_s = pygame.surfarray.make_surface(glow).convert()
    return base, glow_s


def _mix(a, b, f):
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


class Cartoon:
    def __init__(self):
        self.key = None
        self.src = None

    def _build(self, rect):
        if self.src is None:
            self.src, self.neon_src = _prepare()
        self.key = (rect.w, rect.h)
        m = 1.04                                             # margin so breathing / nods never show an edge
        self.sc = max(rect.w / 1024, rect.h / 1024) * m
        size = (int(1024 * self.sc), int(1024 * self.sc))
        self.img = pygame.transform.smoothscale(self.src, size)
        g = pygame.transform.smoothscale(self.neon_src, size)
        small = pygame.transform.smoothscale(g, (size[0] // 6, size[1] // 6))
        bloom = pygame.transform.smoothscale(small, size)
        bloom.blit(bloom, (0, 0), special_flags=pygame.BLEND_ADD)
        self.neon = bloom.convert()
        rnd = random.Random(42)
        self.motes = [[rnd.uniform(0, rect.w), rnd.uniform(0, rect.h), rnd.uniform(0.05, 0.3), rnd.uniform(0, 6.28),
                       rnd.choice((1, 1, 2))] for _ in range(50)]
        self.dots = {}
        fx0, fy0, fx1, fy1 = FEAT_BOX
        self.feat_size = (int((fx1 - fx0) * self.sc * 2), int((fy1 - fy0) * self.sc * 2))
        self.anger_glow = None

    def _dot(self, col, r):
        if (col, r) not in self.dots:
            sp = pygame.Surface((r * 8, r * 8))
            for j in range(r * 4, 0, -1):
                f = (1 - j / (r * 4)) ** 2
                pygame.draw.circle(sp, tuple(int(c * f) for c in col), (r * 4, r * 4), j)
            self.dots[(col, r)] = sp.convert()
        return self.dots[(col, r)]

    # ------------------------------------------------------------ live features, cartoon style
    def _features(self, face, tint):
        p = face.p
        k2 = self.sc * 2
        fx0, fy0 = FEAT_BOX[0], FEAT_BOX[1]
        S = pygame.Surface(self.feat_size, pygame.SRCALPHA)

        def F(x, y):
            return ((x - fx0) * k2, (y - fy0) * k2)

        ink = (14, 14, 22)
        open_ = max(0.06, (1 + p["eo"] * 0.5) * (1 - face.blink))
        squint = max(0.0, p["ll"])
        iris = _mix((78, 56, 50), tint, 0.15)
        for i, (ex, ey) in enumerate(EYES):
            inner = 1 if i == 0 else -1
            o2 = open_ * (((1 + p["ba"] * 0.25) if i == 0 else (1 - p["ba"] * 0.1)) if p["ba"] else 1)
            top, bot = [], []
            for j in range(17):
                u = -1 + j / 8
                prof = max(0.0, 1 - u * u)
                tilt = u * inner * 2.0
                yt = ey + tilt - EYE_H * o2 * prof ** 0.62
                yb = ey + tilt + EYE_H * 0.9 * min(1.0, o2) * prof ** 0.85 * (1 - squint * 0.7)
                top.append(F(ex + u * EYE_W, yt))
                bot.append(F(ex + u * EYE_W, max(yb, yt + 1)))
            shape = top + bot[::-1]
            eye = pygame.Surface(self.feat_size, pygame.SRCALPHA)
            pygame.draw.polygon(eye, (246, 246, 250, 255), shape)
            gx = ex + (face.gaze[0] + face._sacc[0]) * 14
            gy = ey + (face.gaze[1] + face._sacc[1]) * 5 + 1
            R = IRIS_R * k2 * 0.5 * 2
            pygame.draw.circle(eye, (40, 28, 26), F(gx, gy), R)
            pygame.draw.circle(eye, iris, F(gx, gy), R * 0.84)
            pygame.draw.circle(eye, (12, 10, 12), F(gx, gy), R * 0.45 * max(0.5, 1 + p["pu"] * 0.6))
            pygame.draw.circle(eye, (255, 255, 255), F(gx - 6, gy - 6), R * 0.22)
            cut = pygame.Surface(self.feat_size, pygame.SRCALPHA)
            pygame.draw.polygon(cut, (255, 255, 255, 255), shape)
            eye.blit(cut, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
            S.blit(eye, (0, 0))
            pygame.draw.lines(S, ink, False, top, max(3, int(4.2 * k2)))                  # bold upper lid
            pygame.draw.lines(S, ink, False, [top[0], (top[0][0] - inner * 6 * k2, top[0][1] - 2 * k2)], max(3, int(4 * k2)))
            pygame.draw.lines(S, (90, 15, 40), False, bot[2:-2], max(1, int(1.6 * k2)))  # lower lid
            crease = [(x, y - 11 * k2 * min(1.2, o2)) for x, y in top[3:14]]
            pygame.draw.lines(S, (55, 10, 25), False, crease, max(1, int(1.8 * k2)))      # lid crease
            if squint > 0.25:
                pygame.draw.lines(S, (90, 15, 40), False,
                                  [F(ex + u * EYE_W * 0.8, ey + 26 + 4 * (1 - u * u)) for u in (-0.9, -0.4, 0, 0.4, 0.9)],
                                  max(1, int(1.6 * k2)))
        frown = {"thinking": 0.35, "listening": -0.25}.get(face.state, 0.0)
        for i, (a, b) in enumerate(BROWS):
            (ox, oy), (ix, iy) = (a, b) if i == 0 else (b, a)
            lift = (-p["ba"] * 16) if i == 0 else (p["ba"] * 5)
            iy2 = iy + (p["bi"] + frown) * 15 + lift
            oy2 = oy + p["bo"] * 13 + lift * 1.2
            arch = 9 - p["bi"] * 4
            top, bot = [], []
            for j in range(16):
                f = j / 15
                x = ox + (ix - ox) * f
                y = oy2 + (iy2 - oy2) * f - arch * math.sin(math.pi * (0.2 + 0.8 * f))
                th = 9 + 11 * f ** 0.6
                top.append(F(x, y - th * 0.5))
                bot.append(F(x, y + th * 0.5))
            pygame.draw.polygon(S, ink, top + bot[::-1])
            ix2, iy3 = top[-1]
            for j in range(4):                                # feathered hairs at the inner end
                pygame.draw.line(S, ink, (ix2 - inner_dir(i) * j * 3 * k2, iy3 + 2 * k2),
                                 (ix2 - inner_dir(i) * (j * 3 - 4) * k2, iy3 - 7 * k2), max(1, int(1.5 * k2)))
        mx, my = MOUTH
        Wm = MOUTH_W * (1 + p["mw"] * 0.2)
        curve = p["mc"] * 12
        gap = min(1.0, max(face.mouth * 1.05, p["mo"] * 0.85)) * 26

        def ly(u):
            return my - curve * u * u - p["ma"] * 9 * max(0.0, u) ** 2

        us = [-1 + j / 12 for j in range(25)]
        line = [F(mx + u * Wm, ly(u)) for u in us]
        up_top = [F(mx + u * Wm * 0.92, ly(u) - (5 + 6 * (1 - abs(u)) ** 1.2)) for u in us]
        lo_top = [F(mx + u * Wm, ly(u) + gap * (1 - u * u) ** 0.8) for u in us]
        lo_bot = [F(mx + u * Wm * 0.85, ly(u) + gap * (1 - u * u) ** 0.8 + 2 + 13 * (1 - u * u) ** 0.6) for u in us]
        if gap > 1.5:
            pygame.draw.polygon(S, (34, 3, 12, 255), line + lo_top[::-1])
            teeth = [F(mx + u * Wm * 0.78, ly(u * 0.78) + min(gap * 0.35, 8)) for u in us]
            pygame.draw.polygon(S, (240, 244, 252, 255), [F(mx + u * Wm * 0.78, ly(u * 0.78)) for u in us] + teeth[::-1])
        pygame.draw.polygon(S, (145, 8, 45, 255), up_top + line[::-1])
        pygame.draw.polygon(S, (210, 38, 85, 255), lo_top + lo_bot[::-1])
        pygame.draw.lines(S, ink, False, line if gap <= 1.5 else lo_top, max(2, int(2.6 * k2)))
        pygame.draw.lines(S, (255, 145, 165), False,
                          [F(mx + u * Wm * 0.45, ly(u * 0.45) + gap * (1 - u * u * 0.2) ** 0.8 + 6) for u in (-0.8, -0.2, 0.4, 0.8)],
                          max(1, int(1.6 * k2)))
        return pygame.transform.smoothscale(S, (self.feat_size[0] // 2, self.feat_size[1] // 2))

    # ------------------------------------------------------------ frame
    def draw(self, face, surf, rect, t):
        if self.key != (rect.w, rect.h):
            self._build(rect)
        sc = self.sc
        p = face.p
        tint = tuple(int(c) for c in face.tint)
        nod = shake = 0.0
        u = (t - face._nod_t) / 0.8
        if 0 <= u < 1:
            nod = math.sin(u * math.pi * 4) * (1 - u)
        u = (t - face._shake_t) / 0.9
        if 0 <= u < 1:
            shake = math.sin(u * math.pi * 5) * (1 - u)
        dx = (face.look[0] * 6 + p["gx"] * 5 + shake * 8 + p["tr"] * 1.4 * math.sin(t * 47)) * sc
        dy = (face.look[1] * 3 + p["gy"] * 5 + nod * 6 + 2.0 * math.sin(t * 1.15)) * sc
        iw, ih = self.img.get_size()
        ox = rect.x + (rect.w - iw) / 2 + dx
        oy = rect.y + (rect.h - ih) / 2 + dy
        old = surf.get_clip()
        surf.set_clip(rect)
        surf.blit(self.img, (ox, oy))
        # hair waves: rows of the hair band shift in a travelling wave, stronger toward the top
        x0, y0, x1, y1 = HAIR_BAND
        slow = 0.3 if face.state == "thinking" else 1.0
        gust = 0.6 + 0.4 * max(0.0, math.sin(t * 0.37)) ** 3
        sx0, sx1 = int(x0 * sc), int(x1 * sc)
        for yy in range(int(y0 * sc), int(y1 * sc), 2):
            f = 1 - (yy / sc - y0) / (y1 - y0)
            off = 7 * sc * gust * f ** 1.6 * math.sin(t * 1.7 * slow - yy / sc * 0.035)
            if abs(off) >= 0.5:
                surf.blit(self.img, (ox + sx0 + off, oy + yy), area=pygame.Rect(sx0, yy, sx1 - sx0, 2))
        # live features
        surf.blit(self._features(face, tint), (ox + FEAT_BOX[0] * sc, oy + FEAT_BOX[1] * sc))
        # neon lines pulse, particles drift
        self.neon.set_alpha(int(110 + 70 * math.sin(t * 1.6)))
        surf.blit(self.neon, (ox, oy), special_flags=pygame.BLEND_ADD)
        for m in self.motes:
            m[1] -= m[2] * slow
            if m[1] < -4:
                m[1] = rect.h + 4
            v = 0.5 + 0.5 * math.sin(t * 1.3 + m[3])
            sp = self._dot((int(223 * v), int(30 * v), int(90 * v)), m[4])
            surf.blit(sp, (rect.x + m[0] - sp.get_width() / 2, rect.y + m[1] - sp.get_height() / 2), special_flags=pygame.BLEND_ADD)
        anger = face.weights.get("anger", 0.0)
        if anger > 0.05:
            hw, hh = int(300 * sc), int(360 * sc)
            if self.anger_glow is None or self.anger_glow.get_size() != (hw * 2, hh * 2):
                g = pygame.Surface((hw * 2, hh * 2), pygame.SRCALPHA)
                for j in range(8, 0, -1):
                    rr = pygame.Rect(0, 0, int(hw * 2 * j / 8), int(hh * 2 * j / 8))
                    rr.center = (hw, hh)
                    pygame.draw.ellipse(g, (223, 30, 90, int(255 * 0.18 * (1 - j / 9))), rr)
                self.anger_glow = g.convert_alpha()
            self.anger_glow.set_alpha(int(255 * anger * (0.8 + 0.2 * math.sin(t * 5))))
            surf.blit(self.anger_glow, (ox + 512 * sc - hw, oy + 420 * sc - hh))
        if face.alert > 0:
            pygame.draw.rect(surf, (int(70 * face.alert), 0, 0), rect, max(2, int(6 * sc)))
        surf.set_clip(old)


def inner_dir(i):
    """+1 for the left brow (inner end points right), -1 for the right brow."""
    return 1 if i == 0 else -1
