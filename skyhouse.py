"""skyhouse.py - Skynet's home in the village, fully furnished and walkable.

Ground floor (12 m x 9 m, front door facing the road):
  HALL      L-sofa, 65" TV on a TV unit, PS5 + controller, WiFi router, speakers, bookshelf, coffee table,
            rug, floor lamp, ceiling fan, AC, wall clock, plant, shoe rack
  KITCHEN   L-counter with marble top, gas stove + pressure cooker, sink, double-door fridge, microwave,
            mixer, chimney hood, RO water purifier, wall cabinets, dining table for four, fruit bowl
  BEDROOM 1 (Skynet's) double bed, side tables + lamps, wardrobe, gaming desk with PC (RGB tower,
            monitor, keyboard, mouse, headphones), gaming chair, ceiling fan
  BATHROOM  shower with glass panel, geyser, toilet, wash basin + mirror, bucket and mug, washing machine
  BEDROOM 2 (guest) single bed, cupboard, study table + chair, plant
  TERRACE   outside staircase to the roof: railing, two chairs + table, jhula (swing), plants, water
            tank, solar panels, clothesline, dish antenna

The walls come in two sets: full (seen from outside) and low cut-away walls (used when the camera follows
Skynet indoors, so you see him in his rooms, like a doll's house).
"""
import math

from gfx3d import T, S, Rx, Ry

C = (17.0, -10.5)                 # centre of the house (x, z); the front faces +z (the road)
HW, HD = 6.0, 4.5                 # half width / half depth
WALL_H = 2.9
DOOR_X = -1.0                     # front door, local x
D = math.radians


def W(lx, lz):
    """Local house coordinates -> village (x, z)."""
    return (C[0] + lx, C[1] + lz)


def inside(x, z, pad=0.0):
    return abs(x - C[0]) < HW - pad and abs(z - C[1]) < HD - pad


FLOOR_Y = 0.0                     # set by build()
TERRACE_Y = 0.0

DOOR_OUT = W(DOOR_X, HD + 1.3)
STAIR_BASE = W(6.55, HD - 0.3)
STAIR_TOP = W(6.55, -HD + 0.9)
ROOF_LANDING = W(5.0, -HD + 0.9)

# walking graph inside the house (joined to the village paths at "hd")
NODES = {
    "h_hd": DOOR_OUT, "h_hin": W(DOOR_X, 3.4), "h_hall": W(-3.0, 2.0), "h_kit": W(1.4, 1.5),
    "h_c1": W(-1.8, 0.8), "h_c2": W(0.4, 0.8), "h_c3": W(2.6, 0.8),
    "h_b1": W(-1.8, -1.0), "h_b1c": W(-3.4, -1.6), "h_ba": W(0.4, -1.1), "h_b2": W(2.6, -1.0), "h_b2c": W(3.8, -1.8),
    "h_sb": STAIR_BASE,
}
EDGES = [("e3", "h_hd"), ("h_hd", "h_hin"), ("h_hin", "h_hall"), ("h_hin", "h_kit"), ("h_hin", "h_c1"), ("h_hall", "h_c1"), ("h_c1", "h_c2"),
         ("h_c2", "h_c3"), ("h_kit", "h_c2"), ("h_kit", "h_c3"), ("h_c1", "h_b1"), ("h_b1", "h_b1c"), ("h_c2", "h_ba"), ("h_c3", "h_b2"),
         ("h_b2", "h_b2c"), ("h_hd", "h_sb")]
INTERIOR = {"h_hin", "h_hall", "h_kit", "h_c1", "h_c2", "h_c3", "h_b1", "h_b1c", "h_ba", "h_b2", "h_b2c"}

# where things are done: position, facing (yaw), and how high the body sits
SPOTS = {
    "sofa": (W(-3.3, 3.55), math.pi, "seat"), "sofa2": (W(-4.4, 3.55), math.pi, "seat"),
    "desk": (W(-4.95, -1.25), -math.pi / 2, "seat"), "bed": (W(-3.15, -3.1), 0.0, "bed"),
    "bed_tara": (W(-4.05, -3.1), 0.0, "bed"),
    "stove": (W(4.95, 2.55), math.pi / 2, "floor"), "fridge": (W(4.6, 3.85), math.pi / 2, "floor"),
    "dining": (W(1.45, 2.45), math.pi / 2, "seat"), "shower": (W(0.25, -3.75), math.pi, "floor"),
    "basin": (W(1.0, -1.0), math.pi / 2, "floor"), "bookshelf": (W(-5.0, 1.9), -math.pi / 2, "floor"),
    "hall": (W(-3.0, 1.6), 0.0, "floor"), "kitchen": (W(2.6, 1.4), 0.0, "floor"),
    "bedroom": (W(-3.2, -1.4), 0.0, "floor"), "guest": (W(3.8, -1.6), 0.0, "floor"),
    "rug": (W(-3.2, 1.7), 0.0, "floor"), "terrace_chair": (W(-2.6, -1.3), math.pi * 0.75, "terrace"),
    "terrace_swing": (W(2.0, -1.8), math.pi, "terrace"),
}

# -- colours
EXT = (0.20, 0.20, 0.23)
INT = (0.88, 0.86, 0.82)
RED = (0.95, 0.08, 0.15)


class Shell:
    """Collects instances for one render group."""

    def __init__(self):
        self.items = {}

    def add(self, mesh, m, col, emit=0.0):
        self.items.setdefault(mesh, []).append((m, (col[0], col[1], col[2], emit)))


def build(B, height):
    """Add the house to builder B (always-visible parts) and return the wall groups."""
    global FLOOR_Y, TERRACE_Y
    gy = height(*C)
    FLOOR_Y = gy + 0.30
    TERRACE_Y = FLOOR_Y + WALL_H + 0.18
    F = FLOOR_Y
    full, low = Shell(), Shell()

    def at(lx, y, lz):
        x, z = W(lx, lz)
        return T(x, y, z)

    def box(group, lx, y, lz, sx, sy, sz, col, rot=0.0, emit=0.0):
        m = at(lx, y, lz) @ Ry(rot) @ S(sx, sy, sz)
        if group is None:
            B.add("cube", m, col, emit)
        else:
            group.add("cube", m, col, emit)

    def mesh(group, kind, m, col, emit=0.0):
        (B.add if group is None else group.add)(kind, m, col, emit)

    # plinth + floors
    box(None, 0, gy + 0.15, 0, 2 * HW + 0.6, 0.30, 2 * HD + 0.6, (0.38, 0.38, 0.40))
    box(None, -3.0, F + 0.01, 2.25, 6.0, 0.02, 4.5, (0.90, 0.88, 0.84))              # hall marble
    box(None, 3.0, F + 0.01, 2.25, 6.0, 0.02, 4.5, (0.80, 0.78, 0.74))               # kitchen tiles
    box(None, -3.4, F + 0.01, -2.25, 5.2, 0.02, 4.5, (0.55, 0.38, 0.24))             # bedroom 1 wood
    box(None, 0.4, F + 0.01, -2.25, 2.4, 0.02, 4.5, (0.60, 0.76, 0.86))              # bathroom tiles
    box(None, 3.8, F + 0.01, -2.25, 4.4, 0.02, 4.5, (0.62, 0.45, 0.30))              # bedroom 2 wood
    box(None, -3.2, F + 0.025, 1.9, 3.0, 0.01, 2.2, (0.55, 0.12, 0.16))              # hall rug
    box(None, 0, gy + 0.12, HD + 0.9, 2.0, 0.24, 1.2, (0.45, 0.45, 0.47))             # front step

    # ---------------- walls: full set and cut-away set
    def wall_x(group, z, x0, x1, h, col, gaps=()):
        """Wall along x at local z from x0 to x1, with door gaps [(cx, width)]."""
        segs, x = [], x0
        for cx, wdt in sorted(gaps):
            if cx - wdt / 2 > x:
                segs.append((x, cx - wdt / 2))
            x = cx + wdt / 2
        if x < x1:
            segs.append((x, x1))
        for a, b in segs:
            box(group, (a + b) / 2, F + h / 2, z, b - a, h, 0.16, col)
        for cx, wdt in gaps:                                               # lintel over the door (full only)
            if h > 2.3:
                box(group, cx, F + 2.45 + (h - 2.45) / 2, z, wdt, h - 2.45, 0.16, col)

    def wall_z(group, x, z0, z1, h, col, gaps=()):
        segs, z = [], z0
        for cz, wdt in sorted(gaps):
            if cz - wdt / 2 > z:
                segs.append((z, cz - wdt / 2))
            z = cz + wdt / 2
        if z < z1:
            segs.append((z, z1))
        for a, b in segs:
            box(group, x, F + h / 2, (a + b) / 2, 0.16, h, b - a, col)

    for group, h, hi in ((full, WALL_H, WALL_H), (low, 0.55, 1.0)):
        wall_x(group, HD, -HW, HW, h, EXT, gaps=((DOOR_X, 1.0),))           # front
        wall_x(group, -HD, -HW, HW, h, EXT)                                   # back
        wall_z(group, -HW, -HD, HD, h, EXT)                                   # left
        wall_z(group, HW, -HD, HD, h, EXT)                                    # right
        wall_x(group, 0.0, -HW, HW, hi, INT, gaps=((-1.8, 0.95), (0.4, 0.85), (2.6, 0.95)))
        wall_z(group, -0.8, -HD, 0.0, hi, INT)
        wall_z(group, 1.6, -HD, 0.0, hi, (0.78, 0.88, 0.94))
    # exterior details (full set): windows, red light strip, roof slab, parapet
    for lx in (-4.2, 3.6):
        box(full, lx, F + 1.55, HD + 0.09, 2.2, 1.3, 0.04, (1, 0.8, 0.45), emit=2.0)
    for lx in (-3.4, 3.8):
        box(full, lx, F + 1.6, -HD - 0.09, 1.6, 1.1, 0.04, (1, 0.8, 0.45), emit=2.0)
    for lz in (-2.2, 2.2):
        box(full, -HW - 0.09, F + 1.6, lz, 0.04, 1.1, 1.6, (1, 0.8, 0.45), emit=2.0)
        box(full, HW + 0.09, F + 1.6, lz, 0.04, 1.1, 1.6, (1, 0.8, 0.45), emit=2.0)
    box(full, 0, F + WALL_H - 0.2, HD + 0.1, 2 * HW, 0.07, 0.05, RED, emit=1.0)
    box(full, 0, F + WALL_H + 0.09, 0, 2 * HW + 0.3, 0.18, 2 * HD + 0.3, (0.14, 0.14, 0.16))
    for lz in (-HD - 0.1, HD + 0.1):                                           # terrace railing
        box(full, 0, TERRACE_Y + 0.5, lz, 2 * HW + 0.3, 0.06, 0.06, (0.55, 0.55, 0.6))
        for i in range(13):
            box(full, -HW + i, TERRACE_Y + 0.25, lz, 0.05, 0.5, 0.05, (0.55, 0.55, 0.6))
    for lx in (-HW - 0.1, HW + 0.1):
        box(full, lx, TERRACE_Y + 0.5, 0, 0.06, 0.06, 2 * HD + 0.3, (0.55, 0.55, 0.6))
        for i in range(10):
            box(full, lx, TERRACE_Y + 0.25, -HD + i, 0.05, 0.5, 0.05, (0.55, 0.55, 0.6))
    # terrace furniture (on the roof: part of the full set)
    box(full, -2.6, TERRACE_Y + 0.45, -2.3, 0.9, 0.06, 0.9, (0.95, 0.95, 0.95))      # table
    box(full, -2.6, TERRACE_Y + 0.22, -2.3, 0.08, 0.45, 0.08, (0.6, 0.6, 0.6))
    for lx, lz, r in ((-2.6, -1.3, 0.0), (-3.6, -2.4, math.pi / 2)):                  # chairs
        box(full, lx, TERRACE_Y + 0.45, lz, 0.55, 0.06, 0.55, (0.85, 0.35, 0.2), rot=r)
        box(full, lx + 0.25 * math.sin(r), TERRACE_Y + 0.75, lz + 0.25 * math.cos(r), 0.55, 0.6, 0.06, (0.85, 0.35, 0.2), rot=r)
    for lx in (1.2, 2.8):                                                             # jhula frame
        box(full, lx, TERRACE_Y + 1.1, -1.8, 0.08, 2.2, 0.08, (0.45, 0.3, 0.2))
    box(full, 2.0, TERRACE_Y + 2.2, -1.8, 1.8, 0.08, 0.08, (0.45, 0.3, 0.2))
    box(full, 2.0, TERRACE_Y + 0.5, -1.8, 1.2, 0.08, 0.5, (0.55, 0.36, 0.2))
    for lx in (1.5, 2.5):
        box(full, lx, TERRACE_Y + 1.35, -1.8, 0.02, 1.7, 0.02, (0.3, 0.3, 0.3))
    mesh(full, "cyl", at(4.6, TERRACE_Y, 2.8) @ S(1.4, 1.3, 1.4), (0.15, 0.15, 0.16))        # water tank
    for i in range(3):                                                                  # solar panels
        mesh(full, "cube", at(-4.8 + i * 1.5, TERRACE_Y + 0.5, 2.6) @ Rx(D(-25)) @ S(1.3, 0.05, 0.9), (0.12, 0.18, 0.35))
    box(full, 0.5, TERRACE_Y + 1.6, 3.0, 4.0, 0.015, 0.015, (0.8, 0.8, 0.8))              # clothesline
    for i, c in enumerate(((0.9, 0.2, 0.2), (0.2, 0.4, 0.8), (0.95, 0.95, 0.95))):
        box(full, -0.6 + i * 1.0, TERRACE_Y + 1.3, 3.0, 0.6, 0.55, 0.02, c)
    for lx, lz in ((-5.4, -3.8), (5.3, -2.0), (-5.4, 0.5), (0.5, -3.9)):                 # plants
        mesh(full, "cyl", at(lx, TERRACE_Y, lz) @ S(0.4, 0.35, 0.4), (0.7, 0.35, 0.22))
        mesh(full, "ico", at(lx, TERRACE_Y + 0.6, lz) @ S(0.6), (0.25, 0.55, 0.25))
    mesh(full, "disc", at(-5.2, TERRACE_Y + 0.9, -0.8) @ Rx(D(60)) @ S(0.8), (0.85, 0.85, 0.88))
    mesh(full, "cyl", at(5.4, TERRACE_Y, -3.6) @ S(0.06, 2.6, 0.06), (0.5, 0.5, 0.55))         # antenna
    mesh(full, "ico", at(5.4, TERRACE_Y + 2.7, -3.6) @ S(0.16), (1.0, 0.1, 0.15), 1.0)

    # ---------------- outside staircase to the terrace (always visible)
    n = 14
    for i in range(n):
        lz = HD - 0.4 - i * ((2 * HD - 1.3) / n)
        y = FLOOR_Y - 0.3 + (i + 1) * ((TERRACE_Y - FLOOR_Y + 0.3) / n)
        box(None, 6.55, y - 0.08, lz, 1.0, 0.16, 0.6, (0.45, 0.45, 0.48))
    box(None, 7.08, (FLOOR_Y + TERRACE_Y) / 2 + 0.3, 0.0, 0.05, 0.05, 2 * HD - 1.0, (0.6, 0.6, 0.65), rot=0.0)
    # open front door
    box(None, DOOR_X - 0.45, F + 1.05, HD + 0.45, 0.06, 2.1, 0.9, (0.15, 0.10, 0.10))

    # ---------------- HALL
    box(None, -4.0, F + 0.25, 0.35, 2.6, 0.5, 0.5, (0.25, 0.22, 0.22))                 # TV unit
    box(None, -4.0, F + 1.25, 0.12, 2.4, 1.35, 0.08, (0.05, 0.05, 0.06))               # TV (screen drawn live)
    box(None, -5.1, F + 0.75, 0.3, 0.25, 0.6, 0.25, (0.1, 0.1, 0.12))                   # speakers
    box(None, -2.9, F + 0.75, 0.3, 0.25, 0.6, 0.25, (0.1, 0.1, 0.12))
    box(None, -2.55, F + 0.72, 0.38, 0.12, 0.42, 0.32, (0.96, 0.96, 0.97))              # PS5
    box(None, -2.55, F + 0.72, 0.38, 0.04, 0.42, 0.33, (0.08, 0.08, 0.1))
    box(None, -4.9, F + 0.54, 0.4, 0.22, 0.05, 0.16, (0.95, 0.95, 0.95))                 # WiFi router
    for i in range(3):
        box(None, -4.98 + i * 0.08, F + 0.65, 0.33, 0.015, 0.18, 0.015, (0.9, 0.9, 0.9))
    # L-sofa
    box(None, -3.6, F + 0.22, 3.6, 3.2, 0.44, 0.9, (0.38, 0.40, 0.45))
    box(None, -3.6, F + 0.62, 4.05, 3.2, 0.6, 0.2, (0.34, 0.36, 0.41))
    box(None, -5.4, F + 0.22, 2.6, 0.9, 0.44, 1.2, (0.38, 0.40, 0.45))
    box(None, -5.85, F + 0.62, 2.9, 0.2, 0.6, 2.0, (0.34, 0.36, 0.41))
    for lx in (-4.6, -3.4, -2.3):
        box(None, lx, F + 0.75, 3.85, 0.5, 0.35, 0.15, (0.75, 0.2, 0.25))                # cushions
    box(None, -3.4, F + 0.22, 1.95, 1.4, 0.06, 0.7, (0.45, 0.30, 0.18))                  # coffee table
    for sx in (-0.6, 0.6):
        for sz in (-0.28, 0.28):
            box(None, -3.4 + sx, F + 0.1, 1.95 + sz, 0.06, 0.2, 0.06, (0.3, 0.2, 0.12))
    box(None, -3.0, F + 0.27, 1.95, 0.22, 0.04, 0.12, (0.06, 0.06, 0.08))               # controller on table
    box(None, -3.8, F + 0.27, 1.9, 0.18, 0.03, 0.25, (0.8, 0.2, 0.2))                   # magazine
    box(None, -5.75, F + 1.0, 1.2, 0.35, 2.0, 1.2, (0.42, 0.28, 0.18))                   # bookshelf
    book_cols = ((0.8, 0.2, 0.2), (0.2, 0.4, 0.8), (0.9, 0.75, 0.2), (0.2, 0.6, 0.3), (0.6, 0.3, 0.6))
    for row in range(4):
        for k in range(6):
            box(None, -5.62, F + 0.3 + row * 0.48, 0.75 + k * 0.17, 0.2, 0.36, 0.12, book_cols[(row + k) % 5])
    box(None, -5.4, F + 0.75, 4.1, 0.05, 1.5, 0.05, (0.2, 0.2, 0.2))                    # floor lamp
    box(None, -5.4, F + 1.55, 4.1, 0.35, 0.3, 0.35, (1.0, 0.85, 0.6), emit=3.0)
    mesh(None, "cyl", at(-0.6, F, 0.4) @ S(0.4, 0.4, 0.4), (0.7, 0.4, 0.25))              # plant
    mesh(None, "ico", at(-0.6, F + 0.8, 0.4) @ S(0.7), (0.25, 0.55, 0.28))
    box(None, -3.0, F + 2.4, 4.4, 1.0, 0.3, 0.25, (0.95, 0.95, 0.95))                    # AC
    mesh(None, "cyl", at(-1.8, F + 2.0, 4.42) @ Rx(D(90)) @ S(0.35, 0.03, 0.35), (0.95, 0.95, 0.95))  # wall clock
    box(None, -4.2, F + 2.0, 0.22, 0.6, 0.45, 0.03, (0.6, 0.45, 0.25))                   # photo frame
    box(None, -0.3, F + 0.25, 3.9, 0.6, 0.5, 0.35, (0.45, 0.3, 0.2))                     # shoe rack

    # ---------------- KITCHEN
    box(None, 5.65, F + 0.45, 2.2, 0.6, 0.9, 3.2, (0.95, 0.95, 0.96))                    # counter (right wall)
    box(None, 5.65, F + 0.92, 2.2, 0.66, 0.05, 3.25, (0.30, 0.30, 0.32))                 # granite top
    box(None, 4.0, F + 0.45, 0.4, 3.4, 0.9, 0.6, (0.95, 0.95, 0.96))                      # counter (back)
    box(None, 4.0, F + 0.92, 0.4, 3.45, 0.05, 0.66, (0.30, 0.30, 0.32))
    for lz in (1.0, 1.8, 2.6, 3.4):
        box(None, 5.33, F + 0.45, lz, 0.02, 0.7, 0.7, (0.75, 0.2, 0.25))                 # cabinet doors
    box(None, 5.65, F + 0.97, 2.55, 0.5, 0.04, 0.7, (0.15, 0.15, 0.16))                  # gas stove
    mesh(None, "cyl", at(5.6, F + 0.99, 2.3) @ S(0.3, 0.32, 0.3), (0.75, 0.75, 0.78))      # pressure cooker
    mesh(None, "cyl", at(5.6, F + 0.99, 2.85) @ S(0.32, 0.12, 0.32), (0.25, 0.25, 0.28))   # kadhai
    box(None, 5.75, F + 2.0, 2.55, 0.5, 0.5, 0.8, (0.2, 0.2, 0.22))                      # chimney hood
    box(None, 5.65, F + 0.92, 1.3, 0.5, 0.02, 0.5, (0.7, 0.72, 0.75))                    # sink
    box(None, 5.9, F + 1.1, 1.3, 0.05, 0.3, 0.05, (0.75, 0.75, 0.78))
    box(None, 5.5, F + 1.0, 3.9, 0.7, 2.0, 0.75, (0.72, 0.73, 0.76))                      # fridge
    box(None, 5.13, F + 1.0, 3.72, 0.02, 1.9, 0.02, (0.4, 0.4, 0.42))
    box(None, 3.2, F + 1.13, 0.35, 0.5, 0.36, 0.38, (0.15, 0.15, 0.17))                  # microwave
    box(None, 4.5, F + 1.1, 0.35, 0.2, 0.32, 0.2, (0.85, 0.85, 0.88))                     # mixer
    box(None, 2.4, F + 1.6, 0.13, 0.4, 0.6, 0.15, (0.9, 0.9, 0.95))                       # RO purifier
    box(None, 4.0, F + 2.15, 0.25, 3.4, 0.6, 0.35, (0.65, 0.15, 0.2))                     # wall cabinets
    box(None, 2.5, F + 0.75, 2.45, 1.3, 0.06, 0.9, (0.45, 0.30, 0.18))                    # dining table
    for sx in (-0.55, 0.55):
        for sz in (-0.35, 0.35):
            box(None, 2.5 + sx, F + 0.37, 2.45 + sz, 0.06, 0.74, 0.06, (0.3, 0.2, 0.12))
    for lx, lz, r in ((1.55, 2.45, math.pi / 2), (3.45, 2.45, -math.pi / 2), (2.5, 1.65, 0.0), (2.5, 3.25, math.pi)):
        box(None, lx, F + 0.45, lz, 0.45, 0.06, 0.45, (0.55, 0.36, 0.2), rot=r)
        box(None, lx - 0.2 * math.sin(r), F + 0.75, lz - 0.2 * math.cos(r), 0.45, 0.6, 0.05, (0.55, 0.36, 0.2), rot=r)
    mesh(None, "cyl", at(2.5, F + 0.78, 2.45) @ S(0.35, 0.1, 0.35), (0.9, 0.9, 0.9))       # fruit bowl
    for k, c in enumerate(((0.9, 0.2, 0.15), (0.95, 0.8, 0.2), (0.3, 0.7, 0.2))):
        mesh(None, "ico", at(2.42 + k * 0.08, F + 0.9, 2.45) @ S(0.1), c)

    # ---------------- BEDROOM 1 (Skynet's)
    box(None, -3.6, F + 0.25, -3.35, 1.9, 0.5, 2.1, (0.30, 0.22, 0.16))                  # bed frame
    box(None, -3.6, F + 0.55, -3.35, 1.8, 0.12, 2.0, (0.92, 0.92, 0.94))                 # mattress
    box(None, -3.6, F + 0.64, -2.95, 1.8, 0.06, 1.2, (0.55, 0.06, 0.12))                 # blanket
    for sx in (-0.45, 0.45):
        box(None, -3.6 + sx, F + 0.68, -4.1, 0.7, 0.14, 0.35, (0.96, 0.96, 0.98))        # pillows
    box(None, -3.6, F + 0.9, -4.45, 2.0, 0.9, 0.1, (0.25, 0.18, 0.12))                   # headboard
    for sx in (-1.4, 1.4):
        box(None, -3.6 + sx, F + 0.28, -4.15, 0.5, 0.56, 0.45, (0.3, 0.22, 0.16))        # side tables
        box(None, -3.6 + sx, F + 0.72, -4.15, 0.22, 0.32, 0.22, (1.0, 0.8, 0.5), emit=3.0)
    box(None, -1.3, F + 1.1, -3.4, 0.6, 2.2, 1.6, (0.35, 0.26, 0.2))                      # wardrobe
    box(None, -1.0, F + 1.1, -3.4, 0.02, 2.0, 0.02, (0.6, 0.5, 0.3))
    box(None, -5.6, F + 0.74, -1.25, 0.7, 0.05, 1.6, (0.12, 0.12, 0.14))                  # gaming desk
    for sz in (-0.7, 0.7):
        box(None, -5.6, F + 0.37, -1.25 + sz, 0.6, 0.74, 0.05, (0.12, 0.12, 0.14))
    box(None, -5.75, F + 1.1, -1.25, 0.08, 0.6, 1.0, (0.04, 0.04, 0.05))                  # monitor (screen live)
    box(None, -5.72, F + 0.82, -1.25, 0.15, 0.1, 0.15, (0.1, 0.1, 0.1))
    box(None, -5.45, F + 0.78, -1.25, 0.25, 0.02, 0.6, (0.15, 0.15, 0.17))                # keyboard
    box(None, -5.45, F + 0.78, -0.7, 0.12, 0.03, 0.08, (0.15, 0.15, 0.17))                # mouse
    box(None, -5.6, F + 0.3, -2.3, 0.45, 0.6, 0.25, (0.06, 0.06, 0.07))                   # PC tower
    box(None, -5.37, F + 0.3, -2.3, 0.02, 0.5, 0.2, RED, emit=1.0)                         # RGB
    box(None, -5.75, F + 0.85, -0.45, 0.15, 0.15, 0.2, (0.05, 0.05, 0.06))                 # headphones
    box(None, -4.85, F + 0.45, -1.25, 0.55, 0.08, 0.55, (0.1, 0.1, 0.12))                  # gaming chair
    box(None, -4.6, F + 0.95, -1.25, 0.08, 0.9, 0.55, (0.1, 0.1, 0.12))
    box(None, -4.6, F + 1.2, -1.25, 0.09, 0.25, 0.4, RED)
    box(None, -4.85, F + 0.22, -1.25, 0.06, 0.44, 0.06, (0.3, 0.3, 0.3))

    # ---------------- BATHROOM
    box(None, 0.4, F + 1.2, -4.4, 2.3, 2.4, 0.04, (0.70, 0.84, 0.92))                     # tiles on wall
    box(None, 1.05, F + 1.0, -3.6, 0.03, 2.0, 1.3, (0.75, 0.88, 0.95))                    # glass panel
    box(None, 0.2, F + 2.1, -4.35, 0.1, 0.1, 0.2, (0.75, 0.75, 0.78))                     # shower head
    mesh(None, "cyl", at(-0.45, F + 1.7, -4.3) @ Rx(D(90)) @ S(0.35, 0.6, 0.35), (0.95, 0.95, 0.95))  # geyser
    box(None, -0.45, F + 0.22, -1.6, 0.4, 0.44, 0.55, (0.97, 0.97, 0.97))                 # toilet
    box(None, -0.55, F + 0.6, -1.6, 0.18, 0.4, 0.5, (0.97, 0.97, 0.97))
    box(None, 1.35, F + 0.8, -1.0, 0.4, 0.15, 0.5, (0.97, 0.97, 0.97))                    # basin
    box(None, 1.52, F + 1.5, -1.0, 0.03, 0.6, 0.5, (0.75, 0.85, 0.9))                      # mirror
    mesh(None, "cyl", at(0.9, F, -2.6) @ S(0.4, 0.38, 0.4), (0.2, 0.45, 0.85))             # bucket
    mesh(None, "cyl", at(0.9, F + 0.38, -2.4) @ S(0.15, 0.12, 0.15), (0.9, 0.3, 0.2))       # mug
    box(None, 1.2, F + 0.45, -3.9, 0.6, 0.9, 0.6, (0.95, 0.95, 0.96))                     # washing machine
    mesh(None, "cyl", at(1.2, F + 0.5, -3.59) @ Rx(D(90)) @ S(0.4, 0.02, 0.4), (0.4, 0.5, 0.6))

    # ---------------- BEDROOM 2 (guest)
    box(None, 5.2, F + 0.25, -3.3, 1.1, 0.5, 2.0, (0.45, 0.32, 0.22))
    box(None, 5.2, F + 0.55, -3.3, 1.0, 0.12, 1.9, (0.95, 0.95, 0.95))
    box(None, 5.2, F + 0.63, -3.0, 1.0, 0.05, 1.2, (0.2, 0.45, 0.6))
    box(None, 5.2, F + 0.66, -4.05, 0.7, 0.12, 0.35, (0.96, 0.96, 0.98))
    box(None, 2.3, F + 1.0, -4.1, 1.2, 2.0, 0.6, (0.6, 0.45, 0.3))                         # cupboard
    box(None, 4.4, F + 0.74, -0.4, 1.2, 0.05, 0.5, (0.55, 0.4, 0.25))                      # study table
    box(None, 4.4, F + 0.37, -0.4, 1.1, 0.74, 0.04, (0.45, 0.32, 0.2))
    box(None, 4.4, F + 0.45, -0.95, 0.45, 0.06, 0.45, (0.3, 0.3, 0.32))
    box(None, 4.6, F + 0.79, -0.4, 0.35, 0.04, 0.25, (0.2, 0.2, 0.22))                     # laptop
    mesh(None, "cyl", at(5.6, F, -0.6) @ S(0.35, 0.35, 0.35), (0.7, 0.4, 0.25))
    mesh(None, "ico", at(5.6, F + 0.7, -0.6) @ S(0.55), (0.25, 0.55, 0.28))

    # night lights inside
    B.lights.append(((W(-3.0, 2.0)[0], F + 2.5, W(-3.0, 2.0)[1]), (1.0, 0.85, 0.6)))
    B.lights.append(((W(3.0, 2.0)[0], F + 2.5, W(3.0, 2.0)[1]), (1.0, 0.9, 0.75)))
    B.lights.append(((W(-3.6, -3.0)[0], F + 1.4, W(-3.6, -3.0)[1]), (1.0, 0.7, 0.45)))
    B.lights.append(((W(DOOR_X, HD + 0.6)[0], F + 2.4, W(DOOR_X, HD + 0.6)[1]), RED))
    B.labels.append(("SKYNET'S HOUSE", (C[0], TERRACE_Y + 2.2, C[1])))
    B.blocked.append((C[0], C[1], 8.0))
    return {"shell_full": full.items, "shell_low": low.items}


def devices(out, t, state):
    """Live parts: TV and monitor screens, ceiling fans, router lights, shower water, stove flame.
    state: dict with tv ('off' / 'tv' / 'ps5'), pc (bool), shower (bool), cooking (bool)."""
    F = FLOOR_Y

    def add(mesh, m, col, emit=0.0):
        out[mesh].append((m, (col[0], col[1], col[2], emit)))

    def at(lx, y, lz):
        x, z = W(lx, lz)
        return T(x, y, z)
    tv = state.get("tv", "off")
    if tv == "off":
        add("cube", at(-4.0, F + 1.25, 0.17) @ S(2.3, 1.25, 0.01), (0.03, 0.03, 0.04))
    else:
        base = (0.15, 0.25, 0.55) if tv == "tv" else (0.05, 0.05, 0.1)
        add("cube", at(-4.0, F + 1.25, 0.17) @ S(2.3, 1.25, 0.01), base, 1.0)
        if tv == "tv":                                     # a show: moving coloured shapes
            for i in range(3):
                ph = t * (0.3 + i * 0.17) + i * 2.0
                add("cube", at(-4.0 + math.sin(ph) * 0.8, F + 1.2 + math.cos(ph * 1.3) * 0.35, 0.18) @ S(0.5, 0.4, 0.01),
                    ((0.9, 0.6, 0.3), (0.3, 0.8, 0.5), (0.9, 0.9, 0.95))[i], 1.0)
        else:                                              # a racing game: road, car, speed lines
            add("cube", at(-4.0, F + 0.92, 0.18) @ S(2.3, 0.5, 0.01), (0.2, 0.2, 0.25), 1.0)
            add("cube", at(-4.0, F + 1.55, 0.18) @ S(2.3, 0.6, 0.01), (0.9, 0.45, 0.2), 1.0)
            for i in range(5):
                y = F + 0.75 + ((t * 1.6 + i * 0.2) % 1.0) * 0.4
                add("cube", at(-4.0, y, 0.185) @ S(0.06, 0.12, 0.01), (1, 1, 0.8), 1.0)
            add("cube", at(-4.0 + math.sin(t * 2.3) * 0.35, F + 0.85, 0.19) @ S(0.3, 0.16, 0.01), (0.9, 0.08, 0.15), 1.0)
        add("cube", at(-2.55, F + 0.95, 0.54) @ S(0.1, 0.02, 0.01), (0.3, 0.5, 1.0), 1.0)            # PS5 light
    if state.get("pc"):
        add("cube", at(-5.7, F + 1.1, -1.25) @ S(0.01, 0.52, 0.92), (0.08, 0.12, 0.2), 1.0)
        for i in range(6):
            w = 0.3 + ((i * 37 + int(t * 3)) % 5) * 0.1
            add("cube", at(-5.69, F + 1.3 - i * 0.075, -1.55 + w / 2) @ S(0.01, 0.03, w), (0.4, 0.9, 0.6), 1.0)
    else:
        add("cube", at(-5.7, F + 1.1, -1.25) @ S(0.01, 0.52, 0.92), (0.02, 0.02, 0.03))
    # router + PC RGB blink
    if int(t * 2) % 2 == 0:
        add("cube", at(-4.85, F + 0.57, 0.5) @ S(0.03, 0.02, 0.01), (0.2, 1.0, 0.3), 1.0)
    # ceiling fans (hidden in the doll's-house view, where there is no ceiling)
    for lx, lz in (((-3.2, 2.2), (-3.4, -2.2), (3.0, 2.2)) if state.get("fans", True) else ()):
        add("cyl", at(lx, F + 2.65, lz) @ S(0.05, 0.25, 0.05), (0.3, 0.3, 0.3))
        add("cyl", at(lx, F + 2.6, lz) @ S(0.25, 0.08, 0.25), (0.9, 0.9, 0.9))
        for k in range(3):
            add("cube", at(lx, F + 2.62, lz) @ Ry(t * 9 + k * 2.094) @ T(0.45, 0, 0) @ S(0.8, 0.02, 0.15), (0.92, 0.92, 0.9))
    if state.get("shower"):
        for i in range(10):
            ph = (t * 2 + i * 0.13) % 1.0
            add("cube", at(0.2 + math.sin(i * 7) * 0.2, F + 2.0 - ph * 2.0, -4.2 + math.cos(i * 5) * 0.2) @ S(0.02, 0.12, 0.02),
                (0.7, 0.85, 1.0))
    if state.get("cooking"):
        add("cone", at(5.65, F + 1.0, 2.85) @ S(0.25, 0.12 + 0.04 * abs(math.sin(t * 9)), 0.25), (1.0, 0.5, 0.1), 1.0)
        for i in range(3):
            ph = (t * 0.6 + i / 3) % 1.0
            add("ico", at(5.6, F + 1.4 + ph * 0.8, 2.3) @ S(0.12 + ph * 0.2), (0.95, 0.95, 0.95))
