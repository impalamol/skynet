"""Skynet's face: a faceted machine mask with teal optics, drawn in code with pygame.

Everything is procedural (no image files). Bright parts are drawn onto an
"emissive" layer that is added to the screen twice: once sharp, once blurred,
which gives the glow.
"""

import math
import random

import pygame
import fontkit

# ---------------------------------------------------------------- palette
BG = (2, 5, 4)
STATE_TINT = {
    "idle": (0, 170, 255),
    "speaking": (40, 190, 255),
    "thinking": (120, 160, 255),
    "listening": (90, 230, 255),
}

# ---------------------------------------------------------------- expressions
# Facial "muscles", 0 = neutral. Modelled on how human faces move (FACS action units):
#   bi brow inner (+ down / - raised)   bo brow outer (+ down)    ba brow asymmetry (+ left brow raised)
#   eo eye opening (+ wider)            ll lower lid raise (smile squint)  pu pupil size
#   mc mouth curve (+ corners up)       mo mouth opening          mw mouth width   ma one-sided corner (+ right up)
#   ti head tilt (roll)  gx/gy gaze+head bias (+ right / + down)  tr tremor  sp iris spin  bl blink rate
EXPRESSIONS = {
    "joy":       dict(bi=-0.3, bo=-0.2, eo=-0.1, ll=0.65, mc=1.0, mo=0.12, mw=0.15, bl=1.0),
    "amusement": dict(bi=-0.35, bo=-0.1, eo=-0.25, ll=0.85, mc=1.0, mo=0.4, mw=0.2, ti=0.05),
    "love":      dict(bi=-0.35, bo=0.05, eo=-0.2, ll=0.45, mc=0.6, mw=0.05, gy=0.1, ti=0.06, bl=-0.4),
    "pride":     dict(bi=0.05, bo=-0.1, eo=-0.12, ll=0.2, mc=0.45, ma=0.25, gy=-0.4),
    "relief":    dict(bi=-0.15, bo=0.25, eo=-0.25, mc=0.4, mw=0.05, gy=0.15, bl=-0.2),
    "curiosity": dict(bi=-0.25, ba=0.8, eo=0.22, pu=0.15, ti=0.12, sp=1.6, gx=0.1),
    "surprise":  dict(bi=-1.0, bo=-0.9, eo=0.75, pu=-0.3, mo=0.6, mw=-0.25, gy=-0.1, bl=-0.6),
    "confusion": dict(bi=0.45, ba=-0.7, eo=-0.05, mc=-0.15, ma=0.3, ti=-0.14, sp=-1.2),
    "sadness":   dict(bi=-0.8, bo=0.9, eo=-0.35, mc=-0.7, mw=-0.1, gy=0.6, sp=-0.6, bl=-0.3),
    "fear":      dict(bi=-0.9, bo=-0.3, eo=0.85, pu=-0.5, mo=0.32, mw=0.35, tr=1.0, gx=-0.15, bl=0.8),
    "anger":     dict(bi=1.3, bo=-0.4, eo=-0.45, pu=-0.2, mc=-0.9, mw=0.1, gy=-0.05, sp=0.8),
    "disgust":   dict(bi=0.75, bo=0.3, eo=-0.35, ll=0.4, mc=-0.5, ma=-0.65, ti=-0.07, gx=0.35),
    "contempt":  dict(bi=0.2, eo=-0.28, ll=0.1, ma=0.95, gy=-0.25, ti=0.07),
    "shame":     dict(bi=-0.5, bo=0.45, eo=-0.4, mc=-0.3, mw=-0.12, gy=0.85, gx=-0.6, bl=0.3),
    "gratitude": dict(bi=-0.3, bo=0.1, eo=-0.15, ll=0.35, mc=0.55, gy=0.18, ti=0.04, bl=-0.2),
    "hope":      dict(bi=-0.45, bo=-0.2, eo=0.15, mc=0.35, gy=-0.35, pu=0.1),
    "loneliness": dict(bi=-0.6, bo=0.6, eo=-0.3, mc=-0.4, gy=0.4, gx=0.45, sp=-0.7, bl=-0.3),
    "boredom":   dict(bi=0.1, bo=0.3, eo=-0.55, mc=-0.15, ma=0.2, gx=-0.3, gy=0.2, sp=-0.8, bl=-0.5),
    "determination": dict(bi=0.7, bo=-0.2, eo=-0.15, pu=-0.1, mc=-0.2, mw=0.1, gy=-0.15, sp=0.5),
    "awe":       dict(bi=-0.8, bo=-0.6, eo=0.55, pu=0.25, mo=0.3, gy=-0.35, sp=0.5, bl=-0.5),
    # his own: eyes down and away, brows heavy - he cannot look at you
    "guilt":     dict(bi=-0.7, bo=0.55, eo=-0.45, mc=-0.45, mw=-0.15, gy=0.75, gx=0.25, sp=-0.5, bl=0.2),
    # a wince: brows knot, eyes squeeze, mouth pulls tight, a tremor
    "pain":      dict(bi=1.0, bo=0.6, eo=-0.75, ll=0.5, mc=-0.6, mo=0.18, mw=0.3, tr=0.6, bl=0.6),
    # heavy lids, slow eyes, slow blinks
    "tiredness": dict(bi=-0.1, bo=0.45, eo=-0.65, mc=-0.1, gy=0.3, sp=-0.9, bl=-0.6),
}
MUSCLES = ("bi", "bo", "ba", "eo", "ll", "pu", "mc", "mo", "mw", "ma", "ti", "gx", "gy", "tr", "sp", "bl")
# what each emotion does to the optics' colour
EMOTION_TINT = {
    "joy": (255, 125, 70), "amusement": (255, 145, 80), "love": (255, 90, 135), "pride": (255, 160, 40),
    "relief": (120, 255, 190), "curiosity": (255, 150, 60), "surprise": (255, 205, 130),
    "confusion": (240, 110, 70), "sadness": (150, 50, 120), "fear": (255, 225, 195), "anger": (255, 0, 0),
    "disgust": (190, 135, 30), "contempt": (255, 30, 25), "shame": (200, 45, 70),
    "gratitude": (255, 150, 110), "hope": (255, 190, 120), "loneliness": (110, 60, 140),
    "boredom": (160, 90, 80), "determination": (255, 70, 20), "awe": (220, 200, 255),
    "guilt": (120, 40, 95), "pain": (255, 55, 35), "tiredness": (90, 110, 150),
}
# how fast an emotion appears and fades (per second): faces react fast and settle slowly
ONSET, FADE = 7.0, 1.1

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


def _theme():
    """The console's active palette (theme.py), or None when it is not available."""
    try:
        import theme
        return theme.C
    except Exception:
        return None


def _mixc(a, b, f):
    return tuple(int(x + (y - x) * f) for x, y in zip(a, b))


def theme_tint():
    """Optics' base colour per state, taken from the theme (fallback: STATE_TINT)."""
    C = _theme()
    if not C:
        return STATE_TINT
    return {"idle": C["primary"], "speaking": C.get("accent", C["primary"]),
            "thinking": C.get("secondary", C["primary"]), "listening": C.get("accent", C["primary"])}


def tc(key, fallback, lighten=0.0):
    """A theme colour by key, optionally mixed toward the primary colour."""
    C = _theme()
    if not C or key not in C:
        return fallback
    col = C[key]
    return _mixc(col, C["primary"], lighten) if lighten else col


def _ease(cur, target, k):
    return cur + (target - cur) * k


class Face:
    framed = False         # inside the HUD ring: no own rings / grid / rain, head fills the circle
    style = "classic"      # "classic" = the original machine mask in the active theme; also available:
                           # "cartoon" = creator's cartoon portrait, crimson skin, animated (cartoon.py);
                           # "avatar" = drawn vector man (avatar.py); "classic" = teal machine mask
    _avatar = None
    _cartoon = None
    expressiveness = 1.0   # how fully emotions show (growth.py: restrained when new, fuller as he understands)
    _nod_t = -10.0         # start of a nod (agreeing, acknowledging)
    _shake_t = -10.0       # start of a head shake (refusing, disagreeing)
    _sacc = (0.0, 0.0)     # tiny involuntary eye movement (micro-saccade)
    _sacc_next = 0.0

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
        self.tint = [90.0, 160.0, 255.0] if self.style in ("avatar", "cartoon") else list(theme_tint()["idle"])
        self._rain = []
        self._rain_size = None
        self._glyphs = {}
        self._font = None
        self._emissive = None
        self._init_emotions()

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

    def _init_emotions(self):
        """Emotion state (also run after a live reload, when __init__ does not run again)."""
        self.weights = {e: 0.0 for e in EXPRESSIONS}      # what shows on the face now, eased 0..1
        self._felt = {}                                   # emotion -> [peak, started, until]
        self.base = {}                                    # what he carries all the time (nervous system, mood)
        self.p = {m: 0.0 for m in MUSCLES}                # blended muscle values this frame

    def nod(self):
        """A short nod: agreeing, or acknowledging what was said."""
        self._nod_t = self._clock

    def shake(self):
        """A short head shake: refusing or disagreeing."""
        self._shake_t = self._clock

    def feel(self, emotions, secs=7.0):
        """Feel emotions {name: 0..1} for about `secs`: each peaks quickly, then eases off. A stronger
        feeling replaces a weaker one of the same kind; different feelings blend (anger + fear...)."""
        if "weights" not in vars(self):
            self._init_emotions()
        for name, val in (emotions or {}).items():
            if name not in EXPRESSIONS or val <= 0:
                continue
            cur = self._felt.get(name)
            if cur and cur[2] > self._clock and self._level(cur) >= val:
                cur[2] = max(cur[2], self._clock + secs)    # same feeling again: it lasts longer
                continue
            self._felt[name] = [min(1.0, val), self._clock, self._clock + secs]

    def set_base(self, emotions):
        """The feelings he carries underneath everything (pain, fear, sadness, guilt...), 0..1. Events from
        what is said rise above this baseline and then settle back to it - never to an empty face."""
        self.base = {k: max(0.0, min(1.0, v)) for k, v in (emotions or {}).items() if k in EXPRESSIONS}

    def emote(self, kind, secs=6.0):
        """Older API: 'happy', 'angry', or 'neutral' (clears every feeling)."""
        if kind == "neutral":
            if "weights" not in vars(self):
                self._init_emotions()
            self._felt.clear()
            return
        self.feel({"happy": {"joy": 0.9}, "angry": {"anger": 1.0}}.get(kind, {kind: 0.8}), secs)

    def _level(self, felt):
        """Target intensity of one felt emotion now: full at first, sliding to 60% by the end of it."""
        peak, start, until = felt
        if self._clock >= until:
            return 0.0
        life = max(0.01, until - start)
        return peak * (1 - 0.4 * (self._clock - start) / life)

    def dominant(self):
        """(name, intensity) of the strongest emotion on the face, or ('calm', 0)."""
        w = getattr(self, "weights", None) or {}
        name, val = max(w.items(), key=lambda kv: kv[1], default=("calm", 0.0))
        return (name, val) if val >= 0.12 else ("calm", 0.0)

    # ------------------------------------------------------------ update
    def update(self, dt, t):
        self._clock = t
        if "weights" not in vars(self):
            self._init_emotions()
        for name in EXPRESSIONS:                   # ease every emotion toward what is felt right now
            felt = self._felt.get(name)
            target = max(self._level(felt) if felt else 0.0, getattr(self, "base", {}).get(name, 0.0))
            if felt and t >= felt[2]:
                del self._felt[name]
            cur = self.weights.get(name, 0.0)          # .get: a face from before new emotions were added
            k = ONSET if target > cur else FADE
            self.weights[name] = _ease(cur, target, min(1, dt * k))
        total = sum(self.weights.values())
        norm = 1.0 if total <= 1.25 else 1.25 / total     # several strong feelings: blend, never exaggerate
        for m in MUSCLES:
            self.p[m] = sum(w * EXPRESSIONS[e].get(m, 0.0) for e, w in self.weights.items()
                            if e in EXPRESSIONS) * norm * self.expressiveness
        # human eyes are never perfectly still: a small jump every fraction of a second
        if t >= self._sacc_next:
            self._sacc = (random.uniform(-0.06, 0.06), random.uniform(-0.05, 0.05))
            self._sacc_next = t + random.uniform(0.25, 0.9)
        # valence kept for older code: + pleasant, - unpleasant
        good = sum(self.weights[e] for e in ("joy", "amusement", "love", "pride", "relief"))
        bad = sum(self.weights[e] for e in ("anger", "sadness", "fear", "disgust", "contempt", "shame"))
        self.emotion = max(-1.0, min(1.0, good - bad))

        if self.style in ("avatar", "cartoon"):
            import avatar
            pal = avatar.AVATAR_TINT                         # the avatar's eyes glow crimson
        else:
            pal = theme_tint()                               # the console theme sets his base colour
        tgt = pal.get(self.state, pal["idle"])
        mix = min(1.0, total)
        if mix > 0.02:                           # optics take the colour of what he feels
            col = [sum(self.weights[e] * EMOTION_TINT[e][i] for e in EXPRESSIONS) / max(total, 1e-6)
                   for i in range(3)]
            tgt = tuple(c + (w - c) * mix for c, w in zip(tgt, col))
        self.tint = [_ease(c, g, min(1, dt * 4)) for c, g in zip(self.tint, tgt)]

        self._wander_t -= dt
        if self._wander_t <= 0:  # nobody to follow: scan the room
            if self.state == "thinking" and random.random() < 0.75:
                # thinking: like a person, he looks up and to the side while he works it out
                self.gaze_target = [random.choice((-1, 1)) * random.uniform(0.35, 0.7), random.uniform(-0.7, -0.35)]
            else:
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
                rate = max(0.35, 1 + self.p.get("bl", 0.0))      # fear blinks fast, love and sorrow slowly
                if random.random() < 0.15:
                    self._next_blink = t + 0.22                      # people often blink twice in a row
                else:
                    self._next_blink = t + random.uniform(2.5, 6.0) / rate

    # ------------------------------------------------------------ drawing helpers
    def _font_for(self, size):
        if self._font is None or self._font.get_height() != size:
            self._font = fontkit.inter(size)
        return self._font

    def _glyph(self, ch, color, size):
        key = (ch, color, size)
        if key not in self._glyphs:
            self._glyphs[key] = fontkit.inter(size, bold=True).render(ch, True, color)
        return self._glyphs[key]

    # ------------------------------------------------------------ main draw
    def draw(self, surf, rect, t):
        if self.style == "cartoon":
            import cartoon
            if cartoon.available():
                if self._cartoon is None:
                    self._cartoon = cartoon.Cartoon()
                return self._cartoon.draw(self, surf, rect, t)
            self.style = "avatar"                          # image missing: fall back to the drawn avatar
        if self.style == "avatar":
            import avatar
            if self._avatar is None:
                self._avatar = avatar.Avatar()
            return self._avatar.draw(self, surf, rect, t)
        W, H = surf.get_size()
        if self._emissive is None or self._emissive.get_size() != (W, H):
            self._emissive = pygame.Surface((W, H))
        em = self._emissive
        em.fill((0, 0, 0))

        s = min(rect.w, rect.h) / (600 if self.framed else 760)
        cx, cy = rect.centerx, rect.centery - 10 * s
        if "weights" not in vars(self):
            self._init_emotions()
        p = self.p
        # emotions move the whole head: sadness and shame look down/away, pride lifts the chin,
        # curiosity and confusion tilt it, fear trembles
        nod = shake = 0.0
        u = (t - self._nod_t) / 0.8
        if 0 <= u < 1:
            nod = 0.28 * math.sin(u * math.pi * 4) * (1 - u)          # two dips, fading
        u = (t - self._shake_t) / 0.9
        if 0 <= u < 1:
            shake = 0.32 * math.sin(u * math.pi * 5) * (1 - u)        # side to side, fading
        lx = max(-1.2, min(1.2, self.look[0] + p["gx"] * 0.45 + shake))
        ly = max(-1.2, min(1.2, self.look[1] + p["gy"] * 0.55 + nod))
        roll = p["ti"] * 0.5
        cr, sr = math.cos(roll), math.sin(roll)
        jx = p["tr"] * 1.6 * math.sin(t * 47)
        jy = p["tr"] * 1.2 * math.sin(t * 39 + 1.3) + 2.0 * math.sin(t * 1.15)   # + slow breathing
        tint = tuple(int(c) for c in self.tint)
        dim = tuple(int(c * 0.35) for c in tint)

        def P(x, y, depth=1.0):
            # project a face-space point: head roll, then parallax from the head turn, then tremor
            x, y = x * cr - y * sr, x * sr + y * cr
            return (cx + (x * (1 - abs(lx) * 0.08 * depth) + lx * 26 * depth + jx) * s,
                    cy + (y + ly * 16 * depth + jy) * s)

        def N(name):
            x, y, d = NODES[name]
            return P(x, y, d)

        if self.framed:                                   # the HUD ring frames him: a calm dark disc
            surf.fill(tc("stage", BG), rect)
            for k in range(1, 6):
                pygame.draw.circle(surf, (30, 6, 14), rect.center, int(min(rect.w, rect.h) * k / 11), 1)
        else:
            self._draw_backdrop(surf, rect, s, t, tint)
            self._draw_hud_rings(em, cx, cy, s, t, tint, dim)

        # head: faceted fill, shaded by head turn so one side catches light
        for tri in TRIS:
            pts = [N(n) for n in tri]
            mx = sum(NODES[n][0] for n in tri) / 3
            my = sum(NODES[n][1] for n in tri) / 3
            light = 0.5 + 0.5 * math.tanh((-mx / 120) * (0.4 + lx) - my / 500)
            base = _mixc(tc("surface", (9, 16, 28)), tc("primary", (0, 170, 255)), 0.04 + 0.16 * light)   # theme-shaded facet
            pygame.draw.polygon(surf, base, pts)
            pygame.draw.aalines(surf, tuple(min(255, c + 22) for c in base), True, pts)
        outline = [N(n) for n in OUTLINE]
        pygame.draw.aalines(em, tint, True, outline)
        pygame.draw.lines(em, dim, True, outline, max(2, int(4 * s)))

        self._draw_scanline(em, P, s, t, dim)
        self._draw_circuits(em, P, s, t, tint)

        # brows: angled plates that frown while thinking
        frown = {"thinking": 1.0, "listening": -0.4}.get(self.state, 0.3)
        for side in (-1, 1):
            # inner end: down in anger, up in sadness/fear/surprise; outer end: down in sadness;
            # one brow raised in curiosity (left) or confusion (right)
            lift = -p["ba"] * 24 if side == -1 else p["ba"] * 8
            inner = (side * 30, -88 + frown * 12 + p["bi"] * 24 + lift)
            outer = (side * 140, -112 - frown * 4 + p["bo"] * 22 + lift * 1.2)
            pts = [P(*inner), P(*outer), P(outer[0] - side * 10, outer[1] + 14),
                   P(inner[0] + side * 6, inner[1] + 12)]
            pygame.draw.polygon(surf, tc("surface_alt", (16, 30, 48), 0.12), pts)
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
        # only the face area is blurred (blurring the whole window every frame was the main CPU cost)
        box = rect.inflate(int(80 * s), int(80 * s)).clip(em.get_rect())
        if box.w > 0 and box.h > 0:
            sub = em.subsurface(box)
            surf.blit(sub, box.topleft, special_flags=pygame.BLEND_ADD)
            # the soft blur is the costliest step and changes slowly: rebuild it every other frame
            self._glow_n = getattr(self, "_glow_n", 0) + 1
            cached = getattr(self, "_glow_cache", None)
            if cached is None or cached[0] != box or self._glow_n % 2 == 0:
                small = pygame.transform.smoothscale(sub, (max(1, box.w // 4), max(1, box.h // 4)))
                tiny = pygame.transform.smoothscale(small, (max(1, box.w // 12), max(1, box.h // 12)))
                glow = pygame.transform.smoothscale(small, box.size)
                glow.blit(pygame.transform.smoothscale(tiny, box.size), (0, 0), special_flags=pygame.BLEND_ADD)
                cached = self._glow_cache = (box, glow)
            surf.blit(cached[1], box.topleft, special_flags=pygame.BLEND_ADD)

        if self.weights.get("anger", 0.0) > 0.05:
            self._draw_anger_aura(surf, outline, cx, cy, s, t)

        self._draw_mouth_grille(surf, P, s)

        if self.alert > 0:
            a = int(70 * self.alert)
            pygame.draw.rect(surf, _mixc((0, 0, 0), tc("primary", (0, 170, 255)), a / 255), rect, max(2, int(6 * s)))

    # ------------------------------------------------------------ parts
    AURA_MAX_OPACITY = 0.18                    # strongest the halo ever gets (creator: 10-20 %)

    def _draw_anger_aura(self, surf, outline, cx, cy, s, t):
        """Displeasure: a soft, semi-transparent teal halo hugging the head only (no frame). Drawn on its own
        alpha layer after the glow, so its opacity is exact: at most AURA_MAX_OPACITY, gently pulsing."""
        anger = min(1.0, self.weights.get("anger", 0.0))
        pulse = 0.8 + 0.2 * math.sin(t * 5)
        peak = 255 * self.AURA_MAX_OPACITY * anger * pulse
        xs, ys = [p[0] for p in outline], [p[1] for p in outline]
        pad = int(70 * s) + 8
        box = pygame.Rect(int(min(xs)) - pad, int(min(ys)) - pad, int(max(xs) - min(xs)) + 2 * pad,
                          int(max(ys) - min(ys)) + 2 * pad)
        layer = pygame.Surface(box.size, pygame.SRCALPHA)
        steps = 10                              # outermost (faintest) first; inner rings overwrite with more
        for i in reversed(range(steps)):
            scale = 1.02 + i * 0.022
            a = int(peak * (1 - i / steps) ** 1.4)
            ring = [(cx + (x - cx) * scale - box.x, cy + (y - cy) * scale - box.y) for x, y in outline]
            pygame.draw.lines(layer, (223, 30, 90, a), True, ring, max(4, int(12 * s)))
        w, h = box.size                         # soften: down- and up-scaling blurs the bands into one glow
        layer = pygame.transform.smoothscale(pygame.transform.smoothscale(layer, (max(1, w // 6), max(1, h // 6))),
                                             (w, h))
        surf.blit(layer, box.topleft)

    def _draw_backdrop(self, surf, rect, s, t, tint):
        # Keep the canvas on the theme's dark base while retaining subdued HUD details.
        surf.fill(tc("stage", BG), rect)

        hy = rect.y + rect.h * 0.74
        vx = rect.centerx
        col = tc("border", (6, 22, 38))
        for i in range(-12, 13):
            pygame.draw.line(surf, col, (vx + i * 18 * s, hy), (vx + i * 160 * s, rect.bottom))
        off = (t * 0.35) % 1
        for j in range(10):
            p = ((j + off) / 10) ** 2
            y = hy + p * (rect.bottom - hy)
            pygame.draw.line(surf, col, (rect.x, y), (rect.right, y))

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
                    shade = 64 if k == 0 else max(14, 38 - k * 3)
                    surf.blit(self._glyph(ch, _mixc((0, 0, 0), tc("primary", (0, 170, 255)), shade / 255 * 0.8), size),
                              (c["x"], y))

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
            col = tc("border", (11, 29, 48)) if k % 6 else dim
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
            pygame.draw.line(em, tuple(c // 2 for c in dim), P(-hw, y, 0.5), P(hw, y, 0.5), max(1, int(2 * s)))

    def _draw_circuits(self, em, P, s, t, tint):
        paths = [[(-120, -10), (-150, 20), (-150, 80), (-120, 110)],
                 [(-60, 60), (-70, 90), (-110, 100), (-120, 160)],
                 [(-30, -200), (-60, -215), (-110, -215)]]
        for side in (1, -1):
            for i, path in enumerate(paths):
                pts = [P(x * side, y, 0.8) for x, y in path]
                pygame.draw.aalines(em, tc("border", (17, 46, 75), 0.2), False, pts)
                # a pulse of light travelling along each trace
                u = (t * 0.6 + i * 0.37 + (0.5 if side < 0 else 0)) % 1
                seg = u * (len(pts) - 1)
                k = min(int(seg), len(pts) - 2)
                f = seg - k
                px = pts[k][0] + (pts[k + 1][0] - pts[k][0]) * f
                py = pts[k][1] + (pts[k + 1][1] - pts[k][1]) * f
                pygame.draw.circle(em, tint, (px, py), max(1.5, 2.5 * s))

    def _draw_eyes(self, surf, em, P, s, t, tint):
        p = self.p
        squint = {"thinking": 0.7, "listening": 1.15}.get(self.state, 1.0)
        squint *= max(0.35, 1 + p["eo"] * 0.6)              # fear/surprise widen, anger/disgust narrow
        open_ = max(0.04, (1 - self.blink) * squint)
        a, b = 62, 18 * open_
        lower = max(0.2, 1 - p["ll"] * 0.65)                 # smile: lower lid rises (happy squint)
        pupil = max(0.45, 1 + p["pu"] * 0.6)                 # fear: pinpoint pupils
        spin = max(0.2, 1 + p["sp"])                         # curiosity spins the iris, sorrow slows it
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
            gx = P(ex + (self.gaze[0] + self._sacc[0]) * 22, ey + (self.gaze[1] + self._sacc[1]) * 7)
            ox, oy = gx[0] - bx, gx[1] - by
            pygame.draw.circle(eye, tuple(int(c * 0.25) for c in tint), (ox, oy), 30 * s)
            for k in range(3):  # rotating iris segments
                r = 21 * s
                box = pygame.Rect(0, 0, r * 2, r * 2)
                box.center = (ox, oy)
                a0 = t * (3 if self.state == "thinking" else 1.2) * spin * side + k * 2.1
                pygame.draw.arc(eye, tint, box, a0, a0 + 1.2, max(1, int(2 * s)))
            pygame.draw.circle(eye, tint, (ox, oy), 10 * s * pupil)
            pygame.draw.circle(eye, (255, 220, 200), (ox, oy), 4 * s * pupil)
            mask = pygame.Surface((bw, bh))
            mask.fill((0, 0, 0))
            pygame.draw.polygon(mask, (255, 255, 255), [(x - bx, y - by) for x, y in pts])
            eye.blit(mask, (0, 0), special_flags=pygame.BLEND_MULT)
            em.blit(eye, (bx, by), special_flags=pygame.BLEND_ADD)
            pygame.draw.aalines(em, tuple(int(c * 0.6) for c in tint), True, pts)

    def _draw_nose(self, surf, em, P, s, dim):
        pygame.draw.aaline(surf, (12, 40, 65), P(0, -60), P(0, 10))
        for side in (-1, 1):
            vent = [P(side * 8, 22), P(side * 22, 34), P(side * 20, 40), P(side * 6, 30)]
            pygame.draw.polygon(surf, (3, 3, 4), vent)
            pygame.draw.aalines(em, tc("border", (12, 31, 50)), True, vent)

    def _mouth_rect(self, P, s):
        p = getattr(self, "p", None) or {}
        h = 12 + min(1.0, self.mouth + p.get("mo", 0.0) * 0.7) * 46     # surprise/fear/laughter open it
        half = 86 * max(0.6, 1 + p.get("mw", 0.0) * 0.3)                 # fear stretches, sorrow narrows
        x0, y0 = P(-half, 132 - h / 2)
        x1, y1 = P(half, 132 + h / 2)
        return pygame.Rect(int(x0), int(y0), int(x1 - x0), max(2, int(y1 - y0)))

    def _curve(self, u, s):
        """Vertical offset of the mouth at u (0..1 across): a smile lifts both corners, sorrow and anger
        drop them, contempt lifts one corner only (a smirk) and disgust raises one side of the lip."""
        p = getattr(self, "p", None) or {}
        both = -p.get("mc", 0.0) * 20 * s * (2 * u - 1) ** 2
        one = -p.get("ma", 0.0) * 16 * s * max(0.0, 2 * u - 1) ** 2
        return both + one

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
            pygame.draw.line(surf, (28, 5, 12), (x, r.y + 2 + off), (x, r.bottom - 3 + off), max(1, int(2 * s)))
