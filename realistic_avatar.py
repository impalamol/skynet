"""Photorealistic human face renderer for SKYNET.

This renderer uses a portrait as the skin/hair texture, but it is not a static-photo
replacement: the eye irises are separate textured layers driven by Face.gaze, the
lids close during Face.blink, the mouth opens from the existing phoneme-driven
Face.mouth value, brows react to expression muscles, and the portrait breathes
slightly while state/alert glows and HUD rings animate around it.

Set Face.style = "classic" to return to the original procedural machine mask.
The original face modules are also preserved under backups/old_face_before_realistic_avatar/.
"""
from __future__ import annotations

import math
import random
from pathlib import Path

import pygame

ROOT = Path(__file__).resolve().parent
ASSET_DIR = ROOT / "assets"
REALISTIC_TINT = {
    "idle": (65, 177, 255),
    "speaking": (80, 225, 255),
    "thinking": (160, 145, 255),
    "listening": (75, 235, 211),
}
STATE_GLOW = {
    "idle": (31, 135, 255),
    "speaking": (35, 215, 255),
    "thinking": (135, 105, 255),
    "listening": (40, 230, 190),
}
EMOTION_GLOW = {
    "anger": (255, 45, 70), "fear": (255, 135, 75), "sadness": (115, 90, 205),
    "joy": (90, 220, 255), "curiosity": (150, 190, 255), "surprise": (190, 220, 255),
}

# Coordinates are measured in the supplied 1254 x 1254 portrait and deliberately
# centralized here so the animated features can be tuned without editing the art.
PORTRAIT_SIZE = 1254
EYES = ((534, 448, "left"), (720, 448, "right"))
MOUTH_CENTER = (627, 650)
MOUTH_HALF_WIDTH = 77
CHIP_CENTER = (627, 319)


def _clamp(value, lo=0.0, hi=1.0):
    return max(lo, min(hi, float(value)))


def _blend(a, b, amount):
    amount = _clamp(amount)
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


class RealisticAvatar:
    """Photo-real face with lightweight, code-driven expression animation."""

    def __init__(self):
        self._key = None
        self._base = None
        self._eyes = {}
        self._lids = {}
        self._background = None
        self._feature_layer = None
        self._k = 1.0
        self._size = 0
        self._particles = []
        self._last_t = 0.0
        self._blinks = 0
        self._rng = random.Random(271828)

    def _load(self, name):
        path = ASSET_DIR / name
        image = pygame.image.load(str(path))
        try:
            return image.convert_alpha()
        except pygame.error:
            return image

    def _build(self, rect):
        self._key = (rect.w, rect.h)
        # Leave a little headroom for the holographic halo, while preserving the
        # original image's aspect ratio. On wide stages, the portrait stays centered.
        side = max(220, int(min(rect.h * 0.97, rect.w * 0.86)))
        self._size = side
        self._k = side / PORTRAIT_SIZE
        base = self._load("skynet_human_avatar_clean.png")
        self._base = pygame.transform.smoothscale(base, (side, side))
        self._eyes = {}
        self._lids = {}
        for cx, cy, name in EYES:
            eye = self._load(f"skynet_iris_{name}.png")
            eye_side = max(8, int(34 * self._k))
            self._eyes[name] = pygame.transform.smoothscale(eye, (eye_side, eye_side))
            # Keep real skin texture for the blinking lid rather than drawing a
            # flat beige oval on top of the portrait. This strip sits immediately
            # above the upper eyelid in the source portrait and is warped per frame.
            source_rect = pygame.Rect(max(0, cx - 48), max(0, cy - 18), 96, 12)
            self._lids[name] = base.subsurface(source_rect).copy()
        self._background = pygame.Surface((rect.w, rect.h), pygame.SRCALPHA)
        self._feature_layer = pygame.Surface((side, side), pygame.SRCALPHA)
        self._particles = []
        for _ in range(72):
            self._particles.append((self._rng.random(), self._rng.random(), self._rng.random() * 6.28,
                                    self._rng.uniform(0.7, 2.1)))

    def _draw_background(self, surf, rect, t, tint, alert):
        # Stage background is drawn in code (never a baked dashboard screenshot).
        bg = self._background
        bg.fill((0, 0, 0, 255))
        for y in range(rect.h):
            q = y / max(1, rect.h - 1)
            col = (int(2 + 2 * q), int(6 + 5 * q), int(12 + 12 * q), 255)
            pygame.draw.line(bg, col, (0, y), (rect.w, y))
        cx, cy = rect.w // 2, int(rect.h * 0.49)
        halo = pygame.Surface(rect.size, pygame.SRCALPHA)
        for i in range(24, 0, -1):
            radius = int(min(rect.w, rect.h) * (0.22 + i * 0.014))
            alpha = int(1.2 + 0.7 * (math.sin(t * 1.25 + i * 0.19) + 1))
            pygame.draw.circle(halo, (*tint, alpha), (cx, cy), radius, max(1, int(self._k * 2)))
        # Faint orbital arcs and scan lines give the face a futuristic stage.
        ring_r = int(min(rect.w, rect.h) * 0.43)
        r = pygame.Rect(cx - ring_r, cy - ring_r, ring_r * 2, ring_r * 2)
        pygame.draw.arc(halo, (*tint, 120), r, math.radians(202 + (t * 8) % 110), math.radians(345 + (t * 8) % 110), 2)
        pygame.draw.arc(halo, (*tint, 70), r.inflate(-int(18 * self._k), -int(18 * self._k)),
                        math.radians(8 - (t * 5) % 90), math.radians(145 - (t * 5) % 90), 1)
        for i in range(0, rect.h, max(5, int(12 * self._k))):
            alpha = 8 if (i // max(1, int(12 * self._k))) % 4 == 0 else 3
            pygame.draw.line(halo, (*tint, alpha), (rect.w * 0.07, i), (rect.w * 0.93, i), 1)
        for nx, ny, ph, sz in self._particles:
            pulse = 0.45 + 0.55 * math.sin(t * 1.7 + ph)
            x = int(nx * rect.w)
            y = int((ny * rect.h - t * (3 + sz * 2)) % rect.h)
            pygame.draw.circle(halo, (*tint, int(25 + 115 * pulse)), (x, y), max(1, int(sz * pulse)))
        if alert > 0:
            a = int(90 * _clamp(alert))
            pygame.draw.circle(halo, (255, 32, 55, a), (cx, cy), ring_r + int(8 * self._k), 3)
        bg.blit(halo, (0, 0))
        surf.blit(bg, rect.topleft)

    def _draw_eye_layer(self, layer, face, t):
        k = self._k
        p = getattr(face, "p", {})
        gaze = getattr(face, "gaze", (0.0, 0.0))
        sacc = getattr(face, "_sacc", (0.0, 0.0))
        blink = _clamp(getattr(face, "blink", 0.0))
        for cx, cy, name in EYES:
            # Clearly visible but bounded pupil movement; the iris is a separately masked
            # textured cut-out, so the white of the eye remains part of the live face portrait.
            dx = (gaze[0] * 12.0 + sacc[0] * 2.8 + p.get("gx", 0.0) * 2.0) * k
            dy = (gaze[1] * 7.0 + sacc[1] * 2.2 + p.get("gy", 0.0) * 1.4) * k
            eye = self._eyes[name]
            ex = int(cx * k + dx - eye.get_width() / 2)
            ey = int(cy * k + dy - eye.get_height() / 2)
            # During a blink, the iris is naturally occluded by the textured lids.
            if blink < 0.92:
                if blink > 0.01:
                    eye.set_alpha(max(18, int(255 * (1.0 - blink * 1.15))))
                else:
                    eye.set_alpha(255)
                layer.blit(eye, (ex, ey))
            else:
                eye.set_alpha(255)

            if blink > 0.015:
                # Skin-textured eyelid patch with tapered almond-shaped edges.
                # It grows vertically through the blink, replacing the old flat
                # ellipse that looked painted onto the face.
                width = max(8, int(96 * k))
                height = max(3, int((4.0 + 30.0 * blink) * k))
                lid_source = self._lids[name]
                patch = pygame.transform.smoothscale(lid_source, (width, height))
                mask = pygame.Surface((width, height), pygame.SRCALPHA)
                w, h = width, height
                poly = [
                    (0, h // 2), (int(w * 0.07), int(h * 0.30)), (int(w * 0.22), int(h * 0.14)),
                    (w // 2, int(h * 0.08)), (int(w * 0.78), int(h * 0.14)),
                    (int(w * 0.93), int(h * 0.30)), (w - 1, h // 2),
                    (int(w * 0.93), int(h * 0.70)), (int(w * 0.78), int(h * 0.86)),
                    (w // 2, int(h * 0.92)), (int(w * 0.22), int(h * 0.86)),
                    (int(w * 0.07), int(h * 0.70)),
                ]
                pygame.draw.polygon(mask, (255, 255, 255, 238), poly)
                patch.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
                x = int(cx * k - width / 2)
                y = int(cy * k - height / 2 + blink * 1.5 * k)
                layer.blit(patch, (x, y))
                if blink > 0.55:
                    crease = []
                    for i in range(17):
                        u = i / 16
                        px = x + width * (0.10 + 0.80 * u)
                        py = y + height * (0.42 + 0.12 * math.sin(math.pi * u))
                        crease.append((int(px), int(py)))
                    pygame.draw.aalines(layer, (80, 48, 43, int(70 + 90 * blink)), False, crease)

    def _draw_brows(self, layer, face, t):
        p = getattr(face, "p", {})
        k = self._k
        # Slight, restrained brow motion preserves photorealism while carrying
        # a readable expression from the original face muscle model.
        strength = max(abs(p.get("bi", 0.0)), abs(p.get("bo", 0.0)), abs(p.get("ba", 0.0)))
        if strength < 0.12:
            return
        for side, x1, x2, y in ((-1, 470, 590, 416), (1, 666, 786, 415)):
            rise = (-p.get("bi", 0.0) * 2.2 - p.get("bo", 0.0) * 1.4) * k
            asym = p.get("ba", 0.0) * side * 2.0 * k
            points = []
            for i in range(13):
                u = i / 12
                x = (x1 + (x2 - x1) * u) * k
                arch = -6.5 * math.sin(math.pi * u) * k
                yv = y * k + arch + rise + asym * (u - 0.5)
                points.append((int(x), int(yv)))
            pygame.draw.lines(layer, (38, 24, 23, min(110, int(strength * 70))), False, points, max(1, int(1.4 * k)))

    def _draw_mouth(self, layer, face, t):
        amount = _clamp(getattr(face, "mouth", 0.0))
        state = getattr(face, "state", "idle")
        if state == "speaking" and amount < 0.035:
            amount = 0.025 + 0.035 * (0.5 + 0.5 * math.sin(t * 17.0))
        p = getattr(face, "p", {})
        k = self._k
        cx, cy = MOUTH_CENTER
        half = MOUTH_HALF_WIDTH * (1.0 + p.get("mw", 0.0) * 0.08)
        smile = max(-0.8, min(1.0, p.get("mc", 0.0) * 0.75))

        # Smile and asymmetric expressions are drawn as a low-opacity curved lip contour.
        if amount < 0.055:
            if abs(smile) > 0.04:
                points = []
                for i in range(25):
                    u = -1.0 + i / 12
                    x = (cx + u * half * 0.96) * k
                    y = (cy + 1.5 - smile * 5.2 * (1.0 - u * u)) * k
                    points.append((int(x), int(y)))
                alpha = min(115, int(60 + abs(smile) * 55))
                pygame.draw.aalines(layer, (184, 91, 104, alpha), False, points)
            return

        # Model an open mouth as a dark inner cavity with soft maroon corners. The vertical
        # opening scales to an expressive but still human range rather than a thin overlay line.
        open_px = 2.0 + 48.0 * amount
        shape_top, shape_bottom = [], []
        for i in range(31):
            u = -1.0 + i / 15
            edge = max(0.0, 1.0 - u * u) ** 0.68
            x = (cx + u * half) * k
            lip_curve = 2.2 * u * u + 1.3 * math.cos(u * math.pi)
            y_top = (cy - 1.6 + lip_curve + 1.7 * smile * u * u) * k
            y_bottom = (cy + lip_curve + open_px * edge + 1.3 * smile * u * u) * k
            shape_top.append((int(x), int(y_top)))
            shape_bottom.append((int(x), int(y_bottom)))
        pygame.draw.polygon(layer, (45, 12, 18, 238), shape_top + shape_bottom[::-1])

        # A deeper central cavity makes speech readable; tapered corners preserve the lip shape.
        inner = []
        inner_half = half * 0.76
        for i in range(25):
            u = -1.0 + i / 12
            edge = max(0.0, 1.0 - u * u) ** 0.7
            x = (cx + u * inner_half) * k
            y_top = (cy + 2.8 + 1.4 * u * u) * k
            y_bottom = (cy + 4.2 + (open_px * 0.74) * edge) * k
            inner.append((int(x), int(y_top)))
        for i in range(24, -1, -1):
            u = -1.0 + i / 12
            edge = max(0.0, 1.0 - u * u) ** 0.7
            x = (cx + u * inner_half) * k
            y_bottom = (cy + 4.2 + (open_px * 0.74) * edge) * k
            inner.append((int(x), int(y_bottom)))
        pygame.draw.polygon(layer, (13, 4, 8, 235), inner)

        # Upper teeth appear gradually and remain a softly rounded patch, not a bright straight bar.
        if amount > 0.24:
            show = _clamp((amount - 0.24) / 0.55)
            tooth_half = half * (0.58 + 0.10 * show)
            tooth_height = (2.5 + 7.0 * show) * k
            top, bottom = [], []
            for i in range(25):
                u = -1.0 + i / 12
                edge = max(0.0, 1.0 - u * u) ** 0.65
                x = (cx + u * tooth_half) * k
                y = (cy + 3.0 + 1.3 * u * u) * k
                top.append((int(x), int(y)))
                bottom.append((int(x), int(y + tooth_height * edge)))
            alpha = int(190 * show)
            pygame.draw.polygon(layer, (231, 216, 201, alpha), top + bottom[::-1])
            # faint vertical incisor separators add tooth detail without a hard grille.
            if show > 0.45:
                for u in (-0.20, 0.0, 0.20):
                    x = int((cx + u * tooth_half) * k)
                    y0 = int((cy + 4.0) * k)
                    y1 = int(y0 + tooth_height * 0.65)
                    pygame.draw.line(layer, (139, 113, 108, int(45 * show)), (x, y0), (x, y1), 1)

        # Lower-lip highlight responds to opening and stays aligned to the portrait's actual mouth.
        lip = []
        for i in range(25):
            u = -1.0 + i / 12
            edge = max(0.0, 1.0 - u * u) ** 0.65
            x = (cx + u * half * 0.88) * k
            y = (cy + 4.0 + open_px * edge + 2.3) * k
            lip.append((int(x), int(y)))
        pygame.draw.aalines(layer, (211, 128, 139, int(85 + 85 * amount)), False, lip)

    def _draw_chip(self, layer, t, tint, face):
        # Human face stays human; this is a tiny, optional luminous identity mark,
        # not a plate or mechanical component. It pulses only subtly.
        k = self._k
        x, y = CHIP_CENTER
        cx, cy = int(x * k), int(y * k)
        pulse = 0.45 + 0.25 * math.sin(t * 1.6)
        if getattr(face, "state", "idle") == "speaking":
            pulse += 0.13 * abs(math.sin(t * 8.5))
        col = _blend((80, 135, 190), tint, pulse)
        r = max(2, int(4.2 * k))
        pygame.draw.circle(layer, (*col, 55), (cx, cy), r * 3)
        pygame.draw.polygon(layer, (*col, 115), [(cx, cy-r), (cx+r, cy), (cx, cy+r), (cx-r, cy)], 1)
        pygame.draw.circle(layer, (*col, 220), (cx, cy), max(1, r // 2))

    def draw(self, face, surf, rect, t):
        if self._key != (rect.w, rect.h):
            self._build(rect)
        p = getattr(face, "p", {})
        state = getattr(face, "state", "idle")
        tint = STATE_GLOW.get(state, STATE_GLOW["idle"])
        weights = getattr(face, "weights", {}) or {}
        if weights:
            emotion, strength = max(weights.items(), key=lambda item: item[1])
            if strength > 0.22 and emotion in EMOTION_GLOW:
                tint = _blend(tint, EMOTION_GLOW[emotion], min(0.42, strength * 0.42))
        self._draw_background(surf, rect, t, tint, getattr(face, "alert", 0.0))

        # The face has slight breathing/bobbing motion, not a static tile. Camera
        # gaze is retained from Eyes.face or the existing mouse-pointer tracker.
        breath = math.sin(t * 1.15) * max(1, int(1.7 * self._k))
        nod = 0.0
        u = (t - getattr(face, "_nod_t", -10.0)) / 0.8
        if 0 <= u < 1:
            nod = math.sin(u * math.pi * 4) * (1 - u) * 3.0 * self._k
        shake = 0.0
        u = (t - getattr(face, "_shake_t", -10.0)) / 0.9
        if 0 <= u < 1:
            shake = math.sin(u * math.pi * 5) * (1 - u) * 2.5 * self._k
        size = self._size
        scale = 1.0 + 0.003 * math.sin(t * 1.15)
        if abs(scale - 1.0) > 0.001:
            current = pygame.transform.smoothscale(self._base, (max(1, int(size * scale)), max(1, int(size * scale))))
        else:
            current = self._base
        draw_size = current.get_width()
        x = rect.centerx - draw_size // 2 + int(shake)
        y = rect.centery - draw_size // 2 + int(breath + nod) - int(rect.h * 0.005)
        surf.blit(current, (x, y))

        # Features are independently redrawn every frame on top of the photo.
        # This is the key difference from simply placing a portrait image.
        layer = self._feature_layer
        layer.fill((0, 0, 0, 0))
        self._draw_eye_layer(layer, face, t)
        self._draw_brows(layer, face, t)
        self._draw_mouth(layer, face, t)
        self._draw_chip(layer, t, tint, face)
        surf.blit(layer, (rect.centerx - size // 2 + int(shake), rect.centery - size // 2 + int(breath + nod) - int(rect.h * 0.005)))

        # A fine cyan rim, not a robotic mask; the person's photo remains visible.
        halo = pygame.Surface(rect.size, pygame.SRCALPHA)
        pulse = 0.45 + 0.2 * math.sin(t * 1.8)
        ring_r = int(size * 0.49)
        ring_rect = pygame.Rect(rect.centerx - ring_r, rect.centery - ring_r + int(breath), ring_r * 2, ring_r * 2)
        pygame.draw.arc(halo, (*tint, int(90 + 75 * pulse)), ring_rect,
                        math.radians((t * 12) % 80), math.radians(245 + (t * 12) % 80), max(1, int(1.3 * self._k)))
        # Tiny status point under the chin communicates state without covering features.
        status_y = min(rect.h - 9, int(rect.h * 0.94))
        pygame.draw.circle(halo, (*tint, 85), (rect.centerx - rect.x, status_y), max(3, int(8 * self._k)))
        pygame.draw.circle(halo, (*tint, 210), (rect.centerx - rect.x, status_y), max(1, int(2.4 * self._k)))
        surf.blit(halo, rect.topleft)
