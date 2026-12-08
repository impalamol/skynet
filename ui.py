"""Modern UI kit for Skynet's console: dark panels, soft shadows, pill buttons and progress bars.

Every shape is rendered once per size/state and cached, so the glossy look costs almost nothing per frame.
Colours: near-black backdrop, burgundy surfaces, crimson accent, and rose highlights.
"""

import math

import pygame
import fontkit

BG_TOP, BG_BOTTOM = (2, 5, 4), (2, 5, 4)
ACCENT = (223, 30, 90)          # crimson accent from the active palette
CYAN = (250, 123, 141)          # soft pink for highlighted data
ALERT = (250, 123, 141)
MAGENTA = (223, 30, 90)
T = 0.0                         # animation clock (tick() every frame)


def tick(t):
    global T
    T = t


def _bloom(img, scale=5):
    """Soft glow of a shape: shrink and grow back (cheap blur)."""
    w, h = img.get_size()
    small = pygame.transform.smoothscale(img, (max(1, w // scale), max(1, h // scale)))
    return pygame.transform.smoothscale(small, (w, h))


def glow_dot(col, r=4):
    k = ("dot", col, r)
    if k not in _cache:
        sp = pygame.Surface((r * 8, r * 8))
        for j in range(r * 4, 0, -1):
            f = (1 - j / (r * 4)) ** 2.2
            pygame.draw.circle(sp, tuple(int(c * f) for c in col), (r * 4, r * 4), j)
        pygame.draw.circle(sp, (255, 255, 255), (r * 4, r * 4), max(1, r // 2))
        _cache[k] = sp.convert()
    return _cache[k]


def neon_frame(surf, rect, radius, col, seed=0.0):
    """Neon border: outer bloom, crisp bright edge, HUD corner brackets, and a pulse of light that runs
    around the edge."""
    rect = pygame.Rect(rect)
    w, h = rect.size
    pad = 14
    k = ("neon", w, h, radius, col)
    if k not in _cache:
        fr = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        pygame.draw.rect(fr, col + (200,), (pad, pad, w, h), 3, border_radius=radius)
        glow = _bloom(fr, 6)
        glow.blit(_bloom(fr, 3), (0, 0))
        edge = pygame.Surface((w + pad * 2, h + pad * 2), pygame.SRCALPHA)
        light = tuple(min(255, int(c + (255 - c) * 0.35)) for c in col)
        pygame.draw.rect(edge, light + (230,), (pad, pad, w, h), 1, border_radius=radius)
        L = min(22, w // 5, h // 3)
        for (x0, y0, dx, dy) in ((pad, pad, 1, 1), (pad + w - 1, pad, -1, 1), (pad, pad + h - 1, 1, -1),
                                 (pad + w - 1, pad + h - 1, -1, -1)):
            pygame.draw.line(edge, (255, 255, 255, 235), (x0 + dx * radius * 0.3, y0), (x0 + dx * (radius * 0.3 + L), y0), 2)
            pygame.draw.line(edge, (255, 255, 255, 235), (x0, y0 + dy * radius * 0.3), (x0, y0 + dy * (radius * 0.3 + L)), 2)
        glow.blit(edge, (0, 0))
        _cache[k] = glow.convert_alpha()
    surf.blit(_cache[k], (rect.x - pad, rect.y - pad))
    per = 2 * (w + h)                                         # energy pulse travelling round the border
    u = ((T * 0.12 + seed) % 1.0) * per
    if u < w:
        x, y = rect.x + u, rect.y
    elif u < w + h:
        x, y = rect.right - 1, rect.y + (u - w)
    elif u < 2 * w + h:
        x, y = rect.right - (u - w - h), rect.bottom - 1
    else:
        x, y = rect.x, rect.bottom - (u - 2 * w - h)
    dot = glow_dot(col, 4)
    surf.blit(dot, (x - dot.get_width() / 2, y - dot.get_height() / 2), special_flags=pygame.BLEND_ADD)


def sheen(surf, rect, seed=0.0):
    """A diagonal band of light that sweeps across the glass every few seconds."""
    rect = pygame.Rect(rect)
    period = 7.0
    ph = ((T + seed * period) % period) / period
    if ph > 0.35:
        return
    k = ("sheen", rect.h)
    if k not in _cache:
        bw = max(40, rect.h // 2)
        band = pygame.Surface((bw, rect.h * 2), pygame.SRCALPHA)
        for x in range(bw):
            a = int(34 * math.sin(math.pi * x / bw) ** 2)
            band.fill((255, 255, 255, a), (x, 0, 1, rect.h * 2))
        _cache[k] = pygame.transform.rotate(band, -24).convert_alpha()
    band = _cache[k]
    x = rect.x - band.get_width() + (rect.w + band.get_width()) * (ph / 0.35)
    old = surf.get_clip()
    surf.set_clip(rect.clip(old) if old else rect)
    surf.blit(band, (x, rect.y - band.get_height() / 4))
    surf.set_clip(old)


def neon_text(surf, pos, text, font, col):
    """Text with a neon glow behind it (cached per text and colour)."""
    k = ("ntext", text, id(font), col)
    if k not in _cache:
        texts = [key for key in _cache if key[0] == "ntext"]
        if len(texts) > 120:                         # changing text (the clock): keep the cache small
            for key in texts[:60]:
                del _cache[key]
        crisp = font.render(text, True, tuple(min(255, int(c + (255 - c) * 0.3)) for c in col))
        pad = 10
        w, h = crisp.get_width() + pad * 2, crisp.get_height() + pad * 2
        base = pygame.Surface((w, h), pygame.SRCALPHA)
        base.blit(font.render(text, True, col), (pad, pad))
        glow = _bloom(base, 4)
        glow.blit(_bloom(base, 2), (0, 0))
        glow.blit(crisp, (pad, pad))
        _cache[k] = (glow.convert_alpha(), pad)
    img, pad = _cache[k]
    surf.blit(img, (pos[0] - pad, pos[1] - pad))
TEXT = (239, 195, 206)
LABEL = (205, 125, 145)         # secondary text
MUTED = (127, 65, 83)
GREEN = (250, 123, 141)

_cache = {}


def _key(*a):
    return a


def _rounded_mask(w, h, r):
    m = pygame.Surface((w, h), pygame.SRCALPHA)
    pygame.draw.rect(m, (255, 255, 255, 255), (0, 0, w, h), border_radius=r)
    return m


def _vgrad(w, h, top, bottom):
    """Vertical gradient (RGBA tuples) as an SRCALPHA surface."""
    g = pygame.Surface((1, h), pygame.SRCALPHA)
    for y in range(h):
        f = y / max(1, h - 1)
        g.set_at((0, y), tuple(int(a + (b - a) * f) for a, b in zip(top, bottom)))
    return pygame.transform.scale(g, (w, h))


def backdrop(surf):
    """The whole window: a near-black burgundy gradient (cached per window size)."""
    w, h = surf.get_size()
    k = _key("bg", w, h)
    if k not in _cache:
        import random
        bg = _vgrad(w, h, BG_TOP + (255,), BG_BOTTOM + (255,)).convert()
        grid = pygame.Surface((w, h), pygame.SRCALPHA)
        for x in range(0, w, 48):
            pygame.draw.line(grid, (160, 0, 59, 20), (x, 0), (x, h))
        for y in range(0, h, 48):
            pygame.draw.line(grid, (160, 0, 59, 20), (0, y), (w, y))
        bg.blit(grid, (0, 0))
        rnd = random.Random(5026)
        for _ in range(w * h // 9000):
            v = rnd.randint(60, 170)
            bg.fill((v, int(v * 0.28), int(v * 0.42)), (rnd.randrange(w), rnd.randrange(h), 1, 1))
        vig = pygame.Surface((w, h), pygame.SRCALPHA)
        for i in range(40):
            pygame.draw.rect(vig, (0, 0, 0, 5), (i * 6, i * 4, w - i * 12, h - i * 8), 6, border_radius=40)
        bg.blit(vig, (0, 0))
        _cache[k] = bg
    surf.blit(_cache[k], (0, 0))
    y = int((T * 60) % h)                                             # slow scan line
    sl = _cache.get(("scan", w))
    if sl is None:
        sl = _cache[("scan", w)] = _vgrad(w, 60, (223, 30, 90, 0), (223, 30, 90, 16)).convert_alpha()
    surf.blit(sl, (0, y - 60))


def _shadow(w, h, r, spread=10, alpha=120):
    k = _key("sh", w, h, r, spread, alpha)
    if k not in _cache:
        sw, sh = w + spread * 2, h + spread * 2
        small = pygame.Surface((max(1, sw // 4), max(1, sh // 4)), pygame.SRCALPHA)
        pygame.draw.rect(small, (0, 0, 0, alpha), (spread // 4, spread // 4, w // 4, h // 4), border_radius=max(1, r // 4))
        _cache[k] = pygame.transform.smoothscale(pygame.transform.smoothscale(small, (sw // 8 + 1, sh // 8 + 1)), (sw, sh))
    return _cache[k]


def glass(surf, rect, radius=14, accent=None, strong=False, shadow=True, neon=True):
    """A frosted-glass panel: soft drop shadow, smoky gradient fill, gloss on the top half, a fine light
    border and (optionally) an accent glow line along the top edge."""
    rect = pygame.Rect(rect)
    w, h = rect.size
    if w < 4 or h < 4:
        return
    k = _key("glass", w, h, radius, accent, strong)
    if k not in _cache:
        a0, a1 = (225, 215) if strong else (190, 175)
        tintc = accent or ACCENT
        body = _vgrad(w, h, (32 + tintc[0] // 20, 5 + tintc[1] // 35, 15 + tintc[2] // 20, a0), (6, 3, 5, a1))
        gloss = _vgrad(w, max(2, int(h * 0.46)), (255, 255, 255, 30), (255, 255, 255, 0))
        body.blit(gloss, (0, 0))
        body.blit(_rounded_mask(w, h, radius), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        pygame.draw.rect(body, (255, 255, 255, 34), (0, 0, w, h), 1, border_radius=radius)
        pygame.draw.line(body, (255, 255, 255, 70), (radius, 1), (w - radius, 1))
        if accent:
            line = _vgrad(max(2, w // 3), 2, accent + (230,), accent + (230,))
            fade = pygame.Surface(line.get_size(), pygame.SRCALPHA)
            for x in range(line.get_width()):
                fade.fill((255, 255, 255, int(255 * (1 - x / line.get_width()))), (x, 0, 1, 2))
            line.blit(fade, (0, 0), special_flags=pygame.BLEND_RGBA_MULT)
            body.blit(line, (radius, 0))
        _cache[k] = body.convert_alpha()
    if shadow:
        sh = _shadow(w, h, radius)
        surf.blit(sh, (rect.x - 10, rect.y - 6))
    surf.blit(_cache[k], rect.topleft)
    if neon:
        seed = (rect.x * 0.0137 + rect.y * 0.0071) % 1.0
        sheen(surf, rect, seed)
        neon_frame(surf, rect, radius, accent or ACCENT, seed)


def title(surf, rect, text, font, color=ACCENT):
    """Panel title: accent text with a small glowing dot."""
    dot = glow_dot(color, 3)
    surf.blit(dot, (rect.x + 14 - dot.get_width() / 2, rect.y + 15 - dot.get_height() / 2), special_flags=pygame.BLEND_ADD)
    neon_text(surf, (rect.x + 24, rect.y + 6), text, font, color)
    return rect.y + 28


def pill(surf, rect, active=False, hover=False, accent=ACCENT, radius=None):
    """A glossy pill button. Active = accent gradient with glow; hover = brighter glass."""
    rect = pygame.Rect(rect)
    w, h = rect.size
    if w < 4 or h < 4:
        return
    r = radius if radius is not None else h // 2
    state = "a" if active else "h" if hover else "n"
    k = _key("pill", w, h, r, state, accent)
    if k not in _cache:
        if active:
            top = (82, 0, 27, 255)
            bot = (35, 9, 20, 255)
        elif hover:
            top, bot = (48, 8, 19, 255), (20, 6, 10, 255)
        else:
            top, bot = (29, 8, 15, 255), (10, 3, 5, 255)
        body = _vgrad(w, h, top, bot)
        body.blit(_vgrad(w, max(2, h // 2), (255, 255, 255, 10 if active else 5), (255, 255, 255, 0)), (0, 0))
        body.blit(_rounded_mask(w, h, r), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        pygame.draw.rect(body, (69, 19, 33, 255), (0, 0, w, h), 1, border_radius=r)
        img = body.convert_alpha()
        if active:                                                  # outer glow
            gw, gh = w + 16, h + 16
            glow = pygame.Surface((gw, gh), pygame.SRCALPHA)
            pygame.draw.rect(glow, accent + (150,), (4, 4, w + 8, h + 8), border_radius=r + 4)
            glow = pygame.transform.smoothscale(pygame.transform.smoothscale(glow, (gw // 4 + 1, gh // 4 + 1)), (gw, gh))
            glow.blit(img, (8, 8))
            img = glow
        _cache[k] = img
    img = _cache[k]
    off = 8 if active else 0
    surf.blit(img, (rect.x - off, rect.y - off))


def text_on(surf, rect, img):
    surf.blit(img, (rect.centerx - img.get_width() / 2, rect.centery - img.get_height() / 2))


def bar(surf, rect, frac, color=ACCENT, height=None):
    """Rounded progress bar: dark track, gradient fill with a gloss strip."""
    rect = pygame.Rect(rect)
    if height:
        rect.h = height
    w, h = rect.size
    if w < 4 or h < 2:
        return
    r = h // 2
    k = _key("track", w, h)
    if k not in _cache:
        tr = pygame.Surface((w, h), pygame.SRCALPHA)
        pygame.draw.rect(tr, (255, 255, 255, 22), (0, 0, w, h), border_radius=r)
        _cache[k] = tr
    surf.blit(_cache[k], rect.topleft)
    fw = int(w * max(0.0, min(1.0, frac)))
    if fw < 2:
        return
    k = _key("fill", w, h, color)
    if k not in _cache:
        light = tuple(min(255, int(c + (255 - c) * 0.45)) for c in color)
        f = pygame.Surface((w, h), pygame.SRCALPHA)
        for x in range(w):                                           # horizontal gradient: deep -> light
            q = x / max(1, w - 1)
            f.fill(tuple(int(a + (b - a) * q) for a, b in zip([c * 0.7 for c in color], light)) + (255,), (x, 0, 1, h))
        f.blit(_vgrad(w, max(1, h // 2), (255, 255, 255, 70), (255, 255, 255, 0)), (0, 0))
        _cache[k] = f
    full = _cache[k]
    gk = ("barglow", w, h, color)
    if gk not in _cache:
        g = pygame.Surface((w + 16, h + 16), pygame.SRCALPHA)
        pygame.draw.rect(g, color + (150,), (8, 8, w, h), border_radius=r)
        _cache[gk] = _bloom(g, 4)
    glow = _cache[gk]
    surf.blit(glow, (rect.x - 8, rect.y - 8), area=pygame.Rect(0, 0, fw + 16, h + 16))
    part = pygame.Surface((fw, h), pygame.SRCALPHA)
    part.blit(full, (0, 0))
    part.blit(_rounded_mask(fw, h, r), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
    surf.blit(part, rect.topleft)


def field(surf, rect, focused=False, radius=12):
    """Text input field: dark recessed glass, glowing accent border when focused."""
    rect = pygame.Rect(rect)
    w, h = rect.size
    k = _key("field", w, h, focused, radius)
    if k not in _cache:
        f = _vgrad(w, h, (10, 3, 5, 255), (10, 3, 5, 255))
        f.blit(_rounded_mask(w, h, radius), (0, 0), special_flags=pygame.BLEND_RGBA_MIN)
        col = ACCENT + (220,) if focused else (69, 19, 33, 255)
        pygame.draw.rect(f, col, (0, 0, w, h), 1, border_radius=radius)
        _cache[k] = f.convert_alpha()
    surf.blit(_cache[k], rect.topleft)


def fonts():
    """Inter faces for interface text, labels, headings, and the dashboard clock."""
    return {"font": fontkit.inter(17), "small": fontkit.inter(13), "big": fontkit.inter(21, bold=True),
            "huge": fontkit.inter(56, bold=True), "label": fontkit.inter(12, bold=True)}
