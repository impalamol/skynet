"""SKYNET's hybrid holographic face for the full HUD.

A front-facing, symmetrical human/machine face rendered as a crimson hologram:
- viewer's left half: a calm human face (soft skin shading, brow, almond eye, nose, lips, cheek line)
- viewer's right half: sleek polished machine plates with seams and fine glowing circuit traces
  (smooth panels, no skull, no exposed bone)
- human eye glows rose, machine eye glows crimson; both look straight ahead
- live: the mouth opens with the voice (face.mouth), eyes blink (face.blink), the glow breathes and the
  eyes flicker; faint grid lines and a soft halo make it read as a projection.

Static layers are built once per size and cached; each frame only the eyes, mouth and glow change.
"""

import math

import pygame

HOLO = (223, 30, 90)
HOLO_LIGHT = (255, 145, 165)
HOLO_DEEP = (120, 5, 38)
HUMAN_EYE = (255, 180, 195)
MACHINE_EYE = (223, 30, 90)

_cache = {}


def _contour(S):
    """Right-half outline of the head (x offset from centre for each height), in pixels."""
    cx, cy = S / 2, S * 0.52
    pts = [(-0.47, 0.00), (-0.44, 0.17), (-0.36, 0.25), (-0.24, 0.29), (-0.10, 0.30), (0.04, 0.29),
           (0.16, 0.265), (0.26, 0.225), (0.34, 0.16), (0.40, 0.09), (0.445, 0.02)]
    return [(cx + x * S, cy + y * S) for y, x in [(p[0], p[1]) for p in pts]], cx, cy


def _outline(S):
    right, cx, cy = _contour(S)
    left = [(2 * cx - x, y) for x, y in reversed(right)]
    return right + left, cx, cy


def _static(S):
    k = ("static", S)
    if k in _cache:
        return _cache[k]
    poly, cx, cy = _outline(S)
    u = S / 100.0
    mask = pygame.Surface((S, S), pygame.SRCALPHA)
    pygame.draw.polygon(mask, (255, 255, 255, 255), poly)

    layer = pygame.Surface((S, S), pygame.SRCALPHA)
    # --- human half (viewer's left): soft vertical skin shading
    for i in range(int(S * 0.5)):
        x = cx - i
        f = 1 - i / (S * 0.5)
        a = int(60 + 70 * math.sin(f * math.pi * 0.9))
        pygame.draw.line(layer, (223, 30, 90, a), (x, 0), (x, S))
    # --- machine half (viewer's right): polished plates, lighter, with highlights
    plates = [
        [(cx, cy - 46 * u), (cx + 24 * u, cy - 44 * u), (cx + 30 * u, cy - 30 * u), (cx, cy - 26 * u)],     # brow plate
        [(cx, cy - 25 * u), (cx + 30 * u, cy - 29 * u), (cx + 39 * u, cy - 14 * u), (cx + 36 * u, cy - 2 * u),
         (cx + 6 * u, cy - 4 * u)],                                                                         # eye plate
        [(cx + 6 * u, cy - 3 * u), (cx + 36 * u, cy - 1 * u), (cx + 33 * u, cy + 14 * u), (cx + 4 * u, cy + 12 * u)],
        [(cx + 4 * u, cy + 13 * u), (cx + 33 * u, cy + 15 * u), (cx + 25 * u, cy + 30 * u), (cx + 3 * u, cy + 27 * u)],
        [(cx, cy + 28 * u), (cx + 24 * u, cy + 31 * u), (cx + 13 * u, cy + 42 * u), (cx, cy + 44 * u)],      # jaw plate
        [(cx + 37 * u, cy - 3 * u), (cx + 44 * u, cy + 2 * u), (cx + 40 * u, cy + 9 * u), (cx + 34 * u, cy + 13 * u)],
    ]
    for j, pl in enumerate(plates):
        shade = 110 + (j % 3) * 22
        pygame.draw.polygon(layer, (shade, shade // 4, shade // 3, 120), pl)
        pygame.draw.polygon(layer, HOLO_LIGHT + (200,), pl, 1)
        # specular streak along the upper edge of each plate
        a, b = pl[0], pl[1]
        pygame.draw.line(layer, (255, 185, 200, 170), (a[0] + 2, a[1] + 2), (b[0] - 2, b[1] + 2), 1)
    # fine circuit traces with nodes
    traces = [[(cx + 8, cy - 40 * u), (cx + 14 * u, cy - 40 * u), (cx + 18 * u, cy - 34 * u), (cx + 26 * u, cy - 34 * u)],
              [(cx + 10 * u, cy + 5 * u), (cx + 20 * u, cy + 5 * u), (cx + 24 * u, cy + 9 * u), (cx + 30 * u, cy + 9 * u)],
              [(cx + 8 * u, cy + 20 * u), (cx + 16 * u, cy + 20 * u), (cx + 19 * u, cy + 24 * u)],
              [(cx + 6 * u, cy + 34 * u), (cx + 12 * u, cy + 34 * u), (cx + 15 * u, cy + 38 * u)],
              [(cx + 34 * u, cy - 20 * u), (cx + 38 * u, cy - 16 * u), (cx + 38 * u, cy - 8 * u)]]
    for tr in traces:
        pygame.draw.lines(layer, (255, 105, 145, 230), False, tr, 1)
        for p in (tr[0], tr[-1]):
            pygame.draw.circle(layer, (255, 190, 205, 255), (int(p[0]), int(p[1])), max(1, int(u * 0.6)))
    # centre seam: a thin bright line with small offsets where plates meet the skin
    pygame.draw.line(layer, (255, 145, 165, 230), (cx, cy - 46 * u), (cx, cy + 44 * u), 1)
    for yy in (-26, -3, 13, 28):
        pygame.draw.line(layer, (255, 145, 165, 200), (cx, cy + yy * u), (cx + 4 * u, cy + yy * u), 1)
    # --- human features (viewer's left half)
    line = HOLO_LIGHT + (210,)
    soft = (223, 30, 90, 150)
    brow = pygame.Rect(0, 0, 26 * u, 10 * u)
    brow.center = (cx - 17 * u, cy - 18 * u)
    pygame.draw.arc(layer, line, brow, math.radians(20), math.radians(165), 2)
    nose = [(cx - 2 * u, cy - 12 * u), (cx - 4 * u, cy + 6 * u), (cx - 7 * u, cy + 12 * u), (cx - 3 * u, cy + 14 * u),
            (cx, cy + 14 * u)]
    pygame.draw.lines(layer, soft, False, nose, 1)
    cheek = [(cx - 36 * u, cy - 4 * u), (cx - 30 * u, cy + 10 * u), (cx - 20 * u, cy + 22 * u)]
    pygame.draw.lines(layer, soft, False, cheek, 1)
    hair = pygame.Rect(0, 0, 90 * u, 40 * u)
    hair.center = (cx, cy - 38 * u)
    pygame.draw.arc(layer, soft, hair, math.radians(95), math.radians(170), 1)
    smile = pygame.Rect(0, 0, 12 * u, 10 * u)
    smile.center = (cx - 13 * u, cy + 21 * u)
    pygame.draw.arc(layer, soft, smile, math.radians(200), math.radians(260), 1)
    # machine brow ridge (straight, bright)
    pygame.draw.line(layer, (255, 190, 205, 230), (cx + 6 * u, cy - 20 * u), (cx + 30 * u, cy - 22 * u), 2)
    # outline
    pygame.draw.polygon(layer, HOLO + (230,), poly, 2)
    # clip everything to the head shape
    layer.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    # faint grid over the face
    grid = pygame.Surface((S, S), pygame.SRCALPHA)
    step = max(6, int(4 * u))
    for gx in range(0, S, step):
        pygame.draw.line(grid, (160, 0, 59, 26), (gx, 0), (gx, S))
    for gy in range(0, S, step):
        pygame.draw.line(grid, (160, 0, 59, 26), (0, gy), (S, gy))
    grid.blit(mask, (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    layer.blit(grid, (0, 0))
    # halo behind the head
    small = pygame.transform.smoothscale(mask, (max(1, S // 8), max(1, S // 8)))
    halo = pygame.transform.smoothscale(small, (S, S))
    halo.fill((223, 30, 90, 0), special_flags=pygame.BLEND_RGBA_MAX)
    halo.fill((223, 30, 90, 110), special_flags=pygame.BLEND_RGBA_MIN)
    _cache[k] = (layer, halo, mask, (cx, cy, u))
    return _cache[k]


def _glow(col, r):
    k = ("glow", col, r)
    if k not in _cache:
        g = pygame.Surface((r * 6, r * 6), pygame.SRCALPHA)
        for j in range(r * 3, 0, -1):
            f = (1 - j / (r * 3)) ** 2
            pygame.draw.circle(g, col + (int(200 * f),), (r * 3, r * 3), j)
        _cache[k] = g
    return _cache[k]


def draw(surf, rect, t, face=None):
    """Draw the hybrid face centred in rect (square-ish). face: face.Face for mouth/blink/state."""
    S = int(min(rect.w, rect.h))
    if S < 40:
        return
    layer, halo, mask, (cx, cy, u) = _static(S)
    state = getattr(face, "state", "idle") if face else "idle"
    mouth = getattr(face, "mouth", 0.0) if face else 0.0
    blink = getattr(face, "blink", 0.0) if face else 0.0
    breathe = 0.85 + 0.15 * math.sin(t * (3.2 if state == "thinking" else 1.4))
    ox, oy = rect.centerx - S // 2, rect.centery - S // 2

    h = halo.copy()
    h.set_alpha(int(160 * breathe))
    surf.blit(h, (ox, oy))
    lay = layer.copy()
    lay.set_alpha(int(215 + 30 * breathe))
    surf.blit(lay, (ox, oy))

    # eyes: human (viewer's left) rose, machine (viewer's right) crimson; blink squashes, slight flicker
    open_ = max(0.08, 1 - blink)
    flick = 0.85 + 0.15 * math.sin(t * 23) * math.sin(t * 7.1)
    for side, col in ((-1, HUMAN_EYE), (1, MACHINE_EYE)):
        ex, ey = ox + cx + side * 17 * u, oy + cy - 10 * u
        g = _glow(col, max(3, int(u * 3.2)))
        g2 = g.copy()
        g2.set_alpha(int(255 * flick if side > 0 else 230))
        surf.blit(g2, (ex - g.get_width() / 2, ey - g.get_height() / 2))
        w_, h_ = 15 * u, 6.5 * u * open_
        if side < 0:                                           # almond human eye
            eye = pygame.Rect(0, 0, w_, max(2, h_))
            eye.center = (ex, ey)
            pygame.draw.ellipse(surf, (255, 220, 225), eye, 1)
            pygame.draw.circle(surf, col, (int(ex), int(ey)), max(2, int(2.6 * u * open_)))
            pygame.draw.circle(surf, (255, 255, 255), (int(ex - u), int(ey - u * open_)), max(1, int(u * 0.7)))
        else:                                                  # machine optic: ring + crimson core
            pygame.draw.circle(surf, (255, 220, 225), (int(ex), int(ey)), int(5.5 * u), 1)
            core = pygame.Rect(0, 0, w_ * 0.8, max(2, h_ * 0.9))
            core.center = (ex, ey)
            pygame.draw.ellipse(surf, col, core)
            pygame.draw.circle(surf, (255, 220, 220), (int(ex), int(ey)), max(1, int(u * 0.9)))

    # mouth: human lips on the left half, a machine slit on the right; opens with the voice
    my = oy + cy + 24 * u
    gap = (1.2 + mouth * 7.0) * u if state == "speaking" else 1.2 * u
    lips_top = [(ox + cx - 12 * u, my), (ox + cx - 6 * u, my - 2 * u), (ox + cx, my - 1.2 * u)]
    lips_bot = [(ox + cx - 12 * u, my), (ox + cx - 6 * u, my + gap), (ox + cx, my + gap)]
    pygame.draw.lines(surf, (255, 220, 225), False, lips_top, 1)
    pygame.draw.lines(surf, (255, 220, 225), False, lips_bot, 1)
    slit = pygame.Rect(ox + cx, my - 1.2 * u, 12 * u, gap + 1.2 * u)
    pygame.draw.rect(surf, (25, 3, 10), slit)
    pygame.draw.rect(surf, (255, 220, 225), slit, 1)
    if state == "speaking":
        for i in range(4):                                      # voice bars inside the machine slit
            bh = max(1, int(gap * (0.4 + 0.6 * abs(math.sin(t * 14 + i)))))
            pygame.draw.line(surf, MACHINE_EYE, (slit.x + 2 + i * 3 * u, slit.centery - bh // 2),
                             (slit.x + 2 + i * 3 * u, slit.centery + bh // 2), 1)
