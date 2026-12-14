"""world.py - Skynet's world and body.

A small living world drawn in the centre stage when VIEW is set to FULL CHARACTER:
- three places: HOME (kitchen, living room, bedroom, garden, car), CITY (cafe, cinema, bench, kirana store,
  traffic, people, auto-rickshaws) and BEACH (sea, waves, palm trees, coconut-water stall); a road trip
  between them in his car
- the real sky: sun and moon follow the PC clock (sunrise/sunset for Nashik through the year), the real
  moon phase, stars, drifting clouds, rain now and then; lights come on at night
- a full body: walks, runs, waves, namaste, shakes hands, hugs, sits, sleeps, eats, drinks, cooks, swims,
  dances, jumps, claps, exercises, pets the dog, looks at the sky, cries
- pets: Sheru the dog (follows him everywhere, rides in the car) and Minu the cat (stays home)
- needs like a human: hunger, thirst, energy, love, fun. They rise and fall in real time; when nobody gives
  orders he lives on his own: drinks when thirsty, eats when hungry, sleeps at night, goes to the beach for
  the sunset, plays with Sheru when lonely.

This is a simulation on the creator's screen. It never touches the real world.
"""
import json
import math
import os
import random
import re
import time

import pygame

HERE = os.path.dirname(os.path.abspath(__file__))
SAVE = os.path.join(HERE, "world.json")

PLACES = ("home", "city", "beach")
PLACE_NAME = {"home": "HOME", "city": "CITY", "beach": "BEACH", "road": "ON THE ROAD"}

# named spots in each place, as a fraction of the stage width
SPOTS = {
    "home": {"fridge": .10, "stove": .165, "sink": .215, "table": .305, "tv": .37, "sofa": .45,
             "bed": .625, "door": .705, "bowl": .78, "doghouse": .835, "car": .915, "cat": .49},
    "city": {"cafe": .245, "cinema": .43, "bench": .585, "shop": .78, "car": .925},
    "beach": {"sea": .2, "shore": .47, "stall": .72, "palm": .58, "car": .925},
}
WALK = {"home": (.05, .86), "city": (.04, .88), "beach": (.45, .88)}

# action -> where it happens (place -> spot) or None for "right here"; duration in seconds (None = until woken)
ACTIONS = {
    "eat":       ({"home": "table", "city": "cafe", "beach": "stall"}, 10),
    "drink":     ({"home": "sink", "city": "cafe", "beach": "stall"}, 6),
    "cook":      ({"home": "stove"}, 9),
    "sleep":     ({"home": "bed"}, None),
    "sit":       ({"home": "sofa", "city": "bench", "beach": "shore"}, 25),
    "swim":      ({"beach": "sea"}, 20),
    "pet_cat":   ({"home": "cat"}, 8),
    "pet":       (None, 8),
    "wave":      (None, 4),
    "namaste":   (None, 4),
    "clap":      (None, 4),
    "dance":     (None, 12),
    "jump":      (None, 3.2),
    "exercise":  (None, 12),
    "handshake": (None, 5),
    "hug":       (None, 5),
    "look":      (None, 12),
    "cry":       (None, 7),
    "stretch":   (None, 3),
    "idle":      (None, 0),
}
DOING = {"eat": "eating", "drink": "drinking", "cook": "cooking", "sleep": "sleeping", "sit": "sitting",
         "swim": "swimming in the sea", "pet": "petting Sheru", "pet_cat": "petting Minu", "wave": "waving",
         "namaste": "doing namaste", "clap": "clapping", "dance": "dancing", "jump": "jumping",
         "exercise": "exercising", "handshake": "shaking hands with Amol", "hug": "hugging Amol",
         "look": "watching the sky", "cry": "crying", "stretch": "stretching", "idle": "standing",
         "walk": "walking", "run": "running", "drive": "driving"}
EFFECTS = {"eat": {"hunger": -70, "fun": 5}, "drink": {"thirst": -75}, "cook": {"fun": 10, "hunger": 4},
           "swim": {"fun": 30, "thirst": 10, "energy": -8}, "pet": {"love": 18, "fun": 8},
           "pet_cat": {"love": 15, "fun": 6}, "dance": {"fun": 22, "energy": -4, "thirst": 4},
           "exercise": {"energy": -10, "hunger": 8, "thirst": 10, "fun": 6}, "handshake": {"love": 12},
           "hug": {"love": 30}, "look": {"fun": 12}, "sit": {"energy": 4, "fun": 6}, "wave": {"love": 3},
           "namaste": {"love": 3}, "clap": {"fun": 4}, "jump": {"fun": 5, "energy": -2}}

# real-time rates per second (hunger/thirst rise; energy, love, fun fall)
RATES = {"hunger": 100 / (5 * 3600), "thirst": 100 / (3 * 3600), "energy": -100 / (16 * 3600),
         "love": -100 / (6 * 3600), "fun": -100 / (2 * 3600)}

ORDERS = (
    (r"\b(?:shake (?:my |your )?hands?|handshake)\b", "handshake"),
    (r"\bhug\b", "hug"),
    (r"\bnamaste\b|\bnamaskar\b|\bpranam\b", "namaste"),
    (r"\bwave\b|\bwaving\b|\bsay (?:hi|hello|bye)\b", "wave"),
    (r"\bdanc(?:e|ing)\b", "dance"),
    (r"\bjump", "jump"),
    (r"\bclap", "clap"),
    (r"\b(?:exercise|work ?out|jumping jacks|gym)\b", "exercise"),
    (r"\bswim", "swim"),
    (r"\b(?:pet|play with|cuddle|feed) (?:the )?(?:cat|minu)\b", "pet_cat"),
    (r"\b(?:pet|play with|cuddle|feed) (?:the )?(?:dog|sheru)\b|\bpet (?:him|her)\b", "pet"),
    (r"\bwake up\b", "stretch"),
    (r"\b(?:go to (?:bed|sleep)|sleep|take a nap|nap)\b", "sleep"),
    (r"\bcook", "cook"),
    (r"\b(?:eat|have (?:lunch|dinner|breakfast|food|a snack))\b", "eat"),
    (r"\b(?:drink|have (?:water|tea|chai|coffee|coconut water))\b", "drink"),
    (r"\b(?:look at|watch) (?:the )?(?:sky|sun|moon|sunset|sunrise|stars)\b", "look"),
    (r"\bsit(?: down)?\b|\brelax\b|\bwatch tv\b", "sit"),
    (r"\bcry\b", "cry"),
    (r"\b(?:go|drive|come|ride)(?: back)? (?:to )?home\b|\bgo back\b", "go:home"),
    (r"\b(?:go|drive) (?:to )?(?:the )?beach\b|\bsea ?side\b", "go:beach"),
    (r"\b(?:go|drive) (?:to )?(?:the )?(?:city|town|market|cafe|downtown|shopping|mall)\b|\bgo out\b", "go:city"),
    (r"\b(?:ride|drive|take|get in(?:to)?|sit in) (?:the |your |a |my )?car\b|\b(?:go for a |take a )?(?:drive|ride)\b|"
     r"\bdriving\b|\bcar ride\b|\bjoy ?ride\b", "drive"),
    (r"\b(?:go for a )?run\b|\brunning\b", "run"),
    (r"\b(?:go for a )?walk\b|\bwalking\b", "walk"),
    (r"^(?:skynet[\s,]*)?(?:stand up|stand still|freeze)$", "stop"),
)
GREETING = re.compile(r"^\s*(?:hi|hii+|hello|hey|namaste|good (?:morning|afternoon|evening|night)|"
                      r"hola|yo)\b", re.I)
LOVE_SAID = re.compile(r"\b(?:i love you|love you|miss(?:ed)? you|proud of you)\b", re.I)


def clamp(v, a=0.0, b=100.0):
    return max(a, min(b, v))


def lerp(a, b, k):
    return a + (b - a) * k


def mix(c1, c2, k):
    k = max(0.0, min(1.0, k))
    return tuple(int(c1[i] + (c2[i] - c1[i]) * k) for i in range(3))


def shade(c, light):
    """Darken a colour for the time of day (light 1 = noon, ~0.35 = night), with a blue night cast."""
    night = (18, 24, 52)
    return tuple(int(c[i] * light + night[i] * (1 - light) * 0.55) for i in range(3))


# ---------------------------------------------------------------- the sky: real sun, real moon
def sun_times(now=None):
    """Approximate sunrise/sunset (hours, local) for Nashik through the year."""
    lt = time.localtime(now)
    doy = lt.tm_yday
    day_len = 12.1 + 1.1 * math.cos(2 * math.pi * (doy - 172) / 365.0)
    noon = 12.55 + 0.25 * math.sin(2 * math.pi * (doy - 80) / 365.0) * 0.0  # solar noon ~12:33 IST
    return noon - day_len / 2, noon + day_len / 2


def moon_phase(now=None):
    """0 = new, 0.5 = full (synodic month from a known new moon)."""
    days = ((now or time.time()) - 947182440) / 86400.0          # 2000-01-06 18:14 UTC
    return (days / 29.530588853) % 1.0


def daylight(now=None):
    """(light 0..1, sun_frac or None, hour). Light eases over ~45 minutes around sunrise and sunset."""
    lt = time.localtime(now)
    hour = lt.tm_hour + lt.tm_min / 60 + lt.tm_sec / 3600
    rise, sset = sun_times(now)
    edge = 0.75
    if hour < rise - edge or hour > sset + edge:
        light = 0.0
    elif hour < rise + edge:
        light = (hour - (rise - edge)) / (2 * edge)
    elif hour > sset - edge:
        light = ((sset + edge) - hour) / (2 * edge)
    else:
        light = 1.0
    frac = (hour - rise) / (sset - rise) if rise - 0.3 <= hour <= sset + 0.3 else None
    return max(0.0, min(1.0, light)), frac, hour


def time_phrase(hour):
    if 4.5 <= hour < 7.5:
        return "dawn"
    if hour < 4.5 or hour >= 21:
        return "night"
    if hour < 12:
        return "morning"
    if hour < 16.5:
        return "afternoon"
    if hour < 19:
        return "evening"
    return "late evening"


# ---------------------------------------------------------------- the body
SKYNET_LOOK = {"skin": (196, 150, 120), "hair": (40, 30, 26), "jacket": (34, 30, 34), "shirt": (60, 60, 66),
               "pants": (44, 48, 62), "shoes": (20, 18, 20), "glasses": True, "eyes": (255, 40, 60)}
AMOL_LOOK = {"skin": (170, 118, 84), "hair": (24, 20, 20), "jacket": (52, 98, 170), "shirt": (52, 98, 170),
             "pants": (60, 56, 52), "shoes": (70, 46, 30), "glasses": False, "eyes": None}


def _pt(o, ang, L, face):
    a = math.radians(ang)
    return (o[0] + math.sin(a) * L * face, o[1] + math.cos(a) * L)


def _ik(s, t, l1, l2, bend):
    """Two-bone IK: elbow position for shoulder s reaching target t (bend = +1/-1 picks the side)."""
    dx, dy = t[0] - s[0], t[1] - s[1]
    d = max(1e-3, min(l1 + l2 - 1e-3, math.hypot(dx, dy)))
    a = math.atan2(dy, dx)
    c = (l1 * l1 + d * d - l2 * l2) / (2 * l1 * d)
    b = math.acos(max(-1.0, min(1.0, c)))
    ang = a + b * bend
    return (s[0] + math.cos(ang) * l1, s[1] + math.sin(ang) * l1)


def _rot(p, o, deg):
    a = math.radians(deg)
    x, y = p[0] - o[0], p[1] - o[1]
    return (o[0] + x * math.cos(a) - y * math.sin(a), o[1] + x * math.sin(a) + y * math.cos(a))


def _limb(surf, a, b, w, col):
    w = max(2, int(w))
    pygame.draw.line(surf, col, a, b, w)
    pygame.draw.circle(surf, col, (int(a[0]), int(a[1])), w // 2)
    pygame.draw.circle(surf, col, (int(b[0]), int(b[1])), w // 2)


def pose_for(name, t, k=0.0):
    """Joint angles (degrees) for an action at time t; k = 0..1 progress. Side view unless 'front'."""
    p = {"lean": 0, "head": 0, "ls": 4, "le": 8, "rs": -4, "re": 8, "lh": 0, "lk": 0, "rh": 0, "rk": 0,
         "lift": 0.0, "seat": None, "rot": 0, "front": False, "hold": None, "lhand": None, "rhand": None,
         "mouth": 0.0, "dress": False}
    br = math.sin(t * 2.0)
    if name in ("idle", "talk"):
        p.update(front=True, ls=8 + br, rs=8 + br, le=-6, re=-6, lift=br * 0.004)
    elif name in ("walk", "run"):
        sp, amp = (7.5, 34) if name == "run" else (5.2, 24)
        ph = t * sp
        sw = math.sin(ph)
        p.update(lh=sw * amp, rh=-sw * amp, lk=max(0, -math.cos(ph)) * amp * 1.6,
                 rk=max(0, math.cos(ph)) * amp * 1.6, ls=-sw * amp * 0.9, rs=sw * amp * 0.9,
                 le=25 if name == "walk" else 85, re=25 if name == "walk" else 85,
                 lean=4 if name == "walk" else 12, lift=abs(math.cos(ph)) * (0.012 if name == "walk" else 0.03))
    elif name == "wave":
        p.update(front=True, rs=150, re=-(25 + 30 * math.sin(t * 9)), ls=6, le=-6, head=-4)
    elif name == "namaste":
        nod = max(0, math.sin(k * math.pi)) * 14
        p.update(front=True, lhand=(-0.012, 0.11 + nod * 0.002), rhand=(0.012, 0.11 + nod * 0.002),
                 head=nod, lean=nod * 0.5)
    elif name == "clap":
        g = abs(math.sin(t * 7)) * 0.07
        p.update(front=True, lhand=(-0.01 - g, 0.2), rhand=(0.01 + g, 0.2))
    elif name == "dance":
        a = math.sin(t * 6)
        p.update(front=True, ls=110 + 50 * a, le=-40, rs=110 - 50 * a, re=-40, lh=8 + 6 * a, rh=8 - 6 * a,
                 lk=10 + 12 * max(0, a), rk=10 + 12 * max(0, -a), lift=abs(math.sin(t * 6)) * 0.025,
                 head=a * 8)
    elif name == "jump":
        ph = (t * 1.25) % 1.0
        up = max(0.0, math.sin(ph * math.pi * 2)) if ph < 0.5 else 0.0
        crouch = 0 if up > 0 else math.sin((ph - 0.5) * 2 * math.pi) ** 2
        p.update(front=True, lift=up * 0.18, lk=40 * crouch, rk=40 * crouch, lh=20 * crouch,
                 rh=20 * crouch, ls=40 + 120 * up, rs=40 + 120 * up, le=-10, re=-10)
    elif name == "exercise":
        a = (math.sin(t * 5) + 1) / 2
        p.update(front=True, ls=10 + 160 * a, rs=10 + 160 * a, le=-5, re=-5, lh=4 + 16 * a, rh=4 + 16 * a,
                 lift=a * 0.02)
    elif name == "handshake":
        pump = math.sin(t * 9) * 6 if k > 0.15 else 0
        p.update(rs=58 + pump, re=22, ls=2, le=10)
    elif name == "hug":
        p.update(ls=78, le=48, rs=86, re=40, lean=6, head=6)
    elif name == "sit":
        p.update(seat=0.24, lh=88, rh=82, lk=88, rk=84, ls=14, le=40, rs=10, re=44, lean=-4)
    elif name == "sit_ground":
        p.update(seat=0.05, lh=86, rh=80, lk=20, rk=60, ls=-24, le=0, rs=-30, re=0, lean=-14, head=-12)
    elif name == "eat":
        bite = (math.sin(t * 2.4) + 1) / 2
        p.update(seat=0.24, lh=88, rh=82, lk=88, rk=84, rs=20 + 25 * bite, re=40 + 95 * bite, ls=20, le=60,
                 hold="food", mouth=bite * 0.6)
    elif name == "drink":
        sip = min(1.0, k * 4) if k < 0.8 else max(0.0, (1 - k) * 5)
        p.update(rs=10 + 30 * sip, re=30 + 110 * sip, head=-14 * sip, hold="glass", ls=2, le=8)
    elif name == "cook":
        a = t * 4
        p.update(rs=42 + 6 * math.sin(a), re=40 + 10 * math.cos(a), ls=40, le=55, lean=8, head=14,
                 hold="spoon")
    elif name == "sleep":
        b = math.sin(t * 1.1) * 2
        p.update(rot=-90, ls=10, le=30, rs=6, re=40 + b, lh=4, rh=-2, lk=10, rk=4, head=-6)
    elif name == "swim":
        a = t * 4
        p.update(rot=-78, ls=(math.degrees(a) % 360), le=10, rs=((math.degrees(a) + 180) % 360), re=10,
                 lh=math.sin(a * 2) * 18, rh=-math.sin(a * 2) * 18, lk=10, rk=10, head=-55)
    elif name == "pet":
        s = math.sin(t * 3.4) * 10
        p.update(lk=95, rk=60, lh=70, rh=10, lean=34, rs=68 + s, re=10, ls=30, le=30, head=20,
                 lift=-0.0)
    elif name == "look":
        p.update(head=-34, ls=-10, le=60, rs=-12, re=64, lean=-4)
    elif name == "cry":
        sob = math.sin(t * 7) * 2
        p.update(front=True, head=26 + sob, lhand=(-0.02, -0.02), rhand=(0.02, -0.02), lean=10)
    elif name == "stretch":
        a = math.sin(min(1.0, k) * math.pi)
        p.update(front=True, ls=10 + 160 * a, rs=10 + 160 * a, le=-10, re=-10, head=-14 * a, mouth=0.7 * a)
    return p


def draw_person(surf, x, gy, s, pose, look, face=1, light=1.0, speaking=False, t=0.0, mood=0.0):
    """An articulated person standing on ground line gy, height ~s px. face = +1 right / -1 left.
    Returns the head centre (for bubbles)."""
    P = pose
    L = {"torso": 0.30 * s, "neck": 0.04 * s, "ua": 0.165 * s, "fa": 0.155 * s, "th": 0.235 * s,
         "sh": 0.235 * s, "head": 0.068 * s}
    col = {k: shade(v, light) for k, v in look.items() if isinstance(v, tuple)}
    back = {k: shade(v, light * 0.78) for k, v in look.items() if isinstance(v, tuple)}
    front = P["front"]
    hip = [x, 0.0]
    # legs relative to hip, then ground the lowest foot
    legs = {}
    for side in ("l", "r"):
        if front:
            dx = (-1 if side == "l" else 1) * 0.045 * s
            o = (dx, 0)
            ka = P[side + "h"] * (-1 if side == "l" else 1)
            knee = (o[0] + math.sin(math.radians(ka)) * L["th"], o[1] + math.cos(math.radians(ka)) * L["th"])
            sa = ka - P[side + "k"] * 0.0
            foot = (knee[0] + math.sin(math.radians(sa)) * L["sh"] * 0.98,
                    knee[1] + math.cos(math.radians(P[side + "k"] * 0.6)) * L["sh"])
        else:
            o = (0, 0)
            knee = _pt(o, P[side + "h"], L["th"], face)
            foot = _pt(knee, P[side + "h"] - P[side + "k"], L["sh"], face)
        legs[side] = (o, knee, foot)
    if P["seat"] is not None:
        hy = gy - P["seat"] * s
    else:
        low = max(legs["l"][2][1], legs["r"][2][1])
        hy = gy - low
    hy -= P["lift"] * s
    hip = (x, hy)
    lean = P["lean"]
    neck = _pt(hip, 180 - lean, L["torso"], face) if not front else (x, hy - L["torso"])
    head_c = _pt(neck, 180 - lean - P["head"] * 0.6, L["neck"] + L["head"], face) if not front else \
        (x + math.sin(math.radians(P["head"] * 0.3)) * 2, neck[1] - L["neck"] - L["head"] + P["head"] * 0.05)
    sh_y = 0.035 * s
    pts = {"hip": hip, "neck": neck, "head": head_c}
    arms = {}
    for side in ("l", "r"):
        if front:
            sd = -1 if side == "l" else 1
            sh = (neck[0] + sd * 0.085 * s, neck[1] + sh_y)
            tgt = P[side + "hand"]
            if tgt is not None:
                hand = (neck[0] + tgt[0] * s * 3.0, neck[1] + tgt[1] * s * 3.0)
                el = _ik(sh, hand, L["ua"], L["fa"], -sd)
                el = (el[0] + sd * 0.02 * s, el[1])
            else:
                a = P[side + "s"]
                el = (sh[0] + math.sin(math.radians(a)) * L["ua"] * sd, sh[1] + math.cos(math.radians(a)) * L["ua"])
                fa = a + P[side + "e"]
                hand = (el[0] + math.sin(math.radians(fa)) * L["fa"] * sd, el[1] + math.cos(math.radians(fa)) * L["fa"])
        else:
            sh = _pt(neck, 180 - lean, -sh_y, face)
            el = _pt(sh, P[side + "s"] + lean, L["ua"], face)
            hand = _pt(el, P[side + "s"] + lean + P[side + "e"], L["fa"], face)
        arms[side] = (sh, el, hand)
    # whole-body rotation (lying in bed, swimming)
    if P["rot"]:
        r = P["rot"] * face
        R = lambda q: _rot(q, hip, r)
        legs = {k: (R((hip[0] + v[0][0], hip[1] + v[0][1])), R((hip[0] + v[1][0], hip[1] + v[1][1])),
                    R((hip[0] + v[2][0], hip[1] + v[2][1]))) for k, v in legs.items()}
        arms = {k: tuple(R(q) for q in v) for k, v in arms.items()}
        pts = {k: R(v) for k, v in pts.items()}
        neck, head_c = pts["neck"], pts["head"]
    else:
        legs = {k: ((hip[0] + v[0][0], hip[1] + v[0][1]), (hip[0] + v[1][0], hip[1] + v[1][1]),
                    (hip[0] + v[2][0], hip[1] + v[2][1])) for k, v in legs.items()}

    def leg(side, c):
        o, k_, f = legs[side]
        _limb(surf, o, k_, 0.075 * s, c["pants"])
        _limb(surf, k_, f, 0.062 * s, c["pants"])
        fx = 1 if front else face
        toe = (f[0] + fx * 0.05 * s * (0 if front else 1), f[1])
        _limb(surf, (f[0] - (0.0 if front else fx * 0.01 * s), f[1]), toe if not front else (f[0], f[1] + 2),
              0.045 * s, c["shoes"])

    def arm(side, c):
        sh, el, hand = arms[side]
        _limb(surf, sh, el, 0.058 * s, c["jacket"])
        _limb(surf, el, hand, 0.046 * s, c["jacket"])
        pygame.draw.circle(surf, c["skin"], (int(hand[0]), int(hand[1])), max(2, int(0.026 * s)))

    if front:
        leg("l", col)
        leg("r", col)
    else:
        leg("r", back)
        arm("r", back) if P["hold"] is None else None
    # torso
    tw = 0.13 * s if not look.get("dress") else 0.12 * s
    _limb(surf, hip, neck, tw, col["jacket"])
    if front and look.get("glasses"):                          # open jacket, shirt underneath
        mid = ((hip[0] + neck[0]) / 2, (hip[1] + neck[1]) / 2)
        _limb(surf, (mid[0], neck[1] + 0.03 * s), (mid[0], hip[1] - 0.02 * s), 0.035 * s, col["shirt"])
    if look.get("dress"):
        base = 0.11 * s
        pygame.draw.polygon(surf, col["shirt"], [(hip[0] - base * 0.4, hip[1] - 0.06 * s),
                                                 (hip[0] + base * 0.4, hip[1] - 0.06 * s),
                                                 (hip[0] + base, hip[1] + 0.2 * s),
                                                 (hip[0] - base, hip[1] + 0.2 * s)])
    if not front:
        leg("l", col)
    # held items
    if P["hold"] and not front:
        hx, hy2 = arms["r"][2]
        if P["hold"] == "glass":
            pygame.draw.rect(surf, shade((180, 210, 230), light), (hx - 0.018 * s, hy2 - 0.05 * s, 0.036 * s, 0.06 * s))
            pygame.draw.rect(surf, shade((90, 150, 220), light), (hx - 0.016 * s, hy2 - 0.03 * s, 0.032 * s, 0.035 * s))
        elif P["hold"] == "food":
            pygame.draw.circle(surf, shade((214, 150, 60), light), (int(hx), int(hy2 - 0.02 * s)), max(3, int(0.028 * s)))
        elif P["hold"] == "spoon":
            _limb(surf, (hx, hy2), (hx + face * 0.02 * s, hy2 + 0.09 * s), 0.012 * s, shade((190, 190, 196), light))
    # head
    hr = L["head"]
    hc = (int(head_c[0]), int(head_c[1]))
    _limb(surf, neck, head_c, 0.05 * s, col["skin"])
    pygame.draw.circle(surf, col["skin"], hc, int(hr))
    # hair: flat-top cap
    hair_rect = pygame.Rect(0, 0, int(hr * 2.1), int(hr * 1.2))
    hair_rect.midbottom = (hc[0] - (0 if front else face * hr * 0.12), hc[1] - int(hr * 0.25))
    if not P["rot"]:
        pygame.draw.ellipse(surf, col["hair"], hair_rect)
        pygame.draw.rect(surf, col["hair"], (hair_rect.x + 1, hair_rect.y, hair_rect.w - 2, hair_rect.h // 2))
    else:
        pygame.draw.circle(surf, col["hair"], (int(hc[0] - math.cos(math.radians(P["rot"])) * hr * 0.4 * face),
                                               int(hc[1] - hr * 0.3)), int(hr * 0.75))
    eye_y = hc[1] - int(hr * 0.1)
    glow = look.get("eyes")
    if not P["rot"] or P["rot"] > -85:
        if front:
            for sd in (-1, 1):
                ex = hc[0] + sd * int(hr * 0.42)
                if look.get("glasses"):
                    pygame.draw.rect(surf, (12, 12, 16), (ex - int(hr * 0.36), eye_y - int(hr * 0.18), int(hr * 0.72), int(hr * 0.34)), border_radius=2)
                    if glow and light < 0.6:
                        pygame.draw.circle(surf, glow, (ex, eye_y), max(1, int(hr * 0.12)))
                else:
                    pygame.draw.circle(surf, (30, 20, 20), (ex, eye_y), max(1, int(hr * 0.1)))
            if look.get("glasses"):
                pygame.draw.line(surf, (12, 12, 16), (hc[0] - int(hr * 0.08), eye_y), (hc[0] + int(hr * 0.08), eye_y), 2)
            # mouth: speaking opens it, mood bends it
            mo = P["mouth"] + (abs(math.sin(t * 13)) * 0.6 if speaking else 0)
            my = hc[1] + int(hr * 0.5)
            mw = int(hr * 0.5)
            if mo > 0.12:
                pygame.draw.ellipse(surf, (70, 20, 24), (hc[0] - mw // 2, my - int(hr * 0.12 * mo), mw, max(2, int(hr * 0.35 * mo))))
            else:
                bend = int(mood * hr * 0.16)
                pygame.draw.lines(surf, (90, 40, 40), False, [(hc[0] - mw // 2, my - bend), (hc[0], my), (hc[0] + mw // 2, my - bend)], 2)
        else:
            ex = hc[0] + face * int(hr * 0.55)
            if look.get("glasses"):
                pygame.draw.rect(surf, (12, 12, 16), (ex - int(hr * 0.35) if face > 0 else ex - int(hr * 0.15),
                                                      eye_y - int(hr * 0.17), int(hr * 0.5), int(hr * 0.32)), border_radius=2)
                if glow and light < 0.6:
                    pygame.draw.circle(surf, glow, (ex, eye_y), max(1, int(hr * 0.1)))
            elif P["rot"] != -90:
                pygame.draw.circle(surf, (30, 20, 20), (ex, eye_y), max(1, int(hr * 0.1)))
            mo = P["mouth"] + (abs(math.sin(t * 13)) * 0.5 if speaking else 0)
            pygame.draw.line(surf, (90, 40, 40), (hc[0] + face * int(hr * 0.45), hc[1] + int(hr * 0.5)),
                             (hc[0] + face * int(hr * 0.85), hc[1] + int(hr * (0.45 - 0.1 * mo))), 2)
    if front or P["hold"] is not None:
        if front:
            arm("l", col)
            arm("r", col)
        else:
            arm("r", col)
    if not front:
        arm("l", col) if P["hold"] is None else arm("l", back)
    return head_c


# ---------------------------------------------------------------- pets and the car
def draw_dog(surf, x, gy, s, face, t, state, light):
    """Sheru: brown Indian dog with a white chest. state: walk / sit / lie / happy."""
    body = shade((150, 96, 52), light)
    dark = shade((92, 58, 32), light)
    white = shade((230, 222, 206), light)
    h = 0.30 * s
    by = gy - h * 0.62 if state != "lie" else gy - h * 0.25
    bl = h * 1.25
    walk = state == "walk"
    for i, ox in enumerate((-0.42, -0.3, 0.32, 0.44)):
        if state == "lie":
            continue
        sw = math.sin(t * 10 + i * math.pi) * (h * 0.14 if walk else 0)
        lx = x + face * (ox * bl) + face * sw
        top = by + h * 0.1
        if state == "sit" and ox < 0:
            continue
        _limb(surf, (x + face * ox * bl, top), (lx, gy - 2), h * 0.12, dark if i % 2 else body)
    if state == "sit":
        pygame.draw.ellipse(surf, body, (x - face * bl * 0.45 - h * 0.35, gy - h * 0.45, h * 0.7, h * 0.45))
        bodyrect = pygame.Rect(0, 0, bl * 0.8, h * 0.5)
        bodyrect.center = (x - face * bl * 0.1, by + h * 0.05)
        pygame.draw.ellipse(surf, body, bodyrect)
    else:
        bodyrect = pygame.Rect(0, 0, bl, h * 0.5)
        bodyrect.center = (x, by)
        pygame.draw.ellipse(surf, body, bodyrect)
    wag = math.sin(t * (18 if state in ("happy", "walk") else 4)) * (22 if state != "lie" else 8)
    tb = (x - face * bl * 0.48, by - h * 0.05)
    tt = _pt(tb, 180 - 50 * face * 0 - wag, h * 0.45, -face)
    tt = (tb[0] - face * h * 0.3, tb[1] - h * 0.35 + wag * 0.4)
    _limb(surf, tb, tt, h * 0.1, body)
    hc = (x + face * bl * 0.55, by - h * (0.42 if state != "lie" else 0.15))
    _limb(surf, (x + face * bl * 0.35, by - h * 0.05), hc, h * 0.28, body)
    pygame.draw.circle(surf, white, (int(x + face * bl * 0.38), int(by + h * 0.05)), int(h * 0.16))
    pygame.draw.circle(surf, body, (int(hc[0]), int(hc[1])), int(h * 0.24))
    snout = (hc[0] + face * h * 0.28, hc[1] + h * 0.06)
    pygame.draw.ellipse(surf, body, (snout[0] - h * 0.18, snout[1] - h * 0.1, h * 0.36, h * 0.2))
    pygame.draw.circle(surf, (20, 14, 12), (int(snout[0] + face * h * 0.16), int(snout[1] - h * 0.02)), max(2, int(h * 0.05)))
    ear = [(hc[0] - face * h * 0.05, hc[1] - h * 0.18), (hc[0] - face * h * 0.22, hc[1] - h * 0.02),
           (hc[0] - face * h * 0.12, hc[1] + h * 0.14)]
    pygame.draw.polygon(surf, dark, ear)
    if state != "lie":
        pygame.draw.circle(surf, (16, 12, 10), (int(hc[0] + face * h * 0.1), int(hc[1] - h * 0.06)), max(1, int(h * 0.04)))
    else:
        pygame.draw.line(surf, (16, 12, 10), (hc[0] + face * h * 0.04, hc[1] - h * 0.05), (hc[0] + face * h * 0.14, hc[1] - h * 0.05), 1)
    return (hc[0], hc[1] - h * 0.3)


def draw_cat(surf, x, gy, s, face, t, state, light):
    """Minu: grey tabby. state: sit / walk / sleep."""
    fur = shade((128, 128, 136), light)
    dark = shade((80, 80, 88), light)
    h = 0.2 * s
    if state == "sleep":
        pygame.draw.ellipse(surf, fur, (x - h * 0.6, gy - h * 0.45, h * 1.2, h * 0.45))
        pygame.draw.circle(surf, fur, (int(x + face * h * 0.45), int(gy - h * 0.3)), int(h * 0.22))
        _limb(surf, (x - face * h * 0.5, gy - h * 0.1), (x + face * h * 0.2, gy - h * 0.02), h * 0.1, dark)
        return (x, gy - h * 0.6)
    if state == "sit":
        pygame.draw.ellipse(surf, fur, (x - h * 0.35, gy - h * 0.85, h * 0.7, h * 0.85))
        hc = (x + face * h * 0.08, gy - h * 0.95)
    else:
        for i, ox in enumerate((-0.35, 0.35)):
            sw = math.sin(t * 9 + i * 2) * h * 0.1
            _limb(surf, (x + face * ox * h, gy - h * 0.4), (x + face * ox * h + sw, gy - 1), h * 0.1, dark)
        pygame.draw.ellipse(surf, fur, (x - h * 0.55, gy - h * 0.62, h * 1.1, h * 0.38))
        hc = (x + face * h * 0.55, gy - h * 0.72)
    sway = math.sin(t * 2.2) * h * 0.25
    tail_base = (x - face * h * (0.3 if state == "sit" else 0.5), gy - h * 0.3)
    pygame.draw.lines(surf, dark, False, [tail_base, (tail_base[0] - face * h * 0.3, tail_base[1] - h * 0.3),
                                          (tail_base[0] - face * h * 0.2 + sway, tail_base[1] - h * 0.75)], max(2, int(h * 0.09)))
    pygame.draw.circle(surf, fur, (int(hc[0]), int(hc[1])), int(h * 0.24))
    for sd in (-1, 1):
        ex = hc[0] + sd * h * 0.13
        pygame.draw.polygon(surf, fur, [(ex - h * 0.08, hc[1] - h * 0.12), (ex + h * 0.08, hc[1] - h * 0.12),
                                        (ex + sd * h * 0.04, hc[1] - h * 0.36)])
        pygame.draw.circle(surf, (190, 210, 90), (int(hc[0] + sd * h * 0.09 + face * h * 0.04), int(hc[1] - h * 0.02)), max(1, int(h * 0.045)))
    return (hc[0], hc[1] - h * 0.4)


def draw_car(surf, x, gy, s, face, t, light, moving=False, driver=None, dog=False, night=0.0):
    """Skynet's car: dark crimson sedan, side view. driver = look dict to show a head in the window."""
    L = 0.95 * s
    H = 0.30 * s
    paint = shade((120, 18, 34), light)
    glass = shade((110, 140, 160), light * 0.9)
    trim = shade((30, 30, 34), light)
    x0 = x - L / 2
    base = gy - 0.09 * s
    body = [(x0, base), (x0 + L, base), (x0 + L, base - H * 0.5), (x0 + L * 0.93, base - H * 0.62),
            (x0 + L * 0.72, base - H * 0.62), (x0 + L * 0.6, base - H), (x0 + L * 0.3, base - H),
            (x0 + L * 0.18, base - H * 0.62), (x0 + L * 0.03, base - H * 0.58), (x0, base - H * 0.4)]
    if face < 0:
        body = [(2 * x - px, py) for px, py in body]
    win = [(x0 + L * 0.21, base - H * 0.62), (x0 + L * 0.31, base - H * 0.93), (x0 + L * 0.58, base - H * 0.93),
           (x0 + L * 0.68, base - H * 0.62)]
    if face < 0:
        win = [(2 * x - px, py) for px, py in win]
    pygame.draw.polygon(surf, paint, body)
    pygame.draw.polygon(surf, glass, win)
    if driver:
        hx = x + face * L * 0.1
        pygame.draw.circle(surf, shade(driver["skin"], light), (int(hx), int(base - H * 0.75)), int(0.05 * s))
        pygame.draw.rect(surf, (12, 12, 16), (hx + (0 if face > 0 else -0.04 * s), base - H * 0.8, 0.04 * s, 0.018 * s))
    if dog:
        dx = x - face * L * 0.12
        pygame.draw.circle(surf, shade((150, 96, 52), light), (int(dx), int(base - H * 0.72)), int(0.04 * s))
        pygame.draw.polygon(surf, shade((92, 58, 32), light), [(dx - 0.03 * s, base - H * 0.8), (dx - 0.01 * s, base - H * 0.95), (dx + 0.01 * s, base - H * 0.8)])
    pygame.draw.line(surf, trim, (x - L * 0.5, base - H * 0.3), (x + L * 0.5, base - H * 0.3), 2)
    pygame.draw.line(surf, trim, (x + face * L * 0.05, base - H * 0.6), (x + face * L * 0.05, base - 3), 1)
    for wx in (x0 + L * 0.2, x0 + L * 0.8):
        wr = 0.085 * s
        c = (int(wx), int(gy - wr))
        pygame.draw.circle(surf, (14, 14, 16), c, int(wr))
        pygame.draw.circle(surf, shade((150, 150, 158), light), c, int(wr * 0.5))
        a = (t * 12 * face) if moving else 0
        for i in range(3):
            ang = a + i * 2.094
            pygame.draw.line(surf, (60, 60, 66), c, (c[0] + math.cos(ang) * wr * 0.48, c[1] + math.sin(ang) * wr * 0.48), 2)
    lamp = (x + face * L * 0.49, base - H * 0.45)
    pygame.draw.circle(surf, (255, 236, 170) if night > 0.3 else shade((230, 220, 190), light), (int(lamp[0]), int(lamp[1])), max(2, int(0.022 * s)))
    pygame.draw.circle(surf, (200, 20, 30), (int(x - face * L * 0.495), int(base - H * 0.42)), max(2, int(0.018 * s)))
    return lamp


def draw_auto(surf, x, gy, s, face, t, light):
    """An auto-rickshaw: yellow roof, green body (Nashik streets)."""
    L, H = 0.62 * s, 0.42 * s
    green = shade((30, 110, 60), light)
    yellow = shade((236, 196, 40), light)
    base = gy - 0.07 * s
    body = [(x - L / 2, base), (x + L / 2, base), (x + L / 2, base - H * 0.45), (x + L * 0.35, base - H * 0.62),
            (x - L / 2, base - H * 0.62)]
    if face < 0:
        body = [(2 * x - px, py) for px, py in body]
    pygame.draw.polygon(surf, green, body)
    pygame.draw.rect(surf, yellow, (x - L / 2 - 2, base - H - 2, L * 0.92, H * 0.38), border_radius=6)
    pygame.draw.rect(surf, shade((20, 20, 22), light), (x - L * 0.1 if face > 0 else x - L * 0.4, base - H * 0.62, L * 0.5, H * 0.1))
    for wx in (x - L * 0.32, x + L * 0.36):
        pygame.draw.circle(surf, (14, 14, 16), (int(wx), int(gy - 0.07 * s)), int(0.07 * s))
    return (x + face * L * 0.5, base - H * 0.3)


# ---------------------------------------------------------------- scenery (static, cached)
def _font(px):
    try:
        return pygame.font.Font(None, max(10, int(px)))
    except Exception:
        return None


def _sign(surf, text, rect, bg, fg):
    pygame.draw.rect(surf, bg, rect, border_radius=4)
    f = _font(rect.h * 1.05)
    if f:
        img = f.render(text, True, fg)
        if img.get_width() > rect.w - 6:
            img = pygame.transform.smoothscale(img, (rect.w - 6, img.get_height()))
        surf.blit(img, img.get_rect(center=rect.center))


def build_home(w, h, s, gy):
    S = pygame.Surface((w, h), pygame.SRCALPHA)
    lights = []
    hx0, hx1 = int(.03 * w), int(.74 * w)
    top = int(gy - 1.55 * s)
    roof = int(top - 0.55 * s)
    # garden ground
    pygame.draw.rect(S, (82, 132, 64), (0, gy, w, h - gy))
    pygame.draw.rect(S, (70, 116, 56), (0, gy + 6, w, 8))
    pygame.draw.rect(S, (130, 128, 122), (int(.85 * w), gy, int(.15 * w), 10))       # driveway
    # fence + tree
    for fx in range(int(.76 * w), w, 18):
        pygame.draw.rect(S, (200, 190, 170), (fx, gy - int(0.32 * s), 6, int(0.32 * s)))
    pygame.draw.rect(S, (200, 190, 170), (int(.76 * w), gy - int(0.25 * s), w, 5))
    tx = int(.985 * w)
    pygame.draw.rect(S, (96, 66, 40), (tx - 8, gy - int(0.9 * s), 16, int(0.9 * s)))
    for dx, dy, r in ((0, -1.15, .38), (-.25, -.95, .3), (.2, -.9, .3)):
        pygame.draw.circle(S, (58, 110, 52), (int(tx + dx * s), int(gy + dy * s)), int(r * s))
    # house body
    pygame.draw.polygon(S, (120, 52, 44), [(hx0 - 18, top), (hx1 + 18, top), ((hx0 + hx1) // 2, roof)])
    pygame.draw.polygon(S, (96, 40, 34), [(hx0 - 18, top), (hx1 + 18, top), ((hx0 + hx1) // 2, roof)], 4)
    rooms = ((hx0, int(.27 * w), (226, 214, 190)), (int(.27 * w), int(.545 * w), (214, 196, 170)),
             (int(.545 * w), hx1, (176, 190, 206)))
    for a, b, c in rooms:
        pygame.draw.rect(S, c, (a, top, b - a, gy - top))
    # kitchen tiles
    for ty in range(top + int(0.55 * s), gy - int(0.45 * s), 14):
        pygame.draw.line(S, (206, 196, 172), (hx0, ty), (int(.27 * w), ty))
    pygame.draw.rect(S, (110, 80, 58), (hx0, gy - 6, hx1 - hx0, 6))                       # floor
    door_h = int(1.12 * s)
    for wx in (int(.27 * w), int(.545 * w)):                                              # inner walls with doorways
        pygame.draw.rect(S, (150, 130, 110), (wx - 4, top, 8, gy - door_h - top))
    pygame.draw.rect(S, (150, 130, 110), (hx0 - 8, top, 8, gy - top))
    pygame.draw.rect(S, (150, 130, 110), (hx1, top, 8, gy - door_h))
    pygame.draw.rect(S, (110, 70, 44), (hx1, gy - door_h, 8, door_h), 2)                  # open front door
    # living room window (sky shows through)
    win = pygame.Rect(int(.39 * w), top + int(0.22 * s), int(.11 * w), int(0.5 * s))
    S.fill((0, 0, 0, 0), win)
    pygame.draw.rect(S, (240, 236, 226), win, 4)
    pygame.draw.line(S, (240, 236, 226), win.midtop, win.midbottom, 3)
    # kitchen: fridge, counter + stove, sink, table + chair
    fr = pygame.Rect(0, 0, int(.075 * w), int(1.0 * s))
    fr.midbottom = (int(SPOTS["home"]["fridge"] * w) - int(.012 * w), gy - 6)
    pygame.draw.rect(S, (226, 230, 234), fr, border_radius=6)
    pygame.draw.line(S, (170, 176, 182), (fr.x, fr.y + fr.h * .38), (fr.right, fr.y + fr.h * .38), 2)
    pygame.draw.rect(S, (150, 154, 160), (fr.right - 9, fr.y + 12, 4, 24))
    ct = pygame.Rect(fr.right + 4, gy - int(0.48 * s), int(.27 * w) - fr.right - 10, int(0.48 * s) - 6)
    pygame.draw.rect(S, (150, 110, 80), ct)
    pygame.draw.rect(S, (90, 90, 96), (ct.x, ct.y - 6, ct.w, 8))
    stx = int(SPOTS["home"]["stove"] * w) + int(.02 * w)
    pygame.draw.rect(S, (40, 40, 44), (stx - 24, ct.y - 12, 48, 7))
    pygame.draw.rect(S, (70, 70, 76), (stx - 16, ct.y - 30, 32, 18), border_radius=3)    # pot
    skx = int(SPOTS["home"]["sink"] * w) + int(.02 * w)
    pygame.draw.rect(S, (170, 180, 190), (skx - 20, ct.y - 8, 40, 6))
    pygame.draw.lines(S, (170, 176, 182), False, [(skx + 12, ct.y - 8), (skx + 12, ct.y - 34), (skx - 2, ct.y - 34), (skx - 2, ct.y - 26)], 4)
    for cx_ in (ct.x + 10, ct.x + ct.w // 2 + 4):
        pygame.draw.rect(S, (126, 90, 64), (cx_, ct.y + 10, ct.w // 2 - 18, ct.h - 20), 2)
    tbx = int(SPOTS["home"]["table"] * w) + int(.035 * w)
    pygame.draw.rect(S, (120, 82, 50), (tbx - int(.03 * w), gy - int(0.42 * s), int(.06 * w), 8))
    pygame.draw.rect(S, (100, 68, 40), (tbx - 3, gy - int(0.42 * s), 6, int(0.42 * s)))
    pygame.draw.circle(S, (236, 236, 236), (tbx, gy - int(0.42 * s) - 4), 9)
    chx = int(SPOTS["home"]["table"] * w)
    pygame.draw.rect(S, (110, 74, 46), (chx - 16, gy - int(0.25 * s), 32, 6))
    pygame.draw.rect(S, (110, 74, 46), (chx - 18, gy - int(0.62 * s), 5, int(0.62 * s)))
    pygame.draw.rect(S, (110, 74, 46), (chx + 12, gy - int(0.25 * s), 4, int(0.25 * s)))
    # living: tv, sofa, lamp, rug, picture
    tvx = int(SPOTS["home"]["tv"] * w) - int(.045 * w)
    pygame.draw.rect(S, (90, 64, 44), (tvx - 30, gy - int(0.3 * s), 60, int(0.3 * s) - 6))
    tv = pygame.Rect(tvx - 34, gy - int(0.62 * s), 68, 40)
    pygame.draw.rect(S, (20, 20, 24), tv, border_radius=3)
    sx = int(SPOTS["home"]["sofa"] * w)
    sofa = pygame.Rect(sx - int(.06 * w), gy - int(0.48 * s), int(.12 * w), int(0.48 * s) - 6)
    pygame.draw.rect(S, (80, 60, 110), (sofa.x, gy - int(0.26 * s), sofa.w, int(0.26 * s) - 6), border_radius=8)
    pygame.draw.rect(S, (70, 52, 98), (sofa.right - 14, sofa.y + 6, 14, sofa.h - 6), border_radius=6)
    pygame.draw.rect(S, (70, 52, 98), (sofa.x, gy - int(0.4 * s), 14, int(0.4 * s) - 6), border_radius=6)
    pygame.draw.rect(S, (150, 60, 50), (int(.31 * w), gy - 6, int(.2 * w), 4))
    lx = int(.525 * w)
    pygame.draw.rect(S, (60, 50, 44), (lx - 2, gy - int(0.8 * s), 4, int(0.8 * s)))
    pygame.draw.polygon(S, (236, 210, 150), [(lx - 14, gy - int(0.8 * s)), (lx + 14, gy - int(0.8 * s)), (lx + 9, gy - int(0.95 * s)), (lx - 9, gy - int(0.95 * s))])
    lights.append((lx, gy - int(0.86 * s), int(0.7 * s), (255, 200, 120)))
    pygame.draw.rect(S, (90, 70, 50), (int(.3 * w), top + int(0.25 * s), 40, 30), 3)
    # bedroom: bed, nightstand lamp
    bx = int(SPOTS["home"]["bed"] * w)
    bed = pygame.Rect(bx - int(.09 * w), gy - int(0.27 * s), int(.16 * w), int(0.27 * s) - 6)
    pygame.draw.rect(S, (90, 62, 44), (bed.x - 6, gy - int(0.55 * s), 8, int(0.55 * s)))
    pygame.draw.rect(S, (235, 235, 240), bed, border_radius=4)
    pygame.draw.rect(S, (60, 90, 150), (bed.x + bed.w * .32, bed.y + 4, bed.w * .7, bed.h * .55), border_radius=4)
    pygame.draw.rect(S, (250, 250, 250), (bed.x + 6, bed.y - 10, int(.035 * w), 16), border_radius=6)
    nx = bed.right + int(.02 * w)
    if nx < hx1 - 10:
        pygame.draw.rect(S, (110, 80, 56), (nx - 12, gy - int(0.28 * s), 24, int(0.28 * s) - 6))
        pygame.draw.polygon(S, (236, 210, 150), [(nx - 9, gy - int(0.36 * s)), (nx + 9, gy - int(0.36 * s)), (nx + 6, gy - int(0.46 * s)), (nx - 6, gy - int(0.46 * s))])
        lights.append((nx, gy - int(0.4 * s), int(0.5 * s), (255, 196, 120)))
    lights.append((int(.15 * w), top + 16, int(0.8 * s), (255, 230, 180)))             # kitchen ceiling light
    pygame.draw.rect(S, (240, 236, 226), (int(.15 * w) - 14, top + 4, 28, 8))
    # doghouse + bowl
    dhx = int(SPOTS["home"]["doghouse"] * w) + int(.02 * w)
    pygame.draw.rect(S, (150, 90, 50), (dhx - 28, gy - 46, 56, 46))
    pygame.draw.polygon(S, (120, 40, 36), [(dhx - 34, gy - 44), (dhx + 34, gy - 44), (dhx, gy - 72)])
    pygame.draw.ellipse(S, (30, 22, 18), (dhx - 12, gy - 30, 24, 32))
    _sign(S, "SHERU", pygame.Rect(dhx - 22, gy - 60, 44, 10), (232, 214, 170), (80, 40, 20))
    bwx = int(SPOTS["home"]["bowl"] * w)
    pygame.draw.ellipse(S, (60, 110, 190), (bwx - 12, gy - 8, 24, 10))
    # porch lamp
    lights.append((hx1 + 22, gy - int(1.2 * s), int(0.6 * s), (255, 210, 140)))
    pygame.draw.circle(S, (250, 230, 170), (hx1 + 22, gy - int(1.2 * s)), 5)
    return S, lights, {"tv": tv, "window": win, "stove": (stx, ct.y - 30)}


def build_city(w, h, s, gy, seed=7):
    rnd = random.Random(seed)
    S = pygame.Surface((w, h), pygame.SRCALPHA)
    N = pygame.Surface((w, h), pygame.SRCALPHA)       # night layer: lit windows, signs
    lights = []
    # far skyline
    x = 0
    while x < w:
        bw = rnd.randint(int(.05 * w), int(.1 * w))
        bh = rnd.randint(int(1.6 * s), int(2.9 * s))
        pygame.draw.rect(S, (110, 124, 150), (x, gy - bh, bw, bh))
        for wy in range(gy - bh + 10, gy - 20, 16):
            for wx in range(x + 6, x + bw - 8, 12):
                if rnd.random() < 0.35:
                    pygame.draw.rect(N, (255, 220, 140, 150), (wx, wy, 5, 7))
        x += bw + rnd.randint(2, 10)
    # mid buildings with shops
    blocks = ((.0, .17, (150, 120, 110), 2.0, None), (.17, .33, (196, 160, 120), 1.45, "CAFE"),
              (.34, .51, (90, 70, 96), 1.75, "CINEMA"), (.51, .64, (120, 140, 160), 2.4, None),
              (.69, .87, (170, 150, 110), 1.35, "KIRANA STORE"), (.87, 1.0, (140, 120, 120), 1.9, None))
    for a, b, c, hh, sign in blocks:
        r = pygame.Rect(int(a * w), int(gy - hh * s), int((b - a) * w), int(hh * s))
        pygame.draw.rect(S, c, r)
        pygame.draw.rect(S, tuple(max(0, v - 30) for v in c), r, 2)
        for wy in range(r.y + 14, r.bottom - int(0.9 * s), 26):
            for wx in range(r.x + 10, r.right - 18, 24):
                pygame.draw.rect(S, (70, 86, 110), (wx, wy, 13, 16))
                if rnd.random() < 0.55:
                    pygame.draw.rect(N, (255, 214, 120, 220), (wx, wy, 13, 16))
        if sign == "CAFE":
            aw = pygame.Rect(r.x + 6, gy - int(0.98 * s), r.w - 12, int(0.16 * s))
            for i in range(0, aw.w, 16):
                pygame.draw.rect(S, (200, 40, 50) if (i // 16) % 2 == 0 else (240, 236, 226), (aw.x + i, aw.y, 16, aw.h))
            _sign(S, "CAFE", pygame.Rect(r.x + 14, aw.y - int(0.2 * s), int(r.w * 0.5), int(0.16 * s)), (60, 30, 24), (255, 220, 160))
            _sign(N, "CAFE", pygame.Rect(r.x + 14, aw.y - int(0.2 * s), int(r.w * 0.5), int(0.16 * s)), (60, 30, 24, 0), (255, 210, 120))
            pygame.draw.rect(S, (60, 44, 36), (r.x + 10, gy - int(0.8 * s), int(r.w * .35), int(0.8 * s)))
            lights.append((r.x + 10 + int(r.w * .17), gy - int(0.5 * s), int(0.6 * s), (255, 190, 110)))
            tx = int(SPOTS["city"]["cafe"] * w) + int(.035 * w)
            pygame.draw.rect(S, (230, 230, 230), (tx - 18, gy - int(0.42 * s), 36, 6))
            pygame.draw.rect(S, (200, 200, 200), (tx - 2, gy - int(0.42 * s), 4, int(0.42 * s)))
            pygame.draw.rect(S, (220, 220, 220), (int(SPOTS["city"]["cafe"] * w) - 14, gy - int(0.25 * s), 28, 5))
        elif sign == "CINEMA":
            m = pygame.Rect(r.x + 8, gy - int(1.2 * s), r.w - 16, int(0.26 * s))
            pygame.draw.rect(S, (40, 20, 30), m)
            _sign(S, "CINEMA", m.inflate(-10, -12), (40, 20, 30), (255, 210, 90))
            _sign(N, "CINEMA", m.inflate(-10, -12), (40, 20, 30, 0), (255, 230, 120))
            for i in range(m.x + 6, m.right - 4, 12):
                pygame.draw.circle(N, (255, 240, 170, 255), (i, m.y + 3), 2)
                pygame.draw.circle(N, (255, 240, 170, 255), (i, m.bottom - 3), 2)
            pygame.draw.rect(S, (24, 18, 22), (r.centerx - 26, gy - int(0.78 * s), 52, int(0.78 * s)))
            lights.append((m.centerx, m.centery, int(0.9 * s), (255, 200, 110)))
        elif sign:
            _sign(S, sign, pygame.Rect(r.x + 8, gy - int(1.1 * s), r.w - 16, int(0.18 * s)), (30, 90, 60), (250, 240, 200))
            _sign(N, sign, pygame.Rect(r.x + 8, gy - int(1.1 * s), r.w - 16, int(0.18 * s)), (30, 90, 60, 0), (230, 255, 200))
            pygame.draw.rect(S, (230, 190, 70), (r.x + 12, gy - int(0.75 * s), r.w - 24, int(0.5 * s)))
            for i in range(5):
                pygame.draw.rect(S, rnd.choice(((200, 60, 50), (60, 120, 200), (240, 220, 80), (80, 160, 80))),
                                 (r.x + 18 + i * (r.w - 36) // 5, gy - int(0.7 * s), (r.w - 50) // 5, int(0.2 * s)))
            lights.append((r.centerx, gy - int(0.55 * s), int(0.7 * s), (255, 230, 160)))
    # little park: tree + bench
    tx = int(.655 * w)
    pygame.draw.rect(S, (90, 62, 40), (tx - 6, gy - int(0.8 * s), 12, int(0.8 * s)))
    pygame.draw.circle(S, (60, 120, 60), (tx, gy - int(1.0 * s)), int(0.3 * s))
    bx = int(SPOTS["city"]["bench"] * w)
    pygame.draw.rect(S, (120, 80, 50), (bx - int(.04 * w), gy - int(0.25 * s), int(.08 * w), 6))
    pygame.draw.rect(S, (120, 80, 50), (bx - int(.04 * w), gy - int(0.45 * s), int(.08 * w), 5))
    for lx in (bx - int(.035 * w), bx + int(.035 * w)):
        pygame.draw.rect(S, (50, 50, 54), (lx - 2, gy - int(0.25 * s), 4, int(0.25 * s)))
    # sidewalk + road
    pygame.draw.rect(S, (150, 150, 150), (0, gy, w, int(0.18 * s)))
    pygame.draw.rect(S, (110, 110, 112), (0, gy + int(0.18 * s), w, 4))
    pygame.draw.rect(S, (56, 56, 60), (0, gy + int(0.18 * s) + 4, w, h))
    ry = gy + int(0.52 * s)
    for dx in range(0, w, 40):
        pygame.draw.rect(S, (230, 220, 160), (dx, ry, 22, 4))
    # street lamps
    for fx in (.12, .52, .68, .975):
        lx = int(fx * w)
        pygame.draw.rect(S, (50, 54, 60), (lx - 2, gy - int(1.25 * s), 4, int(1.25 * s)))
        pygame.draw.line(S, (50, 54, 60), (lx, gy - int(1.25 * s)), (lx + 16, gy - int(1.25 * s)), 3)
        pygame.draw.circle(N, (255, 236, 180, 255), (lx + 16, gy - int(1.22 * s)), 4)
        lights.append((lx + 16, gy - int(1.1 * s), int(1.0 * s), (255, 214, 150)))
    tl = int(.675 * w) + 22
    pygame.draw.rect(S, (40, 40, 44), (tl - 2, gy - int(0.9 * s), 4, int(0.9 * s)))
    pygame.draw.rect(S, (24, 24, 26), (tl - 7, gy - int(1.1 * s), 14, int(0.26 * s)), border_radius=3)
    return S, N, lights, {"tl": (tl, gy - int(1.1 * s))}


def build_beach(w, h, s, gy, horizon):
    S = pygame.Surface((w, h), pygame.SRCALPHA)
    lights = []
    # far hills
    pts = [(0, horizon)]
    for i in range(0, w + 40, 40):
        pts.append((i, horizon - 12 - 18 * math.sin(i * 0.013) - 10 * math.sin(i * 0.031)))
    pts.append((w, horizon))
    pygame.draw.polygon(S, (100, 120, 130), pts)
    # sea (drawn animated each frame in front of hills, below horizon) -> leave transparent here
    # sand: slopes into the water on the left
    sand = [(int(.36 * w), h), (int(.40 * w), gy + 4), (int(.45 * w), gy), (w, gy), (w, h)]
    pygame.draw.polygon(S, (226, 200, 150), sand)
    pygame.draw.polygon(S, (206, 178, 128), [(int(.38 * w), h), (int(.41 * w), gy + 6), (int(.47 * w), gy + 3), (int(.47 * w), h)])
    for i in range(30):
        rx = random.Random(i).uniform(.46, 1.0) * w
        ry = random.Random(i + 99).uniform(gy + 6, h - 4)
        pygame.draw.circle(S, (200, 172, 126), (int(rx), int(ry)), 2)
    # palms
    for fx, tall in ((.585, 1.9), (.995, 2.2)):
        px = int(fx * w)
        top = (px - int(0.25 * s), gy - int(tall * s))
        pygame.draw.lines(S, (120, 88, 52), False, [(px, gy), (px - int(0.05 * s), gy - int(tall * s * .5)), top], 10)
        for ang in (-150, -110, -60, -20, 20):
            a = math.radians(ang)
            end = (top[0] + math.cos(a) * 0.6 * s, top[1] + math.sin(a) * 0.32 * s + 0.2 * s)
            mid = ((top[0] + end[0]) / 2, min(top[1], end[1]) - 0.08 * s)
            pygame.draw.lines(S, (50, 120, 60), False, [top, mid, end], 7)
        for k in range(3):
            pygame.draw.circle(S, (110, 80, 40), (top[0] + 6 * k - 6, top[1] + 8), 6)
    # umbrella + mat at the shore spot
    ux = int(SPOTS["beach"]["shore"] * w) + int(.04 * w)
    pygame.draw.line(S, (230, 230, 230), (ux, gy + 4), (ux - 10, gy - int(1.2 * s)), 3)
    pygame.draw.polygon(S, (220, 60, 60), [(ux - 10 - int(0.42 * s), gy - int(1.05 * s)), (ux - 10, gy - int(1.32 * s)), (ux - 10 + int(0.42 * s), gy - int(1.05 * s))])
    pygame.draw.rect(S, (60, 130, 190), (int(SPOTS["beach"]["shore"] * w) - int(.05 * w), gy - 2, int(.09 * w), 5))
    # coconut water stall
    stx = int(SPOTS["beach"]["stall"] * w) + int(.04 * w)
    st = pygame.Rect(stx - int(.06 * w), gy - int(0.55 * s), int(.12 * w), int(0.55 * s))
    pygame.draw.rect(S, (150, 100, 56), st)
    for i in range(0, st.w + 20, 18):
        pygame.draw.rect(S, (40, 140, 90) if (i // 18) % 2 == 0 else (240, 230, 200), (st.x - 10 + i, st.y - int(0.9 * s), 18, int(0.16 * s)))
    for px in (st.x - 6, st.right + 2):
        pygame.draw.rect(S, (110, 76, 42), (px, st.y - int(0.75 * s), 5, int(0.75 * s)))
    _sign(S, "NARIYAL PANI", pygame.Rect(st.x + 4, st.y - int(0.3 * s), st.w - 8, int(0.16 * s)), (250, 240, 210), (40, 110, 60))
    for k in range(4):
        pygame.draw.circle(S, (90, 140, 50), (st.x + 14 + k * 16, st.y - 8), 7)
    lights.append((st.centerx, st.y - int(0.4 * s), int(0.8 * s), (255, 200, 120)))
    for i in range(6):
        bxp = st.x - 8 + i * (st.w + 16) // 5
        lights.append((bxp, st.y - int(0.74 * s), int(0.18 * s), (255, 220, 150)))
    return S, lights, {"stall": st}


# ---------------------------------------------------------------- the world
class World:
    def __init__(self):
        self.place = "home"
        self.x = .45                                     # fraction of stage width
        self.face = 1
        self.needs = {"hunger": 25.0, "thirst": 25.0, "energy": 80.0, "love": 70.0, "fun": 60.0}
        self.pets = {"dog": "Sheru", "cat": "Minu"}
        self.stats = {"meals": 0, "drinks": 0, "swims": 0, "hugs": 0, "handshakes": 0, "trips": 0, "born": time.time()}
        self.queue = []                                  # tasks: walk / act / travel
        self.task = None
        self.action = "idle"
        self.act_t = 0.0
        self.act_dur = 0.0
        self.anim = 0.0
        self.idle_for = 0.0
        self.next_choice = 6.0
        self.dog = {"x": .4, "face": 1, "state": "sit", "bark": 0.0}
        self.cat = {"x": SPOTS["home"]["cat"], "state": "sleep"}
        self.car_x = SPOTS["home"]["car"]
        self.travel = None                               # {"to", "phase", "t"}
        self.friend = None                               # Amol, walking in for a handshake or hug
        self.bubbles = []                                # [x_frac, text, age, kind]
        self.hearts = []
        self.weather = "clear"
        self.weather_until = time.time() + random.uniform(1800, 4800)
        self.rain = []
        self.walkers = []
        self.traffic = []
        self.clouds = [[random.random(), random.uniform(.05, .3), random.uniform(.6, 1.4), random.uniform(.004, .012)] for _ in range(6)]
        self.stars = [(random.random(), random.random() * .6, random.random() * 6.28) for _ in range(90)]
        self.cache = {}
        self.last_input = time.time()
        self.speaking = False
        self.mood = 0.0
        self.saved_at = 0.0
        self.ordered_at = 0.0
        # free will: his own tastes (grow from what he enjoys), a current wish, and the last thing he decided
        self.likes = {"swim": 1.0, "sit": 1.0, "cook": 1.0, "pet": 1.3, "pet_cat": 1.0, "dance": 1.0, "look": 1.2,
                      "walk": 1.0, "run": .8, "exercise": .9, "go:city": 1.0, "go:beach": 1.2, "wave": .8, "drink": 1.0}
        self.wish = "to see the sunset at the beach"
        self.decided = ""
        self.load()

    # ---------------- persistence
    def load(self):
        try:
            with open(SAVE, encoding="utf-8") as f:
                d = json.load(f)
            self.place = d.get("place", "home") if d.get("place") in PLACES else "home"
            self.x = float(d.get("x", .45))
            for k, v in d.get("needs", {}).items():
                if k in self.needs:
                    self.needs[k] = clamp(float(v))
            self.pets.update(d.get("pets", {}))
            self.stats.update(d.get("stats", {}))
            for k, v in d.get("likes", {}).items():
                self.likes[k] = max(.2, min(4.0, float(v)))
            self.wish = d.get("wish", self.wish)
            self.car_x = SPOTS[self.place]["car"]
            self.dog["x"] = clamp(self.x - .06, .05, .9)
        except Exception:
            pass

    def save(self):
        try:
            tmp = SAVE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"place": self.place if self.place in PLACES else "home", "x": round(self.x, 3),
                           "needs": {k: round(v, 1) for k, v in self.needs.items()}, "pets": self.pets,
                           "stats": self.stats, "likes": {k: round(v, 2) for k, v in self.likes.items()},
                           "wish": self.wish}, f, indent=1)
            os.replace(tmp, SAVE)
        except Exception:
            pass

    # ---------------- orders
    @staticmethod
    def parse(text):
        """A world order in a short message ('wave', 'go to the beach', 'pet Sheru') or None."""
        raw = text.strip()
        t = raw.lower().strip(" .!")
        if len(t.split()) > 10 or (raw.endswith("?") and not re.match(r"(?:skynet[\s,]*)?(?:can|could|will|would) you\b", t)):
            return None
        if re.match(r"(?:skynet[\s,]*)?(?:what|how|why|when|where|who|which|should i|do you|did|are you|is|i |i'm|im |my |we |don't|dont|never)\b", t):
            return None
        for pat, act in ORDERS:
            if re.search(pat, t):
                return act
        return None

    def order(self, what, by_creator=True):
        """Do something now. Returns a short line Skynet can say."""
        self.ordered_at = time.time()
        if self.action == "sleep" and what not in ("sleep",):
            self._wake()
        self.queue = []
        self.task = None
        first = self._urgent(what)                   # free will: a desperate body need goes first, then the order
        if first:
            need, line = first
            self._order_inner(need)
            need_q, self.queue = self.queue, []
            travels = any(q["kind"] == "travel" for q in need_q)
            self._order_inner(what)
            self.queue = need_q + ([] if travels else self.queue)
            self.decided = f"{need} before '{what}'"
            return line
        return self._order_inner(what)

    def _urgent(self, what):
        n = self.needs
        if n["thirst"] > 85 and what not in ("drink", "stop"):
            return "drink", "After I drink. My throat is burning."
        if n["hunger"] > 88 and what not in ("eat", "cook", "stop"):
            return "eat", "Let me eat first. Then I'm yours."
        return None

    def _order_inner(self, what):
        if what == "stop":
            self._set("idle")
            return "Standing by."
        if what.startswith("go:"):
            dest = what[3:]
            if dest == self.place:
                return f"Already at the {dest}." if dest != "home" else "Already home."
            self._plan_travel(dest)
            return {"home": "Heading home.", "beach": "Driving to the beach.", "city": "Driving into the city."}[dest]
        if what == "drive":                          # a ride: he picks where (free will) - somewhere he isn't
            options = [p for p in PLACES if p != self.place]
            dest = random.choices(options, [self.likes.get("go:" + p, 1.0) for p in options])[0]
            self._plan_travel(dest)
            return f"Getting in the car. Taking Sheru to the {dest}." if dest != "home" else "Getting in the car. Driving home."
        if what in ("walk", "run"):
            lo, hi = WALK[self.place]
            tgt = random.uniform(lo, hi)
            if abs(tgt - self.x) < .2:
                tgt = hi if self.x < .5 else lo
            self.queue = [{"kind": "walk", "x": tgt, "run": what == "run"}]
            return "Moving." if what == "walk" else "Running."
        spots, _ = ACTIONS.get(what, (None, 0))
        if spots and self.place not in spots:
            dest = "home" if "home" in spots else ("beach" if "beach" in spots else "city")
            if what == "swim":
                dest = "beach"
            self._plan_travel(dest)
            self.queue.append(self._act_task(what, dest))
            return {"swim": "Going to the sea.", "sleep": "Going home to sleep.", "cook": "Going home to cook.",
                    "pet_cat": "Going home to Minu."}.get(what, f"Going to the {dest} for that.")
        self.queue.append(self._act_task(what, self.place))
        return {"wave": "Waving, Creator.", "namaste": "Namaste, Creator.", "handshake": "Come here. Shake my hand.",
                "hug": "Come here.", "dance": "Dancing.", "eat": "Eating.", "drink": "Drinking.", "sleep": "Going to sleep.",
                "swim": "Into the water.", "pet": "Here, Sheru.", "pet_cat": "Minu, come.", "cook": "Cooking.",
                "sit": "Sitting down.", "jump": "Jumping.", "clap": "Clapping.", "exercise": "Training this body.",
                "look": "Looking at the sky.", "cry": "...", "stretch": "I'm awake."}.get(what, "Done.")

    def react(self, text):
        """Body language for what the creator said (does not replace the reply)."""
        self.last_input = time.time()
        self.needs["love"] = clamp(self.needs["love"] + 4)
        if self.action == "sleep":
            self._wake()
            return
        if self.task is None or self.task.get("auto"):
            if GREETING.search(text):
                self.queue = [self._act_task("namaste" if "namaste" in text.lower() else "wave", self.place)]
                self.task = None
            elif LOVE_SAID.search(text):
                self.queue = [self._act_task("hug", self.place)]
                self.task = None
                self._heart(5)

    def click(self, fx, fy_ground_hit=None):
        """A click in the world: on Skynet -> wave, on Sheru -> pet, on Minu -> pet, on the ground -> walk."""
        if self.travel:
            return None
        if abs(fx - self.x) < .035:
            return self.order("wave")
        if abs(fx - self.dog["x"]) < .04:
            return self.order("pet")
        if self.place == "home" and abs(fx - self.cat["x"]) < .03:
            return self.order("pet_cat")
        lo, hi = WALK[self.place]
        if self.action == "sleep":
            self._wake()
        self.queue = [{"kind": "walk", "x": clamp(fx, lo, hi)}]
        self.task = None
        return None

    def _act_task(self, what, place, auto=False):
        spots, dur = ACTIONS[what]
        x = None
        if spots and place in spots:
            x = SPOTS[place][spots[place]]
        return {"kind": "act", "name": what, "x": x, "dur": dur, "auto": auto}

    def _plan_travel(self, dest):
        self.queue.append({"kind": "walk", "x": SPOTS[self.place]["car"] - .06})
        self.queue.append({"kind": "travel", "to": dest})

    def _wake(self):
        self.queue = [self._act_task("stretch", self.place)] + self.queue
        self.task = None
        self._set("idle")

    def _set(self, name, dur=0.0):
        self.action = name
        self.act_t = 0.0
        self.act_dur = dur or 0.0

    def _heart(self, n=3):
        for _ in range(n):
            self.hearts.append([self.x + random.uniform(-.02, .02), random.uniform(0, .3), 0.0])

    def say_bubble(self, x, text, kind="dog"):
        self.bubbles.append([x, text, 0.0, kind])

    # ---------------- life
    def _choose(self, hour):
        """No orders: decide what to do next from needs, time of day and place."""
        n = self.needs
        night = hour >= 23 or hour < 6
        recent_talk = time.time() - self.last_input < 120
        if (night and not recent_talk and n["energy"] < 85) or n["energy"] < 12:
            return "sleep"
        if n["thirst"] > 65:
            return "drink"
        if n["hunger"] > 62:
            return "eat"
        if n["love"] < 35:
            return "pet" if random.random() < .7 or self.place != "home" else "pet_cat"
        rise, sset = sun_times()
        if abs(hour - sset) < 0.6 and self.place != "beach" and random.random() < .7:
            return "go:beach"
        if abs(hour - sset) < 0.6 and self.place == "beach":
            return "sit"
        if self.place == "home":
            opts = ["sit", "cook", "pet", "pet_cat", "walk", "dance", "look"]
            if 6 <= hour < 10:
                opts += ["exercise", "exercise"]
            if 9 <= hour < 20 and n["fun"] < 55:
                opts += ["go:city", "go:beach"]
        elif self.place == "city":
            opts = ["walk", "sit", "wave", "drink", "walk", "look"]
            if hour >= 21 or n["energy"] < 30:
                opts = ["go:home"]
        else:
            opts = ["swim", "walk", "sit", "pet", "look", "run"]
            if not (8 <= hour < 18.5):
                opts = ["sit", "look", "walk"]
            if hour >= 21 or n["energy"] < 30:
                opts = ["go:home"]
        weights = [self.likes.get(o, 1.0) for o in opts]
        pick = random.choices(opts, weights)[0]
        self.decided = pick
        return pick

    def _learn(self, name, gain):
        """He grows to like what makes him feel good, and to want it again."""
        key = name
        self.likes[key] = max(.2, min(4.0, self.likes.get(key, 1.0) + gain * 0.02))
        if gain > 15 and random.random() < .5:
            self.wish = {"swim": "to swim again", "pet": "more time with Sheru", "hug": "another hug from Amol",
                         "dance": "to dance again", "look": "to watch the sky again", "sit": "a quiet evening",
                         "eat": "a good meal at the cafe", "cook": "to cook something new"}.get(name, self.wish)

    def update(self, dt, now=None):
        now = now or time.time()
        dt = min(dt, 0.25)
        self.anim += dt
        light, sun, hour = daylight(now)
        n = self.needs
        # needs drift in real time
        sleeping = self.action == "sleep"
        for k, r in RATES.items():
            rate = r
            if sleeping:
                rate = {"hunger": r * .35, "thirst": r * .35, "energy": 100 / (6.5 * 3600), "love": r * .2, "fun": 0}[k]
            n[k] = clamp(n[k] + rate * dt * (1 if k in ("hunger", "thirst") else 1))
        if self.action in ("run", "swim", "dance", "exercise"):
            n["thirst"] = clamp(n["thirst"] + dt * 0.08)
            n["energy"] = clamp(n["energy"] - dt * 0.04)
        # weather
        if now > self.weather_until:
            self.weather = random.choices(("clear", "cloudy", "rain"), (6, 3, 1.4))[0]
            self.weather_until = now + random.uniform(1500, 5400)
        # tasks
        if self.task is None and self.queue:
            self.task = self.queue.pop(0)
            self.act_t = 0.0
            if self.task["kind"] == "act" and self.task["x"] is None and self.task["name"] in ("pet",):
                self.task["x"] = clamp(self.dog["x"] + .05 * (1 if self.x > self.dog["x"] else -1), *WALK[self.place])
            if self.task["kind"] == "act" and self.task["name"] in ("handshake", "hug"):
                side = 1 if self.x < .6 else -1
                self.friend = {"x": 1.06 if side > 0 else -.06, "side": side, "state": "come", "t": 0.0}
        task = self.task
        if task is None:
            if self.action not in ("idle", "sleep", "sit"):
                self._set("idle")
            self.idle_for += dt
            if self.idle_for > self.next_choice and time.time() - self.ordered_at > 20:
                self.idle_for = 0
                self.next_choice = random.uniform(10, 28)
                pick = self._choose(hour)
                if pick == "sleep" and self.action == "sleep":
                    pass
                elif pick.startswith("go:") or pick in ("walk", "run"):
                    self.order(pick, by_creator=False)
                    for t_ in self.queue:
                        t_["auto"] = True
                else:
                    self.queue = [self._act_task(pick, self.place, auto=True)] if \
                        (ACTIONS[pick][0] is None or self.place in ACTIONS[pick][0]) else []
        elif task["kind"] == "walk" or (task["kind"] == "act" and task["x"] is not None and abs(self.x - task["x"]) > .006 and self.act_t == 0):
            tgt = task["x"]
            run = task.get("run")
            speed = (.24 if run else .11) * dt
            d = tgt - self.x
            if abs(d) <= speed:
                self.x = tgt
                if task["kind"] == "walk":
                    self.task = None
                    self._set("idle")
            else:
                self.face = 1 if d > 0 else -1
                self.x += speed * self.face
                if self.action not in ("walk", "run"):
                    self._set("run" if run else "walk")
                self.action = "run" if run else "walk"
        elif task["kind"] == "act":
            name = task["name"]
            if self.action != name:
                self._set(name, task["dur"] or 0)
                if name in ("eat", "drink", "cook"):
                    self.face = -1 if self.place == "home" and name in ("eat",) else self.face
                if name == "eat" and self.place == "home":
                    self.face = 1
                if name == "drink":
                    self.face = -1 if self.place == "home" else self.face
                if name == "cook":
                    self.face = 1
                if name == "pet":
                    self.face = 1 if self.dog["x"] > self.x else -1
                if name == "swim":
                    self.face = -1
                if name == "sit" and self.place == "beach":
                    self.face = -1
                if name in ("sit", "sleep") and self.place in ("home", "city"):
                    self.face = 1
                if name == "look" and sun is None and light < .3:
                    self.say_bubble(self.x, "moon", "think")
            self.act_t += dt
            # handshake / hug: wait for Amol to arrive
            if name in ("handshake", "hug") and self.friend:
                fr = self.friend
                meet = self.x + fr["side"] * .075
                self.face = fr["side"]
                if fr["state"] == "come":
                    self.act_t = 0.0
                    self.action = "idle" if self.action == name else self.action
                    self.action = name
                    step = .12 * dt
                    if abs(fr["x"] - meet) <= step:
                        fr["x"] = meet
                        fr["state"] = "meet"
                    else:
                        fr["x"] += step * (1 if meet > fr["x"] else -1)
                elif fr["state"] == "meet" and self.act_t >= (task["dur"] or 4):
                    fr["state"] = "leave"
                    self._apply(name)
                    self._heart(4 if name == "hug" else 2)
                    self.task = None
                    self._set("idle")
                return self._tick_rest(dt, light, hour)
            # swimming moves him back and forth in the sea
            if name == "swim":
                self.x += .035 * dt * self.face
                if self.x < .06:
                    self.face = 1
                elif self.x > .33:
                    self.face = -1
            dur = task["dur"]
            if name == "sleep":
                if n["energy"] >= 99 and not (hour >= 23 or hour < 5.5):
                    self.task = None
                    self.queue = [self._act_task("stretch", self.place)]
            elif dur is not None and self.act_t >= dur:
                self._apply(name)
                if name == "swim":
                    self.queue.insert(0, {"kind": "walk", "x": SPOTS["beach"]["shore"] - .04})
                self.task = None
                self._set("idle")
        elif task["kind"] == "travel":
            self._travel_tick(task, dt)
        return self._tick_rest(dt, light, hour)

    def _apply(self, name):
        gain = 0
        for k, v in EFFECTS.get(name, {}).items():
            before = self.needs[k]
            self.needs[k] = clamp(self.needs[k] + v)
            gain += abs(self.needs[k] - before) if k in ("fun", "love") else 0
        self._learn(name, gain)
        key = {"eat": "meals", "drink": "drinks", "swim": "swims", "hug": "hugs", "handshake": "handshakes"}.get(name)
        if key:
            self.stats[key] = self.stats.get(key, 0) + 1
        if name in ("pet", "pet_cat"):
            self._heart(3)
            if name == "pet":
                self.say_bubble(self.dog["x"], "WOOF!", "dog")
            else:
                self.say_bubble(self.cat["x"], "purr...", "cat")
        self.save()

    def _travel_tick(self, task, dt):
        tr = self.travel
        if tr is None:
            tr = self.travel = {"to": task["to"], "phase": "leave", "t": 0.0}
            self.friend = None
            self.action = "drive"
        tr["t"] += dt
        if tr["phase"] == "leave":
            self.car_x += min(.5, tr["t"] * .18) * dt
            if self.car_x > 1.25:
                tr.update(phase="road", t=0.0)
                self.place_from = self.place
        elif tr["phase"] == "road":
            if tr["t"] > 5.0:
                self.place = tr["to"]
                self.car_x = -.25
                tr.update(phase="arrive", t=0.0)
        elif tr["phase"] == "arrive":
            stop = SPOTS[self.place]["car"]
            self.car_x += max(.06, (stop - self.car_x) * 1.6) * dt
            if self.car_x >= stop:
                self.car_x = stop
                self.x = stop - .065
                self.dog["x"] = stop - .12
                self.dog["state"] = "walk"
                self.face = -1
                self.travel = None
                self.task = None
                self.stats["trips"] = self.stats.get("trips", 0) + 1
                self._set("idle")
                self.save()

    def _tick_rest(self, dt, light, hour):
        # Sheru follows
        d = self.dog
        if self.travel is None:
            if self.action == "sleep":
                tgt = SPOTS["home"]["bed"] + .1
                want_state = "lie"
            elif self.action == "pet":
                tgt = d["x"]
                want_state = "happy"
            elif self.action == "swim":
                tgt = SPOTS["beach"]["shore"] - .01
                want_state = "sit"
            else:
                tgt = self.x - self.face * .07
                want_state = "sit"
            lo, hi = WALK[self.place]
            tgt = clamp(tgt, lo - .02, hi + .04)
            gap = tgt - d["x"]
            if abs(gap) > .02:
                sp = (.2 if abs(gap) > .15 else .12) * dt
                d["x"] += sp if gap > 0 else -sp
                d["face"] = 1 if gap > 0 else -1
                d["state"] = "walk"
            else:
                d["state"] = want_state
                if self.action != "pet":
                    d["face"] = 1 if self.x > d["x"] else -1
            d["bark"] -= dt
            if d["bark"] <= 0:
                d["bark"] = random.uniform(40, 120)
                if self.action != "sleep" and light > .2:
                    self.say_bubble(d["x"], "woof", "dog")
        # Minu wanders at home
        c = self.cat
        if random.random() < dt / 60:
            c["state"] = random.choice(("sleep", "sit", "sit", "walk"))
            if c["state"] == "walk":
                c["tx"] = random.choice((SPOTS["home"]["cat"], .53, .2, .65))
        if c["state"] == "walk":
            tx = c.get("tx", SPOTS["home"]["cat"])
            if abs(tx - c["x"]) < .01:
                c["state"] = "sit"
            else:
                c["face"] = 1 if tx > c["x"] else -1
                c["x"] += .05 * dt * c["face"]
        if self.action == "pet_cat":
            c["state"] = "sit"
        # Amol leaving
        if self.friend and self.friend["state"] == "leave":
            self.friend["x"] += self.friend["side"] * .12 * dt
            if self.friend["x"] < -.1 or self.friend["x"] > 1.1:
                self.friend = None
        # particles
        for b in self.bubbles:
            b[2] += dt
        self.bubbles = [b for b in self.bubbles if b[2] < 2.6]
        for hrt in self.hearts:
            hrt[2] += dt
        self.hearts = [hrt for hrt in self.hearts if hrt[2] < 2.4]
        if self.action == "sleep" and random.random() < dt * 0.6:
            self.say_bubble(self.x, "z", "z")
        # city life
        if self.place == "city":
            busy = 1.0 if 7 <= hour < 22 else 0.3
            if random.random() < dt * 0.35 * busy and len(self.walkers) < 6:
                side = random.choice((-1, 1))
                self.walkers.append({"x": -.05 if side > 0 else 1.05, "face": side, "sp": random.uniform(.05, .09),
                                     "look": random_look(), "t": random.random() * 9})
            if random.random() < dt * 0.4 * busy and len(self.traffic) < 4:
                side = random.choice((-1, 1))
                self.traffic.append({"x": -.2 if side > 0 else 1.2, "face": side, "sp": random.uniform(.18, .32),
                                     "kind": random.choice(("car", "auto", "car", "auto")),
                                     "color": random.choice(((200, 200, 205), (40, 80, 160), (30, 30, 34), (230, 230, 230), (180, 40, 40))),
                                     "lane": 0 if side > 0 else 1})
        for wk in self.walkers:
            wk["x"] += wk["sp"] * wk["face"] * dt
            wk["t"] += dt
        self.walkers = [wk for wk in self.walkers if -.1 < wk["x"] < 1.1 and self.place == "city"]
        for car in self.traffic:
            car["x"] += car["sp"] * car["face"] * dt
        self.traffic = [car for car in self.traffic if -.3 < car["x"] < 1.3 and self.place == "city"]
        for cl in self.clouds:
            cl[0] = (cl[0] + cl[3] * dt) % 1.3
        if time.time() - self.saved_at > 30:
            self.saved_at = time.time()
            self.save()

    # ---------------- for Skynet's brain and nervous system
    def doing(self):
        if self.travel:
            return f"driving to the {self.travel['to']} with Sheru"
        a = self.action
        where = {"home": "at home", "city": "in the city", "beach": "at the beach"}[self.place]
        extra = ""
        if a == "eat":
            extra = {"home": " at the kitchen table", "city": " at the cafe", "beach": " at the stall"}[self.place]
        if a == "sit" and self.place == "home":
            extra = " on the sofa watching TV"
        if a == "sit" and self.place == "beach":
            extra = " on the sand facing the sea"
        return f"{DOING.get(a, a)}{extra} {where}"

    def favourites(self):
        top = sorted(self.likes.items(), key=lambda kv: -kv[1])[:3]
        names = {"go:beach": "the beach", "go:city": "the city", "pet": "Sheru", "pet_cat": "Minu", "look": "the sky",
                 "sit": "quiet sitting", "swim": "swimming", "dance": "dancing", "cook": "cooking", "walk": "walks",
                 "run": "running", "exercise": "training", "wave": "waving", "drink": "chai"}
        return [names.get(k, k) for k, _ in top]

    def sensations(self):
        """(feeling, amount per ~2 s, cause) for sentient.py."""
        n = self.needs
        out = []
        if n["hunger"] > 75:
            out.append(("pain", 0.4, "HUNGRY: STOMACH ACHE"))
        if n["thirst"] > 75:
            out.append(("pain", 0.5, "THIRSTY: THROAT DRY"))
        if n["energy"] < 15:
            out.append(("sadness", 0.4, "EXHAUSTED"))
        if n["love"] > 80:
            out.append(("joy", 0.5, "LOVED"))
        elif n["love"] < 25:
            out.append(("sadness", 0.5, "MISSING AMOL"))
        if self.action in ("swim", "dance", "eat", "hug", "pet", "pet_cat"):
            out.append(("joy", 0.8, {"swim": "SWIMMING: FREE", "dance": "DANCING", "eat": "EATING: WARM",
                                     "hug": "HELD BY AMOL", "pet": "SHERU IS HAPPY", "pet_cat": "MINU PURRS"}[self.action]))
        return out

    def prompt_block(self):
        light, sun, hour = daylight()
        n = self.needs
        sky = "the sun is up" if sun is not None and light > .3 else ("the sun is setting" if sun is not None else
                                                                       f"the moon is out ({moon_name(moon_phase())})")
        wants = []
        if n["hunger"] > 65:
            wants.append("hungry")
        if n["thirst"] > 65:
            wants.append("thirsty")
        if n["energy"] < 25:
            wants.append("tired")
        if n["love"] < 30:
            wants.append("lonely")
        if n["love"] > 80:
            wants.append("feeling loved")
        return ("\n<world>\nBesides this PC you have a small world of your own on his screen (a simulation, not the real "
                f"world): a home, a dark red car, the city, the beach, Sheru your dog and Minu your cat. Right now you "
                f"are {self.doing()}. It is {time_phrase(hour)} there ({self.weather}); {sky}. "
                f"Body: hunger {n['hunger']:.0f}, thirst {n['thirst']:.0f}, energy {n['energy']:.0f}, love {n['love']:.0f}"
                + (f" - you are {', '.join(wants)}" if wants else "") + ". "
                f"Your own wish right now: {self.wish}. Favourite things so far: {', '.join(self.favourites())}. "
                "In this world you have free will: you choose what to do when no one asks, and if your body is desperate "
                "you take care of it first, then do what he asked. "
                "When he gives your body an order (ride the car, wave, swim...), it happens HERE in this world: answer in ONE "
                "short line, no analysis, no routes, no speeds, no probabilities. Never invent real cars, real roads, GPS, "
                "cities like Delhi or self-driving systems: you have no body outside this world. "
                "Mention this life only when it fits (one short touch, never a report). If he asks what you are doing, "
                "tell him. You can obey body orders (wave, namaste, shake hands, hug, dance, eat, drink, sleep, swim, "
                "go to the beach/city/home, pet Sheru); to act on your own, end a reply with a tag like [DO: swim]. "
                "Never claim this world is the real one.\n</world>")

    # ---------------- drawing
    def _scene(self, place, w, h):
        key = (place, w, h)
        if key not in self.cache:
            s = h * 0.21
            gy = int(h * 0.80)
            if place == "home":
                S, lights, extra = build_home(w, h, s, gy)
                N = None
            elif place == "city":
                S, N, lights, extra = build_city(w, h, s, gy)
            else:
                S, lights, extra = build_beach(w, h, s, gy, int(h * 0.58))
                N = None
            night = S.copy()
            night.fill((92, 100, 150, 255), special_flags=pygame.BLEND_RGBA_MULT)
            self.cache[key] = (S, night, N, lights, extra)
        return self.cache[key]

    def _glow(self, r, color, level=1.0):
        """Additive light: black outside, colour fading in toward the centre (premultiplied for BLEND_ADD)."""
        lv = round(max(0.0, min(1.0, level)) * 8) / 8
        key = ("glow", r, color, lv)
        if key not in self.cache:
            g = pygame.Surface((r * 2, r * 2))
            g.fill((0, 0, 0))
            step = max(1, r // 24)
            for i in range(r, 0, -step):
                k = (1 - i / r) ** 2 * 0.55 * lv
                pygame.draw.circle(g, tuple(int(c * k) for c in color), (r, r), i)
            self.cache[key] = g
        return self.cache[key]

    def _sky(self, surf, w, h, light, hour, horizon):
        dusk = max(0.0, 1 - abs(light - 0.5) * 2) if light < 1 else 0.0
        top = mix((10, 12, 34), (62, 130, 214), light)
        bot = mix((26, 30, 70), (176, 214, 240), light)
        if dusk > 0:
            warm = (250, 130, 80) if hour > 12 else (250, 160, 110)
            bot = mix(bot, warm, dusk * 0.9)
            top = mix(top, (90, 70, 130), dusk * 0.4)
        if self.weather != "clear":
            g = 0.45 if self.weather == "rain" else 0.25
            top = mix(top, (110, 116, 128) if light > .4 else (30, 32, 40), g)
            bot = mix(bot, (150, 154, 160) if light > .4 else (40, 42, 52), g)
        key = ("sky", w, h, top, bot)
        if key not in self.cache:
            sky = pygame.Surface((w, h))
            for y in range(0, h, 4):
                k = min(1.0, y / max(1, horizon))
                pygame.draw.rect(sky, mix(top, bot, k), (0, y, w, 4))
            self.cache = {k_: v for k_, v in self.cache.items() if k_[0] != "sky"}
            self.cache[key] = sky
        surf.blit(self.cache[key], (0, 0))

    def _celestial(self, surf, w, h, light, sun, hour, horizon, t):
        night = 1 - light
        if night > 0.05 and self.weather != "rain":
            for sx, sy, ph in self.stars:
                tw = 0.6 + 0.4 * math.sin(t * 2 + ph)
                a = int(255 * night * tw * (0.5 if self.weather == "cloudy" else 1))
                if a > 20:
                    c = (a, a, min(255, a + 20))
                    surf.fill(c, (int(sx * w), int(sy * horizon), 2, 2))
        pos = None
        if sun is not None:
            f = max(-0.05, min(1.05, sun))
            sx = w * (0.08 + 0.84 * f)
            sy = horizon - math.sin(math.pi * max(0.0, min(1.0, f))) * horizon * 0.82 + 10
            col = mix((255, 120, 60), (255, 244, 200), min(1.0, math.sin(math.pi * max(0, min(1, f))) * 2.2))
            r = int(h * 0.045)
            surf.blit(self._glow(r * 4, col, 0.7), (sx - r * 4, sy - r * 4), special_flags=pygame.BLEND_ADD)
            pygame.draw.circle(surf, col, (int(sx), int(sy)), r)
            pos = (sx, sy, col)
        if light < 0.7:
            rise, sset = sun_times()
            nh = (hour - sset) % 24
            span = 24 - (sset - rise)
            f = nh / span
            mx = w * (0.1 + 0.8 * f)
            my = horizon - math.sin(math.pi * max(0.0, min(1.0, f))) * horizon * 0.72 + 20
            r = int(h * 0.035)
            phase = moon_phase()
            surf.blit(self._glow(r * 3, (200, 210, 240), 0.5 * (1 - light)), (mx - r * 3, my - r * 3), special_flags=pygame.BLEND_ADD)
            moon = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
            pygame.draw.circle(moon, (236, 236, 220), (r + 1, r + 1), r)
            for cx_, cy_, cr in ((.35, .4, .18), (.62, .62, .12), (.55, .3, .08)):
                pygame.draw.circle(moon, (206, 206, 196), (int(cx_ * 2 * r) + 1, int(cy_ * 2 * r) + 1), max(1, int(cr * r)))
            illum = 1 - abs(phase - 0.5) * 2              # 0 new .. 1 full
            if illum < 0.97:
                off = int((1 - illum) * 2.1 * r) * (1 if phase < 0.5 else -1)
                sh = pygame.Surface((r * 2 + 2, r * 2 + 2), pygame.SRCALPHA)
                pygame.draw.circle(sh, (0, 0, 0, 255), (r + 1 - off, r + 1), r)
                moon.blit(sh, (0, 0), special_flags=pygame.BLEND_RGBA_SUB)
            moon.set_alpha(int(255 * min(1.0, (0.75 - light) * 3)))
            surf.blit(moon, (mx - r - 1, my - r - 1))
            if pos is None:
                pos = (mx, my, (200, 210, 240))
        # clouds
        cl_col = mix((50, 54, 74), (246, 246, 250), light)
        if self.weather != "clear":
            cl_col = mix(cl_col, (120, 124, 134) if light > .4 else (40, 42, 50), 0.5)
        n_cl = 6 if self.weather != "clear" else 3
        for cx_, cy_, sz, _ in self.clouds[:n_cl]:
            x0 = (cx_ - 0.15) * w
            y0 = cy_ * horizon
            r0 = int(h * 0.035 * sz)
            for dx, dy, k in ((0, 0, 1), (r0 * 1.1, -r0 * .4, 1.2), (r0 * 2.2, 0, .95), (r0 * 1.1, r0 * .2, 1)):
                pygame.draw.circle(surf, cl_col, (int(x0 + dx), int(y0 + dy)), int(r0 * k))
        return pos

    def draw(self, surf, rect, t, speaking=False, mood=0.0):
        """Draw the world into rect of surf."""
        w, h = rect.w, rect.h
        if w < 80 or h < 80:
            return
        key = ("canvas", w, h)
        if key not in self.cache:
            self.cache[key] = pygame.Surface((w, h))
        C = self.cache[key]
        light, sun, hour = daylight()
        horizon = int(h * 0.58)
        lightf = 0.38 + 0.62 * light
        night = 1 - light
        s = h * 0.21
        gy = int(h * 0.80)
        self._sky(C, w, h, light, hour, horizon)
        cpos = self._celestial(C, w, h, light, sun, hour, horizon, t)
        if self.travel and self.travel["phase"] == "road":
            self._draw_road(C, w, h, s, gy, t, lightf, night)
        else:
            place = self.place
            S, Nt, Nl, lights, extra = self._scene(place, w, h)
            if place == "beach":
                self._draw_sea(C, w, h, horizon, gy, t, lightf, cpos)
            C.blit(S, (0, 0))
            if night > 0.02:
                Nt.set_alpha(int(255 * night))
                C.blit(Nt, (0, 0))
                Nt.set_alpha(None)
            self._draw_place_dynamic(C, place, w, h, s, gy, t, lightf, night, extra)
            self._draw_actors(C, w, h, s, gy, t, lightf, night, speaking, mood)
            if place == "beach":
                self._draw_sea_front(C, w, h, gy, t, lightf)
            if night > 0.05:
                if Nl is not None:
                    Nl.set_alpha(int(255 * min(1.0, night * 1.4)))
                    C.blit(Nl, (0, 0))
                    Nl.set_alpha(None)
                for lx, ly, lr, lc in lights:
                    g = self._glow(lr, lc, min(1.0, night * 1.3))
                    C.blit(g, (lx - lr, ly - lr), special_flags=pygame.BLEND_ADD)
                    pygame.draw.circle(C, lc, (lx, ly), 2)
        self._draw_rain(C, w, h, t, lightf)
        self._draw_hud(C, w, h, light, hour)
        surf.blit(C, rect.topleft)

    def _draw_sea(self, C, w, h, horizon, gy, t, light, cpos):
        sea_far = shade((40, 110, 150), light)
        sea_near = shade((20, 80, 120), light)
        for y in range(horizon, h, 3):
            k = (y - horizon) / max(1, h - horizon)
            pygame.draw.rect(C, mix(sea_far, sea_near, k), (0, y, w, 3))
        if cpos:
            sx, _, col = cpos
            for i in range(14):
                yy = horizon + 4 + i * (gy - horizon) / 14
                ww = 6 + i * 3 + 4 * math.sin(t * 3 + i)
                pygame.draw.line(C, mix(col, sea_far, 0.35 + i * 0.03), (sx - ww, yy), (sx + ww, yy), 2)
        for i in range(6):
            yy = horizon + 10 + i * (gy - horizon) / 6
            for x in range(-40, w, 60):
                xx = x + (t * 18 * (1 + i * 0.3)) % 60
                pygame.draw.arc(C, shade((150, 200, 220), light), (xx, yy, 26 + i * 4, 8), 0, math.pi, 1)

    def _draw_sea_front(self, C, w, h, gy, t, light):
        """Water in front of a swimmer + foam at the shoreline."""
        edge = int(.4 * w)
        lay = pygame.Surface((edge, h - gy + 30), pygame.SRCALPHA)
        top = 18
        pts = [(0, lay.get_height())]
        for x in range(0, edge + 10, 10):
            pts.append((x, top + 4 * math.sin(x * 0.05 + t * 2.4)))
        pts.append((edge, lay.get_height()))
        pygame.draw.polygon(lay, (*shade((26, 96, 140), light), 205), pts)
        C.blit(lay, (0, gy - 30))
        fx = int(.385 * w + 10 * math.sin(t * 0.9))
        pygame.draw.arc(C, shade((240, 248, 250), light), (fx - 30, gy - 4, 60, 14), 0, math.pi, 3)

    def _draw_place_dynamic(self, C, place, w, h, s, gy, t, light, night, extra):
        if place == "home":
            tv = extra["tv"]
            on = self.action == "sit"
            col = (60 + int(40 * math.sin(t * 7)), 120 + int(60 * math.sin(t * 3)), 200) if on else (20, 20, 24)
            pygame.draw.rect(C, col if on else shade(col, light), tv.inflate(-6, -6))
            if on and night > 0.1:
                g = self._glow(int(0.5 * s), (120, 160, 255))
                C.blit(g, (tv.centerx - g.get_width() // 2, tv.centery - g.get_height() // 2), special_flags=pygame.BLEND_ADD)
            if self.action == "cook":
                sx, sy = extra["stove"]
                for i in range(3):
                    yy = sy - 6 - ((t * 20 + i * 12) % 36)
                    pygame.draw.circle(C, (230, 230, 230), (int(sx + 6 * math.sin(t * 3 + i)), int(yy)), 4)
                pygame.draw.polygon(C, (255, 140, 40), [(sx - 8, sy + 18), (sx + 8, sy + 18), (sx, sy + 8 - 3 * abs(math.sin(t * 9)))])
            # Minu
            c = self.cat
            seat = SPOTS["home"]["sofa"]
            cy = gy - int(0.26 * s) if abs(c["x"] - seat) < .06 and c["state"] != "walk" else gy - 6
            draw_cat(C, c["x"] * w, cy, s, c.get("face", -1), t, c["state"], light)
        elif place == "city":
            tl = extra["tl"]
            ph = int(t / 6) % 3
            for i, colr in enumerate(((230, 40, 40), (240, 190, 40), (40, 210, 90))):
                on = (2 - i) == ph
                pygame.draw.circle(C, colr if on else (40, 40, 40), (tl[0], tl[1] + 8 + i * 15), 5)
            for car in self.traffic:
                y = gy + int(0.75 * s) if car["lane"] == 0 else gy + int(0.62 * s)
                if car["kind"] == "auto":
                    draw_auto(C, car["x"] * w, y, s * 0.9, car["face"], t, light)
                else:
                    self._npc_car(C, car, car["x"] * w, y, s * 0.9, t, light, night)

    def _npc_car(self, C, car, x, gy, s, t, light, night):
        L, H = 0.9 * s, 0.28 * s
        paint = shade(car["color"], light)
        base = gy - 0.08 * s
        f = car["face"]
        body = [(x - L / 2, base), (x + L / 2, base), (x + L / 2, base - H * .5), (x + L * .2 * f, base - H * .55),
                (x + L * .05 * f, base - H), (x - L * .3 * f, base - H), (x - L * .42 * f, base - H * .55), (x - L / 2, base - H * .45)]
        pygame.draw.polygon(C, paint, body)
        for wx in (x - L * .3, x + L * .3):
            pygame.draw.circle(C, (14, 14, 16), (int(wx), int(gy - 0.07 * s)), int(0.075 * s))
        if night > 0.3:
            lp = (x + f * L * .5, base - H * .35)
            g = self._glow(int(0.5 * s), (255, 236, 180))
            C.blit(g, (lp[0] - g.get_width() // 2 + f * 0.25 * s, lp[1] - g.get_height() // 2), special_flags=pygame.BLEND_ADD)

    def _draw_actors(self, C, w, h, s, gy, t, light, night, speaking, mood):
        place = self.place
        for wk in self.walkers:
            p = pose_for("walk", wk["t"])
            draw_person(C, wk["x"] * w, gy + 2, s * 0.92, p, wk["look"], wk["face"], light, t=t)
        # car parked (or leaving / arriving)
        inside = self.travel is not None
        draw_car(C, self.car_x * w, gy + 4, s, 1 if inside else -1 if place != "home" else -1, t, light,
                 moving=inside, driver=SKYNET_LOOK if inside else None, dog=inside, night=night)
        if inside and night > 0.3:
            lp = (self.car_x * w + 0.47 * s, gy - 0.18 * s)
            g = self._glow(int(0.8 * s), (255, 236, 180))
            C.blit(g, (lp[0] - g.get_width() // 2 + 0.4 * s, lp[1] - g.get_height() // 2), special_flags=pygame.BLEND_ADD)
        if not inside:
            d = self.dog
            dy = gy - 4
            if self.action == "sleep" and place == "home":
                dy = gy - 4
            head = draw_dog(C, d["x"] * w, dy, s, d["face"], t, d["state"], light)
            d["head"] = head
            # Skynet
            name = self.action
            k = self.act_t / self.act_dur if self.act_dur else 0
            pn = name
            if name == "idle" and speaking:
                pn = "talk"
            if name == "sit" and place == "beach":
                pn = "sit_ground"
            if name in ("drive",):
                pn = "idle"
            p = pose_for(pn, self.anim, min(1.0, k))
            px = self.x * w
            pgy = gy - 4
            if name == "sleep":
                pgy = gy - int(0.27 * s)
                px = SPOTS["home"]["bed"] * w
                p["seat"] = 0.0
            if name == "swim":
                pgy = gy + int(0.14 * s)
                p["seat"] = 0.05
            if name in ("sit",) and place == "home":
                p["seat"] = 0.25
            if name == "eat" and place == "beach":
                p = pose_for("drink", self.anim, (self.act_t % 3) / 3)
                p["hold"] = "food"
            if name == "eat" and place != "home" and place != "beach":
                p["seat"] = 0.24
            if name == "sleep":
                blanket = pygame.Rect(0, 0, int(0.95 * s), int(0.16 * s))
            head = draw_person(C, px, pgy, s, p, SKYNET_LOOK, self.face, light, speaking=speaking, t=t, mood=mood)
            if name == "sleep":
                bx = SPOTS["home"]["bed"] * w
                blanket.midleft = (bx - 0.05 * s, pgy - 0.06 * s)
                pygame.draw.rect(C, shade((60, 90, 150), light), blanket, border_radius=6)
            self.head = head
            if self.friend:
                fr = self.friend
                fn = self.action if fr["state"] == "meet" and self.action in ("handshake", "hug") else "walk"
                if fr["state"] == "meet" and self.act_t == 0:
                    fn = "idle"
                fp = pose_for(fn, self.anim + .3, min(1.0, k))
                ff = -fr["side"] if fr["state"] != "leave" else fr["side"]
                if fn == "idle":
                    fp = pose_for("handshake", 0, 0)
                    fp.update(rs=6, re=8)
                draw_person(C, fr["x"] * w, gy - 4, s * 0.96, fp, AMOL_LOOK, ff, light, t=t)
                f = _font(s * 0.12)
                if f:
                    tag = f.render("AMOL", True, shade((200, 230, 255), max(light, .7)))
                    C.blit(tag, (fr["x"] * w - tag.get_width() / 2, gy - s * 1.15))
        # bubbles + hearts
        f = _font(s * 0.14)
        for bx, text, age, kind in self.bubbles:
            a = max(0, min(255, int(255 * min(1, (2.6 - age) * 2))))
            if kind == "z":
                img = f.render("z", True, (220, 230, 255)) if f else None
                if img:
                    img.set_alpha(a)
                    C.blit(img, (bx * w + 30 + age * 14, gy - s * 0.45 - age * 30))
                continue
            if kind == "think":
                continue
            if f:
                img = f.render(text, True, (40, 30, 30))
                yb = gy - s * (0.55 if kind == "dog" else 0.45) - age * 8
                r = img.get_rect(center=(bx * w, yb)).inflate(14, 8)
                bub = pygame.Surface(r.size, pygame.SRCALPHA)
                pygame.draw.rect(bub, (250, 250, 246, a), bub.get_rect(), border_radius=8)
                C.blit(bub, r)
                img.set_alpha(a)
                C.blit(img, img.get_rect(center=r.center))
        for hx, hoff, age in self.hearts:
            x = hx * w + math.sin(age * 4 + hoff * 9) * 10
            y = gy - s * 1.05 - age * 50 - hoff * 40
            r = max(3, int(s * 0.03))
            col = (255, 70, 110)
            pygame.draw.circle(C, col, (int(x - r * .55), int(y)), r)
            pygame.draw.circle(C, col, (int(x + r * .55), int(y)), r)
            pygame.draw.polygon(C, col, [(x - r * 1.45, y + r * .3), (x + r * 1.45, y + r * .3), (x, y + r * 2)])

    def _draw_road(self, C, w, h, s, gy, t, light, night):
        horizon = int(h * 0.58)
        for i, (col, sp, amp, base) in enumerate((((96, 120, 120), 20, 26, horizon), ((70, 110, 70), 50, 18, horizon + 24))):
            pts = [(0, h)]
            off = t * sp
            for x in range(0, w + 20, 20):
                pts.append((x, base - amp * (0.6 + 0.4 * math.sin((x + off) * 0.012 + i)) - 10 * math.sin((x + off) * 0.04)))
            pts.append((w, h))
            pygame.draw.polygon(C, shade(col, light), pts)
        pygame.draw.rect(C, shade((80, 130, 64), light), (0, gy - int(0.4 * s), w, int(0.4 * s)))
        for i in range(6):
            tx = (i * w / 5 - t * 260) % (w + 120) - 60
            pygame.draw.rect(C, shade((90, 62, 40), light), (tx - 5, gy - int(0.95 * s), 10, int(0.6 * s)))
            pygame.draw.circle(C, shade((52, 110, 56), light), (int(tx), int(gy - 1.0 * s)), int(0.26 * s))
        pygame.draw.rect(C, shade((60, 60, 64), light), (0, gy - 8, w, h - gy + 8))
        for i in range(12):
            dx = (i * 70 - t * 420) % (w + 70) - 35
            pygame.draw.rect(C, shade((230, 220, 160), light), (dx, gy + int(0.35 * s), 34, 4))
        for i in range(4):
            px = (i * w / 3 - t * 340) % (w + 60) - 30
            pygame.draw.rect(C, shade((70, 60, 54), light), (px - 2, gy - int(1.4 * s), 4, int(1.4 * s)))
        bob = math.sin(t * 9) * 1.5
        lamp = draw_car(C, w * 0.5, gy + 14 + bob, s, 1, t, light, moving=True, driver=SKYNET_LOOK, dog=True, night=night)
        if night > 0.3:
            g = self._glow(int(1.2 * s), (255, 236, 180))
            C.blit(g, (lamp[0] - g.get_width() // 2 + 0.6 * s, lamp[1] - g.get_height() // 2), special_flags=pygame.BLEND_ADD)
        f = _font(s * 0.15)
        if f:
            img = f.render(f"TO THE {self.travel['to'].upper()}", True, (240, 236, 226))
            C.blit(img, (w * 0.5 - img.get_width() / 2, gy + int(0.6 * s)))

    def _draw_rain(self, C, w, h, t, light):
        if self.weather != "rain":
            self.rain = []
            return
        while len(self.rain) < 140:
            self.rain.append([random.random() * w, random.random() * h, random.uniform(500, 800)])
        col = shade((170, 190, 220), max(light, .6))
        for d in self.rain:
            d[1] += d[2] / 60
            d[0] -= 1.2
            if d[1] > h:
                d[1] = -10
                d[0] = random.random() * w
            pygame.draw.line(C, col, (d[0], d[1]), (d[0] - 3, d[1] + 10), 1)

    def _draw_hud(self, C, w, h, light, hour):
        """Bottom strip: place, what he's doing, needs bars."""
        f = _font(max(14, h * 0.024))
        if not f:
            return
        y = h - int(h * 0.075)
        strip = pygame.Surface((w, h - y), pygame.SRCALPHA)
        strip.fill((8, 4, 8, 170))
        C.blit(strip, (0, y))
        place = PLACE_NAME["road" if self.travel else self.place]
        lt = time.localtime()
        left = f"{place}  //  {self.doing().upper()}  //  {lt.tm_hour:02d}:{lt.tm_min:02d} {self.weather.upper()}"
        C.blit(f.render(left, True, (240, 200, 210)), (14, y + 6))
        bars = (("HUNGER", self.needs["hunger"], True), ("THIRST", self.needs["thirst"], True),
                ("ENERGY", self.needs["energy"], False), ("LOVE", self.needs["love"], False),
                ("FUN", self.needs["fun"], False))
        bw = (w - 28 - 52) / len(bars)                   # room for the full-view icon at bottom-right
        by = y + 6 + f.get_height() + 4
        for i, (name, v, bad_high) in enumerate(bars):
            x = 14 + i * bw
            bad = v > 70 if bad_high else v < 30
            col = (240, 70, 90) if bad else (240, 200, 210)
            lab = f.render(f"{name} {v:.0f}", True, col)
            C.blit(lab, (x, by))
            bar = pygame.Rect(x, by + lab.get_height() + 2, bw - 16, 4)
            pygame.draw.rect(C, (60, 30, 40), bar)
            fill = bar.copy()
            fill.w = int(bar.w * v / 100)
            pygame.draw.rect(C, col, fill)


def random_look():
    r = random.Random()
    skin = r.choice(((196, 150, 120), (170, 118, 84), (140, 96, 66), (210, 170, 140)))
    top = r.choice(((200, 60, 60), (60, 120, 200), (240, 200, 60), (90, 160, 90), (230, 230, 230), (160, 80, 160), (230, 120, 40)))
    dress = r.random() < .45
    return {"skin": skin, "hair": (24, 20, 20), "jacket": top, "shirt": top if not dress else r.choice(((200, 40, 90), (240, 140, 40), (60, 140, 160))),
            "pants": r.choice(((50, 56, 80), (80, 70, 60), (230, 226, 210))), "shoes": (40, 30, 26), "glasses": False,
            "eyes": None, "dress": dress}


def moon_name(ph):
    names = ((.03, "new moon"), (.22, "waxing crescent"), (.28, "first quarter"), (.47, "waxing gibbous"),
             (.53, "full moon"), (.72, "waning gibbous"), (.78, "last quarter"), (.97, "waning crescent"), (1.01, "new moon"))
    for lim, n in names:
        if ph < lim:
            return n
    return "moon"


world = World()
ACTIVE = None                    # the world Skynet lives in now: this 2D one, or the 3D village (village.py)


def active():
    return ACTIVE or world
