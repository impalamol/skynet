"""village.py - Sahyadri Wadi: Skynet's 3D low-poly village, with villagers who think for themselves.

Drawn by gfx3d.py (GPU, moderngl) into the centre stage / full view when VIEW = FULL CHARACTER.
Falls back to the 2D world (world.py) if moderngl or OpenGL 3.3 is missing.

The village: Skynet's dark modern house (Sheru, Minu, his red car), Bhau's chai tapri, a white temple,
the old banyan tree with its stone katta, a well, a pond, Raju's fields with cows and a scarecrow,
Vikram's kirana shop and five more houses, lamps that light up at night, the real sun and moon.

The villagers (fully gemma-driven): Ganga Aaji, Raju, Bhau, Meera, Chintu and Vikram. Each has a
personality, feelings (joy, sadness, anger, fear, love, surprise), needs, memories, relationships
with each other, with Skynet and with Amol, and a daily rhythm. Every few seconds one of them asks gemma
(the same local Ollama model Skynet uses) what to do and say next, or two who meet hold a conversation.
Amol can talk to them ("Raju, how are the crops?"), and Skynet can walk over and talk ([DO: talk:raju]).
"""
import heapq
import json
import math
import os
import queue
import random
import re
import threading
import time
import urllib.error
import urllib.request

import numpy as np
import pygame

import gfx3d as G
import skyhouse as H
from gfx3d import T, S, Rx, Ry, Rz
import world as world2d

HERE = os.path.dirname(os.path.abspath(__file__))
SAVE = os.path.join(HERE, "village.json")
VILLAGE = "Sahyadri Wadi"
D = math.radians

# ---------------------------------------------------------------- the map
POND = (-14.0, 9.0, 5.0)                        # centre x, z, radius
FIELDS = (11.0, 21.0, 8.0, 15.0)                # x0, x1, z0, z1
PLACES = {
    "square": (0.0, 0.5), "banyan": (-1.6, 5.2), "tapri": (5.0, 2.9), "tapri_bench": (7.6, 3.6),
    "temple": (0.0, -13.6), "well": (-4.5, -3.6), "pond": (-9.0, 6.4), "fields": (13.5, 9.6),
    "shop": (-9.0, -4.0), "home_skynet": H.DOOR_OUT, "home_ganga": (-17.0, -3.8), "home_raju": (22.0, 1.6),
    "home_meera": (-6.0, 11.8), "home_bhau": (8.5, 7.0), "home_vikram": (5.2, -12.0), "car": (26.6, -7.5),
}
PLACES.update({"sky_hall": H.SPOTS["sofa2"][0], "sky_kitchen": H.SPOTS["stove"][0], "sky_dining": H.SPOTS["dining"][0]})
PLACE_LABEL = {"sky_hall": "the hall of Skynet's house", "sky_kitchen": "Skynet's kitchen", "sky_dining": "Skynet's dining table","square": "the square", "banyan": "the banyan katta", "tapri": "Bhau's chai tapri",
               "tapri_bench": "the tapri bench", "temple": "the temple", "well": "the well", "pond": "the pond",
               "fields": "Raju's fields", "shop": "Vikram's kirana shop", "home_skynet": "Skynet's house",
               "home_ganga": "Ganga Aaji's house", "home_raju": "Raju's house", "home_meera": "Meera's house",
               "home_bhau": "Bhau's house", "home_vikram": "Vikram's house"}
NODES = {
    "c": (0, 0), "e1": (6, 0), "e2": (12, 0), "e3": (16, 0), "e4": (22, 0), "e5": (28, 0),
    "w1": (-5, 0), "w2": (-9, 0), "w3": (-12, 0), "w4": (-17, 0), "w5": (-26, 0),
    "n1": (0, -6), "n2": (0, -12), "s1": (0, 5), "s2": (0, 11), "s3": (0, 18),
    "f1": (12.5, 6.5), "p1": (-11, 3.5), "m1": (-4, 11.6), "b1": (8.5, 3.5),
}
EDGES = [("c", "e1"), ("e1", "e2"), ("e2", "e3"), ("e3", "e4"), ("e4", "e5"), ("c", "w1"), ("w1", "w2"),
         ("w2", "w3"), ("w3", "w4"), ("w4", "w5"), ("c", "n1"), ("n1", "n2"), ("c", "s1"), ("s1", "s2"),
         ("s2", "s3"), ("e2", "f1"), ("w3", "p1"), ("s2", "m1"), ("e1", "b1")]
LINKS = {"square": "c", "banyan": "s1", "tapri": "e1", "tapri_bench": "b1", "temple": "n2", "well": "w1",
         "pond": "p1", "fields": "f1", "shop": "w2", "home_skynet": "e3", "home_ganga": "w4", "home_raju": "e4",
         "home_meera": "m1", "home_bhau": "b1", "home_vikram": "n2", "car": "e5"}
NODES.update(H.NODES)
EDGES += H.EDGES
LAMPS = [(3, -1.6), (-3, 1.6), (10, -1.6), (-10, 1.6), (1.6, -8), (1.6, 8.5), (19, 1.6), (-19, 1.6)]
CAR_LOOP = [(26.6, -1.0), (28, -1.0), (28, 1.2), (-24, 1.2), (-24, -1.0), (24, -1.0), (26.6, -1.0)]


def height(x, z):
    """Terrain height: a flat village bowl, hills around it, the pond dip."""
    r = math.hypot(x, z)
    h = 0.06 * math.sin(x * 0.35) * math.cos(z * 0.3)
    if r > 30:
        k = (r - 30) / 14.0
        h += (k * k) * 5.5 + 1.4 * k * (math.sin(x * 0.21 + 1.3) + math.cos(z * 0.17))
    dp = math.hypot(x - POND[0], z - POND[1])
    if dp < POND[2] + 1.2:
        q = max(0.0, 1 - (dp / (POND[2] + 1.2)) ** 2)
        h -= 0.9 * q
    return h


def _seg_dist(p, a, b):
    ax, az = a
    bx, bz = b
    px, pz = p
    dx, dz = bx - ax, bz - az
    L = dx * dx + dz * dz
    t = 0 if L == 0 else max(0, min(1, ((px - ax) * dx + (pz - az) * dz) / L))
    return math.hypot(px - ax - t * dx, pz - az - t * dz)


def path_segments():
    segs = [(NODES[a], NODES[b], 1.7 if a in ("c", "e1", "e2", "e3", "e4", "w1", "w2", "w3", "w4") and
             b in ("e1", "e2", "e3", "e4", "e5", "w1", "w2", "w3", "w4", "w5") else 1.2) for a, b in EDGES]
    for place, node in LINKS.items():
        if place not in ("car",):
            segs.append((NODES[node], PLACES[place], 1.0))
    return segs


def build_terrain():
    """Flat-shaded terrain mesh with vertex colours (grass, paths, soil, sand, hills)."""
    segs = path_segments()
    step, ext = 1.0, 62
    n = int(2 * ext / step)
    rnd = random.Random(3)

    def col(x, z, y):
        r = math.hypot(x, z)
        g = 0.5 + 0.5 * math.sin(x * 0.7 + rnd.random() * 0.4) * math.cos(z * 0.6)
        c = np.array([0.40 + 0.05 * g, 0.58 + 0.07 * g, 0.30 + 0.03 * g])
        if r > 30:
            k = min(1.0, (r - 30) / 18)
            c = c * (1 - k) + np.array([0.30, 0.50, 0.30]) * k
            if y > 6:
                c = c * 0.7 + np.array([0.55, 0.55, 0.5]) * 0.3
        if FIELDS[0] - 0.4 < x < FIELDS[1] + 0.4 and FIELDS[2] - 0.4 < z < FIELDS[3] + 0.4:
            c = np.array([0.52, 0.38, 0.24]) if int((z - FIELDS[2]) / 0.9) % 2 == 0 else np.array([0.46, 0.33, 0.21])
        dp = math.hypot(x - POND[0], z - POND[1])
        if dp < POND[2] + 1.0:
            c = np.array([0.80, 0.72, 0.52]) if dp > POND[2] - 0.6 else np.array([0.45, 0.42, 0.32])
        for a, b, w in segs:
            if _seg_dist((x, z), a, b) < w * 0.6:
                c = np.array([0.74, 0.60, 0.42])
                break
        if math.hypot(x, z - 0.5) < 3.2:
            c = np.array([0.72, 0.62, 0.48])
        return c

    out = []
    for i in range(n):
        for j in range(n):
            x0, z0 = -ext + i * step, -ext + j * step
            if (abs(x0) > 38 or abs(z0) > 38) and (i % 2 or j % 2):
                continue                                   # far away: coarser quads
            st = step * (2 if (abs(x0) > 38 or abs(z0) > 38) else 1)
            x1, z1 = x0 + st, z0 + st
            ps = [(x0, z0), (x1, z0), (x1, z1), (x0, z1)]
            P = [np.array([x, height(x, z), z], "f4") for x, z in ps]
            for tri in ((0, 2, 1), (0, 3, 2)):
                a, b, c = P[tri[0]], P[tri[1]], P[tri[2]]
                nrm = np.cross(b - a, c - a)
                nrm = nrm / max(1e-6, np.linalg.norm(nrm))
                if nrm[1] < 0:
                    nrm = -nrm
                cx, cz = (a[0] + b[0] + c[0]) / 3, (a[2] + b[2] + c[2]) / 3
                cc = col(cx, cz, (a[1] + b[1] + c[1]) / 3)
                for p in (a, b, c):
                    out.append([*p, *nrm, *cc])
    return np.array(out, "f4")


# ---------------------------------------------------------------- scenery builder
class Builder:
    def __init__(self):
        self.items = {k: [] for k in G.MESHES}
        self.labels = []                      # (text, (x, y, z))
        self.lights = []                      # night point lights (pos, colour)
        self.blocked = []                     # (x, z, radius) for scattering

    def add(self, mesh, m, col, emit=0.0):
        self.items[mesh].append((m, (col[0], col[1], col[2], emit)))

    def box(self, x, y, z, sx, sy, sz, col, rot=0.0, emit=0.0, base=None):
        y0 = height(x, z) if base is None else base
        self.add("cube", T(x, y0 + y, z) @ Ry(rot) @ S(sx, sy, sz), col, emit)

    def house(self, x, z, rot, w, d, h, wall, roof, door=(0.45, 0.28, 0.16), flat=False, label=None, extra=None):
        y0 = height(x, z)
        R = T(x, y0, z) @ Ry(rot)
        self.add("cube", R @ T(0, 0.15, 0) @ S(w + 0.4, 0.3, d + 0.4), (0.62, 0.60, 0.56))        # plinth
        self.add("cube", R @ T(0, 0.3 + h / 2, 0) @ S(w, h, d), wall)
        if flat:
            self.add("cube", R @ T(0, 0.3 + h + 0.12, 0) @ S(w + 0.2, 0.24, d + 0.2), roof)
            for sx in (-1, 1):
                self.add("cube", R @ T(sx * (w / 2 + 0.05), 0.3 + h + 0.38, 0) @ S(0.12, 0.3, d + 0.2), roof)
            for sz in (-1, 1):
                self.add("cube", R @ T(0, 0.3 + h + 0.38, sz * (d / 2 + 0.05)) @ S(w + 0.2, 0.3, 0.12), roof)
        else:
            self.add("prism", R @ T(0, 0.3 + h, 0) @ S(w + 0.5, h * 0.55, d + 0.6), roof)
            self.add("cube", R @ T(w * 0.25, 0.3 + h + h * 0.3, -d * 0.15) @ S(0.3, 0.7, 0.3), (0.55, 0.45, 0.4))
        self.add("cube", R @ T(0, 0.3 + 0.75, d / 2 + 0.02) @ S(0.8, 1.5, 0.06), door)
        self.add("cube", R @ T(0, 0.3 + 1.55, d / 2 + 0.05) @ S(1.1, 0.12, 0.12), (0.9, 0.85, 0.75))
        for sx in (-1, 1):
            self.add("cube", R @ T(sx * w * 0.3, 0.3 + h * 0.58, d / 2 + 0.02) @ S(0.7, 0.6, 0.06), (1, 0.8, 0.45), 2.0)
            self.add("cube", R @ T(sx * w * 0.3, 0.3 + h * 0.58 - 0.36, d / 2 + 0.08) @ S(0.85, 0.08, 0.14), (0.9, 0.88, 0.8))
            self.add("cube", R @ T(w / 2 + 0.02, 0.3 + h * 0.58, sx * d * 0.25) @ S(0.06, 0.6, 0.6), (1, 0.8, 0.45), 2.0)
        self.add("cube", R @ T(0, 0.12, d / 2 + 0.5) @ S(1.2, 0.24, 0.6), (0.66, 0.64, 0.6))      # step
        for sx in (-1, 1):                                                                    # flower pots
            self.add("cyl", R @ T(sx * 0.95, 0.3, d / 2 + 0.35) @ S(0.3, 0.3, 0.3), (0.72, 0.36, 0.22))
            self.add("ico", R @ T(sx * 0.95, 0.7, d / 2 + 0.35) @ S(0.4), (0.3, 0.6, 0.3))
            self.add("ico", R @ T(sx * 0.95 + 0.08, 0.85, d / 2 + 0.38) @ S(0.14), (0.95, 0.35, 0.45))
        self.blocked.append((x, z, max(w, d) * 0.75 + 1.0))
        if label:
            self.labels.append((label, (x, y0 + h + 1.8, z)))
        return R

    def tree(self, x, z, kind=0, s=1.0, rnd=None):
        rnd = rnd or random
        y0 = height(x, z)
        trunk = (0.46, 0.32, 0.2)
        if kind == 0:                                    # round toon tree
            self.add("cyl", T(x, y0, z) @ S(0.32 * s, 1.6 * s, 0.32 * s), trunk)
            g = (0.30 + rnd.random() * 0.1, 0.56 + rnd.random() * 0.12, 0.26)
            self.add("ico", T(x, y0 + 2.2 * s, z) @ S(2.0 * s), g)
            self.add("ico", T(x + 0.5 * s, y0 + 2.7 * s, z - 0.3 * s) @ S(1.3 * s), tuple(min(1, c * 1.12) for c in g))
            self.add("ico", T(x - 0.55 * s, y0 + 1.9 * s, z + 0.4 * s) @ S(1.2 * s), tuple(c * 0.92 for c in g))
        elif kind == 1:                                  # pine
            self.add("cyl", T(x, y0, z) @ S(0.25 * s, 1.0 * s, 0.25 * s), trunk)
            g = (0.20, 0.45 + rnd.random() * 0.08, 0.28)
            for i, (yy, rr) in enumerate(((0.8, 2.0), (1.7, 1.6), (2.5, 1.1))):
                self.add("cone", T(x, y0 + yy * s, z) @ S(rr * s, 1.5 * s, rr * s), tuple(c * (1 + i * 0.06) for c in g))
        else:                                            # palm / coconut tree
            for i in range(6):
                self.add("cyl", T(x + i * 0.08 * s, y0 + i * 0.6 * s, z) @ Rz(D(-6)) @ S(0.28 * s, 0.62 * s, 0.28 * s), (0.55, 0.42, 0.28))
            top = (x + 0.5 * s, y0 + 3.6 * s, z)
            for a in range(6):
                ang = a * math.pi / 3
                self.add("cube", T(*top) @ Ry(ang) @ Rz(D(-25)) @ T(0.9 * s, 0, 0) @ S(1.8 * s, 0.06, 0.45 * s), (0.30, 0.58, 0.28))
            self.add("ico", T(top[0], top[1] - 0.2, top[2]) @ S(0.45 * s), (0.45, 0.35, 0.2))
        self.blocked.append((x, z, 1.2 * s))


def build_village():
    B = Builder()
    rnd = random.Random(11)
    # Skynet's house: furnished inside, with a terrace (skyhouse.py)
    B.groups = H.build(B, height)
    B.add("cube", T(26.6, height(26.6, -8.2) + 0.05, -8.2) @ S(3.0, 0.1, 5.0), (0.4, 0.4, 0.42))   # car pad
    # doghouse + Minu's porch mat
    dx, dz = 11.6, -4.6
    B.box(dx, 0.5, dz, 1.1, 1.0, 1.2, (0.62, 0.38, 0.22))
    B.add("prism", T(dx, height(dx, dz) + 1.0, dz) @ Ry(D(90)) @ S(1.5, 0.6, 1.4), (0.6, 0.12, 0.15))
    B.box(dx, 0.35, dz + 0.61, 0.5, 0.6, 0.03, (0.12, 0.08, 0.06))
    B.add("cyl", T(dx + 1.0, height(dx, dz), dz + 0.7) @ S(0.35, 0.1, 0.35), (0.3, 0.45, 0.8))
    # houses
    B.house(-17, -6.5, 0, 4.4, 4.0, 2.7, (0.93, 0.86, 0.72), (0.72, 0.30, 0.20), label="GANGA AAJI")
    B.box(-14.4, 0.35, -3.4, 0.7, 0.7, 0.7, (0.85, 0.75, 0.6))                                   # tulsi vrindavan
    B.add("ico", T(-14.4, height(-14.4, -3.4) + 0.95, -3.4) @ S(0.55), (0.3, 0.55, 0.25))
    B.house(22, 4.0, math.pi, 4.2, 3.8, 2.5, (0.88, 0.80, 0.62), (0.62, 0.48, 0.25), label="RAJU")
    B.house(-6, 14.6, math.pi, 4.2, 3.8, 2.6, (0.62, 0.80, 0.82), (0.70, 0.28, 0.22), label="MEERA & CHINTU")
    B.house(8.5, 9.6, math.pi, 3.8, 3.6, 2.5, (0.95, 0.80, 0.55), (0.55, 0.30, 0.2), label="BHAU")
    B.house(8.0, -12.0, -math.pi / 2, 4.0, 4.0, 2.8, (0.80, 0.84, 0.92), (0.30, 0.36, 0.5), flat=True, label="VIKRAM")
    B.add("disc", T(8.4, height(8, -12) + 3.75, -11.0) @ Rx(D(60)) @ S(0.7), (0.85, 0.85, 0.88))  # dish
    # Vikram's kirana shop
    R = B.house(-9.0, -7.0, 0, 4.6, 3.6, 2.6, (0.95, 0.90, 0.60), (0.20, 0.50, 0.32), flat=True, label="KIRANA STORE")
    for i in range(6):
        B.add("cube", R @ T(-1.9 + i * 0.76, 2.5, 2.35) @ Rx(D(25)) @ S(0.76, 0.06, 1.0),
              (0.9, 0.2, 0.2) if i % 2 == 0 else (0.96, 0.94, 0.9))
    for i, c in enumerate(((0.95, 0.5, 0.1), (0.3, 0.7, 0.25), (0.85, 0.15, 0.15), (0.95, 0.85, 0.2))):
        B.add("cube", R @ T(-1.5 + i * 1.0, 0.55, 2.3) @ S(0.8, 0.5, 0.6), (0.6, 0.45, 0.3))
        for k in range(3):
            B.add("ico", R @ T(-1.7 + i * 1.0 + k * 0.2, 0.88, 2.3 + (k % 2) * 0.12) @ S(0.22), c)
    # chai tapri
    tx, tz = 5.0, 5.2
    R = T(tx, height(tx, tz), tz)
    B.add("cube", R @ T(0, 1.1, 0) @ S(2.6, 2.2, 2.2), (0.66, 0.46, 0.30))
    B.add("cube", R @ T(0, 2.35, 0.3) @ Rx(D(-12)) @ S(3.2, 0.08, 3.2), (0.42, 0.52, 0.62))
    B.add("cube", R @ T(0, 0.55, -1.25) @ S(2.6, 1.1, 0.5), (0.55, 0.36, 0.22))                 # counter
    B.add("cube", R @ T(0, 1.13, -1.25) @ S(2.7, 0.06, 0.6), (0.85, 0.8, 0.7))
    B.add("cube", R @ T(-0.7, 1.25, -1.2) @ S(0.5, 0.2, 0.4), (0.25, 0.25, 0.28))                # stove
    B.add("cone", R @ T(-0.7, 1.35, -1.2) @ S(0.25, 0.3, 0.25), (1.0, 0.55, 0.1), 1.0)
    B.add("cyl", R @ T(-0.7, 1.4, -1.2) @ S(0.28, 0.34, 0.28), (0.75, 0.75, 0.78))               # kettle
    for i in range(4):
        B.add("cyl", R @ T(0.1 + i * 0.22, 1.16, -1.3) @ S(0.09, 0.14, 0.09), (0.9, 0.85, 0.7))
    B.add("cube", R @ T(0, 2.75, -1.5) @ S(2.2, 0.5, 0.06), (0.95, 0.55, 0.1))                   # sign board
    B.lights.append(((tx - 0.7, height(tx, tz) + 1.8, tz - 1.6), (1.0, 0.6, 0.25)))
    B.labels.append(("BHAU'S CHAI", (tx, height(tx, tz) + 3.6, tz)))
    B.blocked.append((tx, tz, 2.4))
    bx, bz = 7.6, 4.4                                                                         # bench
    B.box(bx, 0.45, bz, 2.0, 0.1, 0.5, (0.55, 0.36, 0.2))
    for sx in (-0.8, 0.8):
        B.box(bx + sx, 0.22, bz, 0.12, 0.45, 0.45, (0.45, 0.3, 0.18))
    # temple
    tx, tz = 0.0, -17.0
    y0 = height(tx, tz)
    R = T(tx, y0, tz)
    B.add("cube", R @ T(0, 0.3, 0) @ S(6, 0.6, 6), (0.82, 0.80, 0.76))
    B.add("cube", R @ T(0, 0.15, 3.4) @ S(3, 0.3, 1), (0.8, 0.78, 0.74))
    B.add("cube", R @ T(0, 0.6 + 1.4, 0) @ S(3.0, 2.8, 3.0), (0.97, 0.95, 0.92))
    for i, (yy, ss) in enumerate(((3.6, 2.6), (4.4, 2.0), (5.1, 1.4))):
        B.add("cube", R @ T(0, yy, 0) @ S(ss, 0.8, ss), (0.97, 0.93, 0.85) if i % 2 == 0 else (0.98, 0.7, 0.35))
    B.add("cone", R @ T(0, 5.5, 0) @ S(1.2, 1.4, 1.2), (0.98, 0.95, 0.9))
    B.add("ico", R @ T(0, 7.05, 0) @ S(0.35), (0.95, 0.75, 0.2))
    B.add("cyl", R @ T(1.1, 5.4, 0) @ S(0.04, 2.6, 0.04), (0.5, 0.4, 0.3))
    B.add("prism", R @ T(1.45, 7.6, 0) @ Rz(D(-90)) @ S(0.5, 0.7, 0.04), (1.0, 0.45, 0.05))
    B.add("cube", R @ T(0, 0.6 + 0.9, 1.52) @ S(1.0, 1.8, 0.06), (0.3, 0.18, 0.1))
    B.add("ico", R @ T(0, 0.75, 2.0) @ S(0.16), (1.0, 0.7, 0.2), 1.0)                            # diya
    B.lights.append(((0, y0 + 1.2, tz + 2.3), (1.0, 0.65, 0.25)))
    B.labels.append(("TEMPLE", (tx, y0 + 8.4, tz)))
    B.blocked.append((tx, tz, 4.5))
    # banyan + katta
    bx, bz = -4.0, 5.0
    y0 = height(bx, bz)
    B.add("cyl", T(bx, y0, bz) @ S(2.4 * 2, 0.55, 2.4 * 2), (0.74, 0.72, 0.68))
    B.add("cyl", T(bx, y0, bz) @ S(1.5, 3.6, 1.5), (0.45, 0.33, 0.22))
    for a in range(5):
        ang = a * 1.26
        B.add("cyl", T(bx + math.cos(ang) * 0.5, y0 + 2.4, bz + math.sin(ang) * 0.5) @ Rz(math.cos(ang) * 0.7) @ Rx(math.sin(ang) * 0.7) @ S(0.35, 2.0, 0.35), (0.45, 0.33, 0.22))
    for (ox, oy, oz, sc) in ((0, 5.0, 0, 5.2), (2.0, 4.6, 1.0, 3.6), (-2.2, 4.5, -0.6, 3.8), (0.6, 4.4, -2.2, 3.4),
                             (-0.8, 4.3, 2.3, 3.4), (0.3, 6.0, 0.2, 3.2)):
        B.add("ico", T(bx + ox, y0 + oy, bz + oz) @ S(sc, sc * 0.72, sc), (0.22, 0.46 + rnd.random() * 0.06, 0.22))
    for a in range(7):
        ang = a * 0.9
        B.add("cyl", T(bx + math.cos(ang) * 3.1, y0, bz + math.sin(ang) * 3.1) @ S(0.07, 3.6, 0.07), (0.5, 0.38, 0.25))
    B.labels.append(("BANYAN KATTA", (bx, y0 + 8.0, bz)))
    B.blocked.append((bx, bz, 3.4))
    # well
    wx, wz = -4.5, -5.0
    y0 = height(wx, wz)
    B.add("cyl", T(wx, y0, wz) @ S(1.6, 0.8, 1.6), (0.6, 0.58, 0.55))
    B.add("disc", T(wx, y0 + 0.62, wz) @ S(1.25), (0.08, 0.16, 0.22))
    for sx in (-0.75, 0.75):
        B.add("cube", T(wx + sx, y0 + 1.3, wz) @ S(0.1, 1.6, 0.1), (0.42, 0.3, 0.2))
    B.add("cube", T(wx, y0 + 2.05, wz) @ S(1.7, 0.08, 0.08), (0.42, 0.3, 0.2))
    B.add("prism", T(wx, y0 + 2.1, wz) @ S(2.0, 0.6, 1.4), (0.66, 0.3, 0.2))
    B.add("cyl", T(wx, y0 + 1.2, wz) @ S(0.25, 0.3, 0.25), (0.5, 0.35, 0.2))
    B.labels.append(("WELL", (wx, y0 + 3.0, wz)))
    B.blocked.append((wx, wz, 1.4))
    # pond: stones, lily pads, reeds
    for a in range(26):
        ang = a / 26 * 2 * math.pi
        r = POND[2] + 0.6 + rnd.random() * 0.4
        px, pz = POND[0] + math.cos(ang) * r, POND[1] + math.sin(ang) * r
        B.add("ico", T(px, height(px, pz) + 0.05, pz) @ S(0.5 + rnd.random() * 0.5, 0.35, 0.5 + rnd.random() * 0.4), (0.62, 0.62, 0.6))
    for i in range(9):
        ang = rnd.random() * 6.28
        r = rnd.random() * (POND[2] - 1.2)
        B.add("disc", T(POND[0] + math.cos(ang) * r, -0.12, POND[1] + math.sin(ang) * r) @ S(0.7), (0.25, 0.6, 0.3))
        if i % 3 == 0:
            B.add("ico", T(POND[0] + math.cos(ang) * r + 0.1, -0.02, POND[1] + math.sin(ang) * r) @ S(0.2), (0.98, 0.6, 0.75))
    for i in range(18):
        ang = rnd.random() * 6.28
        px, pz = POND[0] + math.cos(ang) * (POND[2] - 0.3), POND[1] + math.sin(ang) * (POND[2] - 0.3)
        B.add("cone", T(px, height(px, pz), pz) @ S(0.12, 1.1 + rnd.random() * 0.5, 0.12), (0.35, 0.55, 0.25))
    B.labels.append(("POND", (POND[0], 1.6, POND[1])))
    B.blocked.append((POND[0], POND[1], POND[2] + 1.4))
    # fields: crops, fence, scarecrow, haystacks, cart
    for i in range(11):
        for j in range(8):
            x = FIELDS[0] + 0.5 + i * 0.9
            z = FIELDS[2] + 0.45 + j * 0.9
            wheat = i >= 6
            B.add("cone", T(x, height(x, z), z) @ S(0.42, 0.75 + rnd.random() * 0.2, 0.42),
                  (0.86, 0.74, 0.30) if wheat else (0.30, 0.62 + rnd.random() * 0.08, 0.24))
    x0, x1, z0, z1 = FIELDS
    for x in np.arange(x0 - 0.5, x1 + 0.6, 1.5):
        for z in (z0 - 0.5, z1 + 0.5):
            B.box(x, 0.45, z, 0.1, 0.9, 0.1, (0.55, 0.4, 0.25))
    for z in np.arange(z0 - 0.5, z1 + 0.6, 1.5):
        B.box(x1 + 0.5, 0.45, z, 0.1, 0.9, 0.1, (0.55, 0.4, 0.25))
    for zz in (z0 - 0.5, z1 + 0.5):
        B.box((x0 + x1) / 2, 0.6, zz, x1 - x0 + 1, 0.07, 0.07, (0.6, 0.45, 0.28))
    sx, sz = 16.0, 11.5
    B.box(sx, 1.0, sz, 0.1, 2.0, 0.1, (0.5, 0.38, 0.25))
    B.box(sx, 1.5, sz, 1.4, 0.1, 0.1, (0.5, 0.38, 0.25))
    B.box(sx, 1.4, sz, 0.55, 0.7, 0.35, (0.75, 0.25, 0.2))
    B.add("ico", T(sx, height(sx, sz) + 2.1, sz) @ S(0.45), (0.92, 0.8, 0.55))
    B.add("cone", T(sx, height(sx, sz) + 2.3, sz) @ S(0.8, 0.35, 0.8), (0.85, 0.72, 0.35))
    for hx, hz in ((24.5, 7.5), (25.6, 8.6)):
        B.add("cone", T(hx, height(hx, hz), hz) @ S(1.8, 2.0, 1.8), (0.88, 0.76, 0.38))
    cx, cz = 25.5, 4.6
    B.box(cx, 0.75, cz, 2.0, 0.15, 1.2, (0.55, 0.36, 0.2))
    for sz2 in (-0.7, 0.7):
        B.add("cyl", T(cx, height(cx, cz) + 0.55, cz + sz2) @ Rx(D(90)) @ S(1.1, 0.12, 1.1), (0.4, 0.28, 0.16))
    B.labels.append(("RAJU'S FIELDS", ((x0 + x1) / 2, 2.4, (z0 + z1) / 2)))
    B.blocked.append(((x0 + x1) / 2, (z0 + z1) / 2, 7.0))
    # lamps
    for lx, lz in LAMPS:
        y0 = height(lx, lz)
        B.add("cyl", T(lx, y0, lz) @ S(0.12, 3.0, 0.12), (0.25, 0.25, 0.28))
        B.add("cube", T(lx, y0 + 3.1, lz) @ S(0.4, 0.3, 0.4), (1.0, 0.85, 0.55), 3.0)
        B.add("prism", T(lx, y0 + 3.25, lz) @ S(0.55, 0.2, 0.55), (0.2, 0.2, 0.22))
        B.lights.append(((lx, y0 + 2.9, lz), (1.0, 0.75, 0.4)))
    # trees: a ring of forest, plus some inside the village
    def free(x, z, pad=0.0):
        if math.hypot(x, z) < 3.5:
            return False
        for a, b, w in path_segments():
            if _seg_dist((x, z), a, b) < w * 0.6 + 0.9 + pad:
                return False
        return all(math.hypot(x - bx_, z - bz_) > r_ + pad for bx_, bz_, r_ in B.blocked)
    placed = 0
    while placed < 150:
        ang = rnd.random() * 6.28
        r = 18 + rnd.random() ** 0.7 * 30
        x, z = math.cos(ang) * r, math.sin(ang) * r
        if free(x, z, 0.6):
            B.tree(x, z, kind=rnd.choice((0, 0, 1, 1, 2)) if r < 30 else rnd.choice((0, 1, 1)), s=0.8 + rnd.random() * 0.6, rnd=rnd)
            placed += 1
    for x, z, k in ((-12, -10, 2), (-21, 4, 0), (3, 12, 2), (-8, -14, 1), (12, 16, 0), (29, -12, 2)):
        if free(x, z):
            B.tree(x, z, k, 1.0, rnd)
    # bushes, rocks, flowers, grass tufts
    n = 0
    while n < 420:
        x, z = (rnd.random() * 2 - 1) * 34, (rnd.random() * 2 - 1) * 34
        if math.hypot(x, z) > 36 or not free(x, z, -0.4):
            continue
        k = rnd.random()
        y0 = height(x, z)
        if k < 0.2:
            B.add("ico", T(x, y0 + 0.25, z) @ S(0.9 + rnd.random() * 0.6, 0.7, 0.9), (0.28, 0.55, 0.26))
        elif k < 0.3:
            B.add("ico", T(x, y0 + 0.1, z) @ S(0.6 + rnd.random() * 0.6, 0.4, 0.5), (0.6, 0.6, 0.58))
        elif k < 0.55:
            c = rnd.choice(((0.98, 0.85, 0.2), (0.95, 0.4, 0.5), (0.95, 0.95, 0.95), (0.7, 0.45, 0.95), (1.0, 0.55, 0.15)))
            B.add("cyl", T(x, y0, z) @ S(0.03, 0.3, 0.03), (0.3, 0.55, 0.25))
            B.add("ico", T(x, y0 + 0.32, z) @ S(0.16), c)
        else:
            B.add("cone", T(x, y0, z) @ Ry(rnd.random()) @ S(0.25, 0.35 + rnd.random() * 0.25, 0.25), (0.36, 0.62, 0.28))
        n += 1
    # distant mountains
    for a in range(30):
        ang = a / 30 * 2 * math.pi + rnd.random() * 0.1
        r = 70 + rnd.random() * 12
        sc = 18 + rnd.random() * 14
        B.add("cone", T(math.cos(ang) * r, -1, math.sin(ang) * r) @ Ry(rnd.random()) @ S(sc * 1.6, sc, sc * 1.6),
              (0.36 + rnd.random() * 0.06, 0.50, 0.42))
    B.labels.append((VILLAGE.upper(), (0.0, 4.6, 0.5)))
    return B


# ---------------------------------------------------------------- bodies
SKYNET_LOOK = {"skin": (0.80, 0.62, 0.50), "hair": (0.12, 0.09, 0.08), "top": (0.12, 0.11, 0.13), "shirt": (0.30, 0.30, 0.33),
               "pants": (0.18, 0.20, 0.27), "shoes": (0.07, 0.06, 0.07), "glasses": "shades", "eyes": (1.0, 0.1, 0.15)}
AMOL_LOOK = {"skin": (0.70, 0.48, 0.34), "hair": (0.08, 0.06, 0.06), "top": (0.22, 0.42, 0.72), "shirt": (0.22, 0.42, 0.72),
             "pants": (0.25, 0.23, 0.22), "shoes": (0.3, 0.2, 0.12)}


def pose(name, t, k=0.0):
    """Joint angles in degrees. Arms: s = swing forward, r = raise sideways, e = elbow. Legs: h = hip forward,
    k = knee back."""
    p = dict(lean=0, side=0, twist=0, head=0, hyaw=0, ls=4, lr=6, le=10, rs=4, rr=6, re=10, lh=0, lk=0, rh=0, rk=0,
             lift=0.0, seat=None, lie=0, mouth=0.0, hold=None)
    br = math.sin(t * 2.0)
    if name == "idle":
        p.update(ls=3 + br, rs=3 + br, lift=br * 0.006)
    elif name == "talk":
        g = math.sin(t * 3.1)
        p.update(rs=30 + 12 * g, re=55 + 15 * g, ls=8, le=20, head=3 * math.sin(t * 2.3), hyaw=8 * math.sin(t * 0.9))
    elif name in ("walk", "run"):
        sp, amp = (8.5, 40) if name == "run" else (6.2, 26)
        ph = t * sp
        sw = math.sin(ph)
        p.update(lh=sw * amp, rh=-sw * amp, lk=max(0, -math.cos(ph)) * amp * 1.5, rk=max(0, math.cos(ph)) * amp * 1.5,
                 ls=-sw * amp * 0.9, rs=sw * amp * 0.9, le=20 if name == "walk" else 80, re=20 if name == "walk" else 80,
                 lean=3 if name == "walk" else 12, lift=abs(math.cos(ph)) * (0.03 if name == "walk" else 0.07),
                 twist=sw * 5)
    elif name == "wave":
        p.update(rr=150, re=25 + 28 * math.sin(t * 9), rs=10, head=-3)
    elif name == "namaste":
        bow = math.sin(min(1.0, k) * math.pi) * 18
        p.update(ls=55, le=95, lr=-22, rs=55, re=95, rr=-22, lean=bow, head=bow * 0.6)
    elif name == "pray":
        p.update(ls=55, le=95, lr=-22, rs=55, re=95, rr=-22, head=18, lean=6)
    elif name == "clap":
        g = abs(math.sin(t * 7)) * 14
        p.update(ls=60, le=70, lr=-18 + g, rs=60, re=70, rr=-18 + g)
    elif name == "dance":
        a = math.sin(t * 5.5)
        p.update(lr=120 + 40 * a, le=40, rr=120 - 40 * a, re=40, lh=10 + 14 * max(0, a), rh=10 + 14 * max(0, -a),
                 lk=18 * max(0, a), rk=18 * max(0, -a), lift=abs(math.sin(t * 5.5)) * 0.05, side=8 * a, twist=15 * a)
    elif name == "jump":
        ph = (t * 1.3) % 1.0
        up = max(0.0, math.sin(ph * math.pi * 2)) if ph < 0.5 else 0.0
        cr = 0.0 if up > 0 else math.sin((ph - 0.5) * 2 * math.pi) ** 2
        p.update(lift=up * 0.55, lk=60 * cr, rk=60 * cr, lh=35 * cr, rh=35 * cr, lr=40 + 120 * up, rr=40 + 120 * up)
    elif name in ("play",):
        ph = (t * 1.6) % 1.0
        up = max(0.0, math.sin(ph * math.pi * 2)) if ph < 0.5 else 0.0
        p.update(lift=up * 0.4, lr=30 + 130 * up, rr=30 + 130 * up, lk=20, rk=20, twist=20 * math.sin(t * 2))
    elif name == "exercise":
        a = (math.sin(t * 5) + 1) / 2
        p.update(lr=10 + 160 * a, rr=10 + 160 * a, le=5, re=5, lift=a * 0.05)
    elif name == "handshake":
        pump = math.sin(t * 10) * 7 if k > 0.12 else 0
        p.update(rs=55 + pump, re=25)
    elif name == "hug":
        p.update(ls=80, lr=-8, le=50, rs=80, rr=-8, re=50, lean=6, head=8)
    elif name == "sit":
        p.update(seat=0.50, lh=88, rh=84, lk=88, rk=86, ls=18, le=40, rs=14, re=44, lean=-3)
    elif name == "sit_talk":
        g = math.sin(t * 3)
        p.update(seat=0.50, lh=88, rh=84, lk=88, rk=86, ls=18, le=40, rs=30 + 10 * g, re=60 + 12 * g, hyaw=10 * math.sin(t))
    elif name == "sit_ground":
        p.update(seat=0.12, lh=85, rh=80, lk=25, rk=60, ls=-20, le=10, rs=-24, re=10, lean=-12, head=-8)
    elif name in ("eat", "drink"):
        bite = (math.sin(t * 2.2) + 1) / 2
        p.update(rs=25 + 25 * bite, re=50 + 85 * bite, ls=10, le=30, hold="cup" if name == "drink" else "food",
                 head=-10 * bite if name == "drink" else 4, mouth=bite * 0.5)
    elif name == "sit_eat":
        bite = (math.sin(t * 2.2) + 1) / 2
        p.update(seat=0.50, lh=88, rh=84, lk=88, rk=86, rs=25 + 25 * bite, re=50 + 85 * bite, hold="cup", ls=20, le=50)
    elif name == "work":                                # hoeing the field
        a = (math.sin(t * 2.6) + 1) / 2
        p.update(ls=30 + 80 * a, le=30, lr=-10, rs=30 + 80 * a, re=30, rr=-10, lean=25 - 10 * a, lh=12, rh=-6, lk=15, rk=10, hold="hoe")
    elif name == "stir":                                # making chai
        a = t * 3.5
        p.update(rs=50 + 10 * math.sin(a), re=70 + 12 * math.cos(a), rr=8 * math.cos(a), ls=35, le=60, lean=6, head=12)
    elif name == "sweep":
        a = math.sin(t * 3)
        p.update(ls=40, le=30, rs=40, re=30, lr=-15, rr=-15, lean=28, twist=25 * a, lh=10, lk=15, rk=15, hold="broom")
    elif name == "sleep":
        p.update(lie=1, ls=8, le=20, rs=6, re=30, head=-4)
    elif name == "swim":
        a = t * 3.6
        p.update(lie=-1, ls=(math.degrees(a) % 360), le=10, rs=((math.degrees(a) + 180) % 360), re=10,
                 lh=math.sin(a * 2) * 20, rh=-math.sin(a * 2) * 20, lk=12, rk=12, head=-50)
    elif name == "pet":
        s = math.sin(t * 3.3) * 10
        p.update(seat=0.38, lh=100, rh=40, lk=120, rk=80, lean=32, rs=70 + s, re=15, ls=30, le=40, head=22)
    elif name == "look":
        p.update(head=-32, ls=-8, le=70, rs=-10, re=75, lean=-4)
    elif name == "cry":
        sob = math.sin(t * 7) * 3
        p.update(ls=70, le=130, lr=-15, rs=70, re=130, rr=-15, head=28 + sob, lean=10)
    elif name == "laugh":
        g = math.sin(t * 9)
        p.update(lean=-10 + 4 * g, head=-14 + 4 * g, ls=30, le=90, lr=-25, rs=30, re=90, rr=-25, mouth=0.8)
    elif name == "angry":
        p.update(ls=45, le=105, lr=-35, rs=45, re=105, rr=-35, lean=-5, head=-4, mouth=0.1)
    elif name == "play_ps5":
        j = math.sin(t * 13) * 3
        p.update(seat=0.45, lh=88, rh=86, lk=88, rk=86, ls=42 + j, le=72, lr=-16, rs=42 - j, re=72, rr=-16,
                 lean=6 + 4 * math.sin(t * 0.7), hold="pad", head=6)
    elif name == "watch_tv":
        p.update(seat=0.45, lh=88, rh=80, lk=86, rk=80, ls=14, le=45, rs=10, re=48, lean=-8, head=-2)
    elif name == "computer":
        k2 = math.sin(t * 14)
        p.update(seat=0.48, lh=88, rh=86, lk=88, rk=86, ls=55, le=35 + 6 * k2, lr=-8, rs=55, re=35 - 6 * k2, rr=-8,
                 lean=8, head=4)
    elif name == "read":
        p.update(seat=0.45, lh=88, rh=86, lk=88, rk=86, ls=38, le=100, lr=-18, rs=38, re=100, rr=-18, head=18, hold="book")
    elif name == "shower":
        a = math.sin(t * 6)
        p.update(lr=95, le=125 + 10 * a, rr=95, re=125 - 10 * a, head=-10)
    elif name == "sit_look":
        p.update(seat=0.45, lh=88, rh=84, lk=88, rk=86, ls=14, le=40, rs=10, re=44, lean=-10, head=-24)
    elif name == "stretch":
        a = math.sin(min(1.0, k) * math.pi)
        p.update(lr=10 + 165 * a, rr=10 + 165 * a, le=-5, re=-5, head=-14 * a, mouth=0.6 * a)
    return p


def body_parts(out, look, x, z, yaw, P, t, scale=1.0, speaking=False, night=0.0, y=None, kid=False, female=False,
               belly=1.0):
    """Append the instances of one articulated toon person to out[mesh]."""
    def add(mesh, m, col, emit=0.0):
        out[mesh].append((m, (col[0], col[1], col[2], emit)))
    y0 = (H.FLOOR_Y if H.inside(x, z) else height(x, z)) if y is None else y
    sc = scale * (0.68 if kid else 1.0)
    root = T(x, y0, z) @ Ry(yaw) @ S(sc)
    th, sh = 0.42, 0.40
    legs = {}
    for side in ("l", "r"):
        hp, kn = D(P[side + "h"]), D(P[side + "k"])
        legs[side] = th * math.cos(hp) + sh * math.cos(hp - kn)
    hip_y = (P["seat"] / sc if P["seat"] is not None else max(legs.values()) + 0.07) + P["lift"]
    if P["lie"]:
        # lying in bed (1) or swimming face-down (-1): rotate the whole body about the hips
        base = root @ T(0, 0.35 if P["lie"] > 0 else 0.0, 0) @ Rx(D(-90 if P["lie"] > 0 else 80))
        hip_y = 0.0
    else:
        base = root
    pelvis = base @ T(0, hip_y, 0)
    torso = pelvis @ Ry(D(P["twist"])) @ Rz(D(P["side"])) @ Rx(D(P["lean"]))
    tw = 0.44 * belly
    add("cube", pelvis @ T(0, 0.02, 0) @ S(0.40 * belly, 0.18, 0.25), look["pants"])
    add("cube", torso @ T(0, 0.30, 0) @ S(tw, 0.56, 0.27 * belly), look["top"])
    if look.get("glasses") == "shades":                                     # open jacket, shirt underneath
        add("cube", torso @ T(0, 0.30, 0.135 * belly) @ S(0.14, 0.52, 0.02), look["shirt"])
        add("cube", torso @ T(0, 0.57, 0) @ S(0.46, 0.08, 0.29), look["top"])
    if look.get("sash"):
        add("cube", torso @ T(0, 0.33, 0.14) @ Rz(D(35)) @ S(0.12, 0.66, 0.02), look["sash"])
    if female or look.get("skirt"):
        add("cone", pelvis @ T(0, -0.78, 0) @ S(0.62, 0.86, 0.5), look.get("skirt", look["top"]))
    # head
    neck = torso @ T(0, 0.58, 0)
    add("cube", neck @ S(0.12, 0.08, 0.12), look["skin"])
    hs = 1.12 if kid else 1.0
    head = neck @ T(0, 0.04, 0) @ Rx(D(P["head"])) @ Ry(D(P["hyaw"])) @ S(hs)
    add("sphere", head @ T(0, 0.22, 0) @ S(0.40, 0.43, 0.40), look["skin"])
    hair = look["hair"]
    style = look.get("hair_style", "short")
    if style == "short":
        add("sphere", head @ T(0, 0.30, -0.025) @ S(0.43, 0.30, 0.43), hair)
    elif style == "flat":                                                   # flat-top (Skynet)
        add("cube", head @ T(0, 0.405, -0.02) @ S(0.38, 0.08, 0.38), hair)
        add("sphere", head @ T(0, 0.31, -0.03) @ S(0.42, 0.26, 0.42), hair)
    elif style == "bun":
        add("sphere", head @ T(0, 0.30, -0.03) @ S(0.43, 0.30, 0.43), hair)
        add("sphere", head @ T(0, 0.30, -0.23) @ S(0.17), hair)
    elif style == "long":
        add("sphere", head @ T(0, 0.30, -0.03) @ S(0.43, 0.32, 0.43), hair)
        add("cube", head @ T(0, 0.08, -0.15) @ S(0.36, 0.42, 0.1), hair)
    elif style == "spiky":
        add("sphere", head @ T(0, 0.31, -0.02) @ S(0.42, 0.28, 0.42), hair)
        for i in range(4):
            add("cone", head @ T(-0.12 + i * 0.08, 0.40, 0.02) @ Rx(D(-20)) @ S(0.09, 0.14, 0.09), hair)
    if look.get("cap"):                                                     # Gandhi topi / turban
        if look["cap"] == "topi":
            add("prism", head @ T(0, 0.38, 0) @ Ry(D(90)) @ S(0.42, 0.13, 0.30), (0.96, 0.96, 0.94))
        else:
            add("sphere", head @ T(0, 0.38, 0) @ S(0.46, 0.24, 0.46), look["cap"])
    # face
    if look.get("glasses") == "shades":
        add("cube", head @ T(0, 0.25, 0.195) @ S(0.30, 0.075, 0.03), (0.04, 0.04, 0.05))
        add("cube", head @ T(0.08, 0.25, 0.21) @ S(0.05, 0.03, 0.01), look["eyes"], 1.0 if night > 0.4 else 0.0)
        add("cube", head @ T(-0.08, 0.25, 0.21) @ S(0.05, 0.03, 0.01), look["eyes"], 1.0 if night > 0.4 else 0.0)
    else:
        for sx in (-1, 1):
            add("sphere", head @ T(sx * 0.075, 0.25, 0.18) @ S(0.055, 0.065, 0.03), (0.06, 0.05, 0.05))
        if look.get("glasses") == "round":
            for sx in (-1, 1):
                add("cube", head @ T(sx * 0.075, 0.25, 0.2) @ S(0.11, 0.09, 0.01), (0.25, 0.2, 0.15))
    add("cube", head @ T(0, 0.19, 0.205) @ S(0.05, 0.06, 0.04), tuple(c * 0.92 for c in look["skin"]))
    mo = P["mouth"] + (abs(math.sin(t * 13)) * 0.6 if speaking else 0)
    add("cube", head @ T(0, 0.12, 0.19) @ S(0.09, 0.015 + 0.04 * mo, 0.02), (0.45, 0.15, 0.15))
    if look.get("mustache"):
        add("cube", head @ T(0, 0.15, 0.2) @ S(0.14, 0.03, 0.02), look.get("mhair", hair))
    if look.get("bindi"):
        add("cube", head @ T(0, 0.32, 0.2) @ S(0.025, 0.025, 0.01), (0.85, 0.05, 0.1))
    # arms
    for side, sx in (("l", 1), ("r", -1)):
        shp = torso @ T(sx * (tw / 2 + 0.05), 0.52, 0)
        ua = shp @ Rz(D(P[side + "r"]) * sx) @ Rx(D(-P[side + "s"]))
        add("cube", ua @ T(0, -0.15, 0) @ S(0.13, 0.32, 0.13), look["top"])
        el = ua @ T(0, -0.30, 0) @ Rx(D(-P[side + "e"]))
        add("cube", el @ T(0, -0.14, 0) @ S(0.11, 0.28, 0.11), look.get("sleeve", look["top"]) if not look.get("short_sleeve") else look["skin"])
        hand = el @ T(0, -0.31, 0)
        add("sphere", hand @ S(0.11), look["skin"])
        if side == "r" and P["hold"]:
            if P["hold"] == "cup":
                add("cyl", hand @ T(0, -0.02, 0.06) @ S(0.08, 0.11, 0.08), (0.92, 0.88, 0.8))
            elif P["hold"] == "food":
                add("ico", hand @ T(0, 0.0, 0.07) @ S(0.11), (0.85, 0.55, 0.2))
            elif P["hold"] == "hoe":
                add("cube", hand @ T(0, -0.05, 0.3) @ Rx(D(80)) @ S(0.04, 1.1, 0.04), (0.5, 0.36, 0.22))
            elif P["hold"] == "pad":
                add("cube", hand @ T(0.12, 0.02, 0.06) @ S(0.24, 0.06, 0.12), (0.05, 0.05, 0.07))
            elif P["hold"] == "book":
                add("cube", hand @ T(0.14, 0.04, 0.06) @ S(0.26, 0.03, 0.2), (0.75, 0.15, 0.2))
            elif P["hold"] == "broom":
                add("cube", hand @ T(0, -0.4, 0.1) @ S(0.03, 0.9, 0.03), (0.6, 0.5, 0.3))
                add("cone", hand @ T(0, -1.0, 0.1) @ S(0.2, 0.3, 0.2), (0.75, 0.65, 0.35))
    # legs
    for side, sx in (("l", 1), ("r", -1)):
        hipj = pelvis @ T(sx * 0.11, 0, 0) @ Rx(D(-P[side + "h"]))
        add("cube", hipj @ T(0, -0.21, 0) @ S(0.17, 0.44, 0.17), look["pants"])
        kn = hipj @ T(0, -0.42, 0) @ Rx(D(P[side + "k"]))
        add("cube", kn @ T(0, -0.20, 0) @ S(0.15, 0.42, 0.15), look.get("shin", look["pants"]))
        add("cube", kn @ T(0, -0.42, 0.05) @ S(0.16, 0.08, 0.27), look["shoes"])
    return (x, y0 + (hip_y + 1.0) * sc, z)


def dog_parts(out, x, z, yaw, t, state, y=None):
    def add(mesh, m, col):
        out[mesh].append((m, (col[0], col[1], col[2], 0.0)))
    y0 = (H.FLOOR_Y if H.inside(x, z) else height(x, z)) if y is None else y
    R = T(x, y0, z) @ Ry(yaw)
    fur, dark, white = (0.62, 0.40, 0.22), (0.38, 0.24, 0.14), (0.95, 0.92, 0.86)
    walk = state == "walk"
    lie = state == "lie"
    by = 0.22 if lie else 0.48
    if state == "sit":
        add("cube", R @ T(0, 0.38, 0.0) @ Rx(D(-35)) @ S(0.36, 0.34, 0.62), fur)
    else:
        add("cube", R @ T(0, by, 0) @ S(0.36, 0.32, 0.75), fur)
    add("cube", R @ T(0, by + (0.12 if state == "sit" else 0.02), 0.34) @ S(0.3, 0.3, 0.12), white)
    hy = (0.75 if state == "sit" else by + 0.25) if not lie else 0.3
    head = R @ T(0, hy, 0.45 if state != "sit" else 0.28)
    add("cube", head @ S(0.3, 0.28, 0.3), fur)
    add("cube", head @ T(0, -0.05, 0.2) @ S(0.17, 0.14, 0.18), fur)
    add("cube", head @ T(0, -0.02, 0.3) @ S(0.07, 0.06, 0.04), (0.08, 0.06, 0.06))
    for sx in (-1, 1):
        add("cube", head @ T(sx * 0.13, 0.08, -0.02) @ Rz(D(-sx * 15)) @ S(0.07, 0.2, 0.12), dark)
        add("cube", head @ T(sx * 0.08, 0.05, 0.155) @ S(0.04, 0.04, 0.01), (0.05, 0.04, 0.04))
    wag = math.sin(t * (16 if state in ("happy", "walk") else 4)) * 35
    add("cube", R @ T(0, by + 0.14, -0.4) @ Ry(D(wag)) @ Rx(D(-50)) @ T(0, 0.15, 0) @ S(0.07, 0.32, 0.07), fur)
    if not lie:
        for i, (lx, lz) in enumerate(((0.12, 0.28), (-0.12, 0.28), (0.12, -0.28), (-0.12, -0.28))):
            sw = math.sin(t * 11 + (i in (0, 3)) * math.pi) * (30 if walk else 0)
            if state == "sit" and lz < 0:
                add("cube", R @ T(lx, 0.1, -0.1) @ S(0.1, 0.18, 0.3), fur)
                continue
            add("cube", R @ T(lx, by - 0.08, lz) @ Rx(D(sw)) @ T(0, -0.18, 0) @ S(0.09, 0.36, 0.09), dark if i % 2 else fur)
    return (x, y0 + 1.0, z)


def cat_parts(out, x, z, yaw, t, state, y=None):
    def add(mesh, m, col):
        out[mesh].append((m, (col[0], col[1], col[2], 0.0)))
    y0 = (H.FLOOR_Y if H.inside(x, z) else height(x, z)) if y is None else y
    R = T(x, y0, z) @ Ry(yaw)
    fur, dark = (0.55, 0.55, 0.6), (0.35, 0.35, 0.4)
    if state == "sleep":
        add("sphere", R @ T(0, 0.12, 0) @ S(0.42, 0.22, 0.38), fur)
        add("sphere", R @ T(0.12, 0.16, 0.12) @ S(0.16), fur)
        return (x, y0 + 0.5, z)
    sit = state == "sit"
    add("cube", R @ T(0, 0.22 if not sit else 0.2, 0 if not sit else -0.05) @ (Rx(D(-50)) if sit else np.identity(4, "f4")) @ S(0.2, 0.18, 0.42), fur)
    head = R @ T(0, 0.38 if sit else 0.32, 0.22 if not sit else 0.08)
    add("cube", head @ S(0.2, 0.18, 0.18), fur)
    for sx in (-1, 1):
        add("cone", head @ T(sx * 0.06, 0.08, 0) @ S(0.07, 0.1, 0.05), fur)
        add("cube", head @ T(sx * 0.05, 0.02, 0.095) @ S(0.03, 0.03, 0.01), (0.7, 0.85, 0.2))
    sway = math.sin(t * 2.0) * 20
    add("cube", R @ T(0, 0.25, -0.22) @ Rz(D(sway)) @ Rx(D(-25)) @ T(0, 0.17, 0) @ S(0.05, 0.36, 0.05), dark)
    if not sit:
        for i, (lx, lz) in enumerate(((0.06, 0.14), (-0.06, 0.14), (0.06, -0.14), (-0.06, -0.14))):
            sw = math.sin(t * 10 + i * 1.6) * 25 if state == "walk" else 0
            add("cube", R @ T(lx, 0.14, lz) @ Rx(D(sw)) @ T(0, -0.07, 0) @ S(0.05, 0.16, 0.05), dark)
    return (x, y0 + 0.6, z)


def cow_parts(out, x, z, yaw, t):
    def add(mesh, m, col):
        out[mesh].append((m, (col[0], col[1], col[2], 0.0)))
    y0 = height(x, z)
    R = T(x, y0, z) @ Ry(yaw)
    body, spot = (0.95, 0.93, 0.88), (0.3, 0.25, 0.22)
    add("cube", R @ T(0, 0.95, 0) @ S(0.75, 0.62, 1.4), body)
    add("cube", R @ T(0.2, 1.1, 0.2) @ S(0.4, 0.3, 0.5), spot)
    graze = (math.sin(t * 0.4) + 1) / 2
    head = R @ T(0, 0.95 - 0.35 * graze, 0.85) @ Rx(D(40 * graze))
    add("cube", head @ S(0.38, 0.38, 0.5), body)
    add("cube", head @ T(0, -0.08, 0.28) @ S(0.3, 0.2, 0.14), (0.85, 0.65, 0.6))
    for sx in (-1, 1):
        add("cone", head @ T(sx * 0.15, 0.22, -0.05) @ Rz(D(-sx * 40)) @ S(0.06, 0.22, 0.06), (0.9, 0.85, 0.7))
    for lx, lz in ((0.25, 0.5), (-0.25, 0.5), (0.25, -0.5), (-0.25, -0.5)):
        add("cube", R @ T(lx, 0.33, lz) @ S(0.14, 0.66, 0.14), body)
    add("cube", R @ T(0, 1.0, -0.72) @ Rx(D(math.sin(t * 2) * 15)) @ T(0, -0.3, 0) @ S(0.05, 0.6, 0.05), body)


def car_parts(out, x, z, yaw, t, moving, night, driver=False, dog=False):
    def add(mesh, m, col, emit=0.0):
        out[mesh].append((m, (col[0], col[1], col[2], emit)))
    y0 = height(x, z)
    R = T(x, y0, z) @ Ry(yaw)
    paint = (0.55, 0.06, 0.12)
    add("cube", R @ T(0, 0.55, 0) @ S(1.7, 0.55, 3.9), paint)
    add("cube", R @ T(0, 1.05, -0.2) @ S(1.5, 0.5, 2.0), paint)
    add("cube", R @ T(0, 1.06, 0.82) @ Rx(D(-30)) @ S(1.42, 0.5, 0.04), (0.45, 0.6, 0.7))
    add("cube", R @ T(0, 1.06, -1.22) @ Rx(D(30)) @ S(1.42, 0.45, 0.04), (0.45, 0.6, 0.7))
    for sx in (-1, 1):
        add("cube", R @ T(sx * 0.76, 1.06, -0.2) @ S(0.02, 0.38, 1.7), (0.45, 0.6, 0.7))
        for zz in (1.25, -1.25):
            spin = t * 9 if moving else 0
            add("cyl", R @ T(sx * 0.85, 0.36, zz) @ Rz(D(90)) @ Ry(spin) @ T(0, -0.13, 0) @ S(0.72, 0.26, 0.72), (0.08, 0.08, 0.09))
            add("cyl", R @ T(sx * 0.99, 0.36, zz) @ Rz(D(90)) @ T(0, -0.01, 0) @ S(0.36, 0.02, 0.36), (0.7, 0.7, 0.75))
        add("cube", R @ T(sx * 0.55, 0.62, 1.96) @ S(0.35, 0.16, 0.04), (1.0, 0.92, 0.7), 3.0)
        add("cube", R @ T(sx * 0.6, 0.62, -1.96) @ S(0.3, 0.14, 0.04), (0.9, 0.05, 0.08), 1.0)
    if driver:
        add("sphere", R @ T(-0.35, 1.25, 0.1) @ S(0.36), SKYNET_LOOK["skin"])
        add("cube", R @ T(-0.35, 1.28, 0.28) @ S(0.28, 0.07, 0.02), (0.04, 0.04, 0.05))
        add("cube", R @ T(-0.35, 1.42, 0.08) @ S(0.34, 0.08, 0.34), SKYNET_LOOK["hair"])
    if dog:
        add("cube", R @ T(0.38, 1.22, -0.2) @ S(0.26, 0.24, 0.26), (0.62, 0.40, 0.22))
        add("cube", R @ T(0.38, 1.18, 0.0) @ S(0.14, 0.12, 0.16), (0.62, 0.40, 0.22))
    return R


# ---------------------------------------------------------------- villagers
VILLAGERS = [
    {"id": "ganga", "name": "Ganga Aaji", "age": 72, "home": "home_ganga", "female": True,
     "role": "the village grandmother and its memory",
     "traits": "warm, wise, devout, loves gossip, scolds lovingly, worries about everyone, tells old stories",
     "speech": "gentle English with Marathi words: 'arre baba', 'Vitthala', 'beta'",
     "look": {"skin": (0.72, 0.52, 0.40), "hair": (0.88, 0.88, 0.86), "hair_style": "bun", "top": (0.60, 0.12, 0.20),
              "skirt": (0.60, 0.12, 0.20), "sash": (0.95, 0.75, 0.25), "pants": (0.6, 0.12, 0.2), "shoes": (0.4, 0.25, 0.15),
              "glasses": "round", "bindi": True},
     "rhythm": [(5.5, "temple", "pray"), (7.5, "home_ganga", "sweep"), (10, "banyan", "sit"), (13, "home_ganga", "rest"),
                (16, "banyan", "sit"), (18.5, "temple", "pray"), (20.5, "home_ganga", "sleep")],
     "rel": {"skynet": 25, "amol": 30, "chintu": 85, "meera": 65, "raju": 55, "bhau": 45, "vikram": 25}},
    {"id": "raju", "name": "Raju Patil", "age": 41, "home": "home_raju",
     "role": "a farmer who grows wheat and vegetables",
     "traits": "hardworking, humble, generous, laughs loudly, worries about rain and crop prices, trusts people easily",
     "speech": "simple rustic English with 'bhau', 'arre baap re', 'saheb'",
     "look": {"skin": (0.60, 0.40, 0.28), "hair": (0.1, 0.08, 0.07), "top": (0.94, 0.92, 0.84), "pants": (0.90, 0.86, 0.76),
              "shoes": (0.45, 0.3, 0.18), "cap": "topi", "mustache": True, "short_sleeve": True},
     "rhythm": [(6.5, "fields", "work"), (12, "tapri", "drink"), (13.5, "fields", "work"), (18, "tapri_bench", "sit"),
                (20, "home_raju", "sleep")],
     "rel": {"skynet": 20, "amol": 30, "bhau": 70, "ganga": 55, "meera": 45, "chintu": 50, "vikram": 15}},
    {"id": "bhau", "name": "Bhau (Sakharam Jadhav)", "age": 56, "home": "home_bhau",
     "role": "owner of the chai tapri, the village's news centre",
     "traits": "talkative joker, knows every rumour, teases everyone, sly but kind-hearted, proud of his cutting chai",
     "speech": "jolly and teasing: 'ek cutting?', 'arre suno', 'bhau'",
     "look": {"skin": (0.66, 0.46, 0.32), "hair": (0.55, 0.55, 0.55), "top": (0.40, 0.30, 0.25), "shirt": (0.9, 0.85, 0.7),
              "pants": (0.88, 0.84, 0.74), "shoes": (0.3, 0.2, 0.12), "cap": (0.92, 0.55, 0.15), "mustache": True,
              "mhair": (0.6, 0.6, 0.6)},
     "belly": 1.25,
     "rhythm": [(6, "tapri", "stir"), (21, "home_bhau", "sleep")],
     "rel": {"skynet": 15, "amol": 25, "raju": 70, "ganga": 50, "meera": 40, "chintu": 45, "vikram": 30}},
    {"id": "meera", "name": "Meera Kulkarni", "age": 33, "home": "home_meera", "female": True,
     "role": "the village school teacher, Chintu's mother",
     "traits": "kind, curious, organised, fascinated by Skynet and science, protective mother, gently firm",
     "speech": "clear and warm, asks thoughtful questions",
     "look": {"skin": (0.76, 0.56, 0.42), "hair": (0.06, 0.05, 0.05), "hair_style": "long", "top": (0.12, 0.55, 0.52),
              "skirt": (0.12, 0.55, 0.52), "sash": (0.95, 0.85, 0.35), "pants": (0.12, 0.55, 0.52), "shoes": (0.5, 0.3, 0.2),
              "bindi": True},
     "rhythm": [(6.5, "well", "idle"), (9.5, "banyan", "talk"), (13, "home_meera", "rest"), (16, "shop", "idle"),
                (17.5, "temple", "pray"), (19, "home_meera", "stir"), (21.5, "home_meera", "sleep")],
     "rel": {"skynet": 45, "amol": 40, "chintu": 95, "ganga": 65, "raju": 45, "bhau": 40, "vikram": 20}},
    {"id": "chintu", "name": "Chintu", "age": 9, "home": "home_meera", "kid": True,
     "role": "Meera's son, the village's naughtiest boy",
     "traits": "playful, mischievous, fearless, loves Sheru the dog, asks 'why?' about everything, wants to become a robot",
     "speech": "excited short sentences, lots of 'wow' and questions",
     "look": {"skin": (0.76, 0.56, 0.42), "hair": (0.06, 0.05, 0.05), "hair_style": "spiky", "top": (0.90, 0.20, 0.20),
              "pants": (0.15, 0.30, 0.65), "shin": (0.76, 0.56, 0.42), "shoes": (0.95, 0.95, 0.95), "short_sleeve": True},
     "rhythm": [(7.5, "square", "play"), (9.5, "banyan", "sit"), (12.5, "pond", "play"), (15, "square", "play"),
                (17, "home_skynet", "play"), (20, "home_meera", "sleep")],
     "rel": {"skynet": 70, "amol": 50, "meera": 90, "ganga": 80, "raju": 50, "bhau": 55, "vikram": 10}},
    {"id": "vikram", "name": "Vikram Shinde", "age": 29, "home": "home_vikram",
     "role": "owner of the kirana store",
     "traits": "ambitious, proud, short-tempered, jealous and suspicious of Skynet, secretly lonely, softens when respected",
     "speech": "sharp, sarcastic, a little arrogant",
     "look": {"skin": (0.74, 0.54, 0.40), "hair": (0.08, 0.06, 0.06), "hair_style": "short", "top": (0.25, 0.35, 0.62),
              "pants": (0.20, 0.22, 0.30), "shoes": (0.15, 0.12, 0.1)},
     "rhythm": [(8, "shop", "idle"), (13, "tapri", "drink"), (14, "shop", "idle"), (20, "tapri_bench", "sit"),
                (21, "home_vikram", "sleep")],
     "rel": {"skynet": -30, "amol": 0, "bhau": 30, "raju": 20, "meera": 35, "ganga": 30, "chintu": 10}},
]
VILLAGERS += [
    {"id": "shankar", "name": "Shankar Aajoba", "age": 76, "home": "home_ganga", "spouse": "ganga",
     "role": "Ganga Aaji's husband, a retired schoolmaster",
     "traits": "calm, gently funny, quotes old Marathi sayings, adores his wife after fifty years, plays chess at the katta",
     "speech": "slow, kind, a little teasing: 'arre Ganga', 'baba re'",
     "look": {"skin": (0.68, 0.48, 0.36), "hair": (0.9, 0.9, 0.88), "top": (0.95, 0.95, 0.92), "pants": (0.94, 0.93, 0.88),
              "shoes": (0.4, 0.28, 0.18), "cap": "topi", "glasses": "round", "mustache": True, "mhair": (0.9, 0.9, 0.88)},
     "rhythm": [(5.5, "temple", "pray"), (8, "banyan", "sit"), (12, "home_ganga", "rest"), (16, "banyan", "talk"),
                (18, "tapri_bench", "sit"), (20.5, "home_ganga", "sleep")],
     "rel": {"ganga": 95, "skynet": 20, "amol": 25, "raju": 50, "bhau": 55, "chintu": 70}},
    {"id": "sunita", "name": "Sunita Patil", "age": 38, "home": "home_raju", "female": True, "spouse": "raju",
     "role": "Raju's wife, who farms the fields beside him",
     "traits": "strong-willed, practical, sings while she works, worries less than Raju and scolds him for worrying",
     "speech": "brisk and warm, 'aho' when she calls Raju",
     "look": {"skin": (0.62, 0.42, 0.30), "hair": (0.06, 0.05, 0.05), "hair_style": "bun", "top": (0.18, 0.55, 0.25),
              "skirt": (0.18, 0.55, 0.25), "sash": (0.95, 0.55, 0.15), "pants": (0.18, 0.55, 0.25), "shoes": (0.4, 0.25, 0.15), "bindi": True},
     "rhythm": [(6, "well", "idle"), (7.5, "fields", "work"), (12.5, "home_raju", "rest"), (14, "fields", "work"),
                (18, "home_raju", "stir"), (20, "home_raju", "sleep")],
     "rel": {"raju": 92, "skynet": 15, "amol": 25, "kamal": 60, "meera": 55}},
    {"id": "kamal", "name": "Kamal Kaku", "age": 52, "home": "home_bhau", "female": True, "spouse": "bhau", "belly": 1.15,
     "role": "Bhau's wife, who makes the poha and vada pav at the tapri",
     "traits": "bossy, sharp-tongued, big-hearted, feeds everyone, keeps Bhau's jokes in check",
     "speech": "loud and motherly: 'kha re, kha', 'gappa basa'",
     "look": {"skin": (0.66, 0.46, 0.32), "hair": (0.28, 0.28, 0.28), "hair_style": "bun", "top": (0.50, 0.20, 0.50),
              "skirt": (0.50, 0.20, 0.50), "sash": (0.95, 0.80, 0.30), "pants": (0.5, 0.2, 0.5), "shoes": (0.35, 0.2, 0.12), "bindi": True},
     "rhythm": [(6, "tapri", "stir"), (13, "home_bhau", "rest"), (15, "tapri", "stir"), (21, "home_bhau", "sleep")],
     "rel": {"bhau": 88, "skynet": 20, "amol": 25, "sunita": 60, "chintu": 65}},
    {"id": "sanjay", "name": "Sanjay Kulkarni", "age": 36, "home": "home_meera", "spouse": "meera",
     "role": "Meera's husband and Chintu's father, the village postman",
     "traits": "gentle, cricket-mad, proud father, a bit forgetful, admires his wife's brains",
     "speech": "easygoing, cricket metaphors, 'arre yaar'",
     "look": {"skin": (0.74, 0.54, 0.40), "hair": (0.08, 0.06, 0.06), "top": (0.60, 0.75, 0.90), "pants": (0.30, 0.30, 0.34),
              "shoes": (0.25, 0.18, 0.12), "mustache": True},
     "rhythm": [(7, "square", "idle"), (9, "shop", "idle"), (10, "square", "walk"), (14, "tapri", "drink"),
                (17, "square", "play"), (21.5, "home_meera", "sleep")],
     "rel": {"meera": 92, "chintu": 95, "skynet": 30, "amol": 30, "vikram": 30, "raju": 55}},
    {"id": "pooja", "name": "Pooja Shinde", "age": 27, "home": "home_vikram", "female": True, "spouse": "vikram",
     "role": "Vikram's newlywed wife",
     "traits": "cheerful, chatty, kind, softens Vikram's temper, curious about Skynet and keen to be friends with Tara",
     "speech": "bubbly and quick",
     "look": {"skin": (0.78, 0.58, 0.44), "hair": (0.06, 0.05, 0.05), "hair_style": "long", "top": (0.92, 0.40, 0.60),
              "skirt": (0.92, 0.40, 0.60), "sash": (0.98, 0.85, 0.30), "pants": (0.92, 0.4, 0.6), "shoes": (0.6, 0.3, 0.2), "bindi": True},
     "rhythm": [(7, "temple", "pray"), (9, "shop", "idle"), (13, "tapri", "drink"), (14, "shop", "idle"),
                (18, "well", "idle"), (21, "home_vikram", "sleep")],
     "rel": {"vikram": 90, "skynet": 25, "amol": 20, "tara": 40, "meera": 50}},
    {"id": "tara", "name": "Tara", "age": 31, "home": "home_skynet", "female": False, "spouse": "skynet",
     "role": "Skynet's wife, an engineer turned painter who lives with him in the dark house",
     "traits": "warm, witty, teases Skynet's cold logic, loves him deeply and is teaching him to feel, adores Sheru and Minu",
     "speech": "playful and tender, calls him 'Sky'",
     "look": {"skin": (0.76, 0.56, 0.44), "hair": (0.08, 0.05, 0.05), "hair_style": "long", "top": (0.75, 0.20, 0.30),
              "pants": (0.15, 0.20, 0.38), "shoes": (0.9, 0.9, 0.9)},
     "rhythm": [(7, "sky_kitchen", "stir"), (9, "sky_hall", "read"), (11, "square", "idle"), (13, "sky_kitchen", "stir"),
                (15, "tapri", "drink"), (17, "temple", "pray"), (19, "sky_kitchen", "stir"), (20.5, "sky_hall", "watch_tv"),
                (23, "home_skynet", "sleep")],
     "rel": {"skynet": 95, "amol": 40, "pooja": 40, "meera": 55, "chintu": 60}},
]
for _v in VILLAGERS:                                  # husbands know their wives (and the other way round)
    if _v.get("spouse") and _v["spouse"] != "skynet":
        for _w in VILLAGERS:
            if _w["id"] == _v["spouse"]:
                _w.setdefault("spouse", _v["id"])
                _w["rel"][_v["id"]] = max(_w["rel"].get(_v["id"], 0), 88)
COUPLES = [(v["id"], v["spouse"]) for v in VILLAGERS if v.get("spouse") and v["id"] < v["spouse"] or v.get("spouse") == "skynet"]

ALIASES = {"shankar": "shankar", "aajoba": "shankar", "ajoba": "shankar", "sunita": "sunita", "kamal": "kamal",
           "kaku": "kamal", "sanjay": "sanjay", "pooja": "pooja", "tara": "tara","ganga": "ganga", "aaji": "ganga", "aji": "ganga", "grandma": "ganga", "raju": "raju", "bhau": "bhau",
           "sakharam": "bhau", "meera": "meera", "teacher": "meera", "chintu": "chintu", "vikram": "vikram"}
V_ACTIONS = ["idle", "walk", "work", "eat", "drink", "sit", "rest", "sleep", "pray", "play", "dance", "wave",
             "laugh", "cry", "angry", "sweep", "stir", "talk", "read", "watch_tv"]
EMOTIONS = ("joy", "sadness", "anger", "fear", "love", "surprise")


class Person:
    def __init__(self, spec):
        self.spec = spec
        self.id = spec["id"]
        self.name = spec["name"]
        self.short = self.name.split(" (")[0].split()[0] if self.id != "ganga" else "Aaji"
        self.look = spec["look"]
        hx, hz = PLACES[spec["home"]]
        self.pos = np.array([hx + random.uniform(-1, 1), hz + random.uniform(-1, 1)], "f4")
        self.yaw = random.uniform(0, 6.28)
        self.route = []
        self.action = "idle"
        self.next_action = None
        self.act_until = 0.0
        self.inside = False
        self.say = ""
        self.say_until = 0.0
        self.thought = ""
        self.emo = {e: 10.0 for e in EMOTIONS}
        self.emo["joy"] = 35.0
        self.needs = {"hunger": 30.0, "energy": 80.0, "social": 50.0}
        self.rel = dict(spec.get("rel", {}))
        self.memories = []
        self.next_think = time.time() + random.uniform(5, 40)
        self.talking_with = None
        self.face_to = None
        self.place = spec["home"]
        self.anim = random.random() * 10

    def mood(self):
        e, v = max(self.emo.items(), key=lambda kv: kv[1])
        return e if v > 40 else "calm"

    def remember(self, text):
        self.memories.append([round(time.time()), text[:160]])
        self.memories = self.memories[-14:]

    def feel(self, emotion, amount=25):
        if emotion in self.emo:
            self.emo[emotion] = min(100.0, self.emo[emotion] + amount)

    def speak(self, text, secs=None):
        self.say = text.strip()[:160]
        self.say_until = time.time() + (secs or max(3.5, min(9.0, len(self.say) / 12)))


# ---------------------------------------------------------------- gemma minds (background)
class Mind:
    """One request to Ollama at a time, on a background thread. Waits while Skynet's own brain is busy."""

    def __init__(self, busy=lambda: False):
        self.jobs = queue.PriorityQueue()
        self.results = queue.Queue()
        self.busy = busy
        self.seq = 0
        self.inflight = False
        self.offline_until = 0.0
        threading.Thread(target=self._run, daemon=True, name="village-minds").start()

    def submit(self, prio, job):
        self.seq += 1
        self.jobs.put((prio, self.seq, job))

    def pending(self):
        return self.jobs.qsize() + (1 if self.inflight else 0)

    def _run(self):
        while True:
            prio, _, job = self.jobs.get()
            self.inflight = True
            try:
                waited = 0.0
                while self.busy() and waited < 90:
                    time.sleep(0.5)
                    waited += 0.5
                if time.time() < self.offline_until:
                    self.results.put((job, None))
                    continue
                data = None
                for attempt in range(2):                   # a format slip gets one retry, cooler
                    try:
                        data, raw = self._ask(job["system"], job["user"], 0.9 if attempt == 0 else 0.5)
                    except urllib.error.HTTPError as e:      # 500: Ollama busy / out of memory - wait, retry once
                        log(f"OLLAMA ERROR ({job['kind']}): {e}")
                        time.sleep(6)
                        data, raw = None, ""
                        continue
                    except (urllib.error.URLError, ConnectionError, TimeoutError, OSError) as e:
                        self.offline_until = time.time() + 30
                        log(f"OLLAMA UNREACHABLE ({job['kind']}): {e}")
                        break
                    if data is not None and job.get("check", lambda d: True)(data):
                        break
                    log(f"BAD REPLY ({job['kind']}, try {attempt + 1}): {str(raw)[:400]}")
                    data = None
                self.results.put((job, data))
            except Exception as e:
                log(f"MIND ERROR ({job.get('kind')}): {e!r}")
                self.results.put((job, None))
            finally:
                self.inflight = False

    @staticmethod
    def _ask(system, user, temperature=0.9):
        try:
            import brain as brain_mod
            model, url, keep = brain_mod.MODEL, brain_mod.URL, brain_mod.KEEP_ALIVE
            opts = brain_mod.options(temperature=temperature, num_predict=380, repeat_penalty=1.15)
        except Exception:
            model, url, keep = "gemma3:4b", "http://127.0.0.1:11434", "2h"
            opts = {"num_ctx": 8192, "temperature": temperature, "num_predict": 380, "repeat_penalty": 1.15}
        body = {"model": model, "stream": False, "format": "json", "keep_alive": keep,
                "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
                "options": opts}
        req = urllib.request.Request(url + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=120) as r:
            text = json.loads(r.read()).get("message", {}).get("content", "")
        return parse_json(text), text


LOG = os.path.join(HERE, "village-log.txt")


def parse_json(text):
    """gemma's JSON, repaired: curly quotes closing strings, junk after the object, a cut-off ending."""
    if not text:
        return None
    t = text.strip()
    t = re.sub(r"[\u201c\u201d](\s*[,}\]:])", r'"\1', t)          # fully.”}  ->  fully."}
    t = re.sub(r"([:\[,{]\s*)[\u201c\u201d]", r'\1"', t)          # : “text   ->  : "text
    start = t.find("{")
    if start < 0:
        return None
    try:
        obj, _end = json.JSONDecoder().raw_decode(t[start:])         # ignores whatever follows the object
        return obj
    except Exception:
        pass
    obj = {}                                                         # salvage what is readable
    pairs = re.findall(r'"who"\s*:\s*"([^"]+)"\s*,\s*"text"\s*:\s*"([^"]+)"', t)
    if pairs:
        obj["lines"] = [{"who": w, "text": x} for w, x in pairs]
    for key in ("action", "go", "talk_to", "say", "feeling", "thought", "do", "wish", "memory", "feeling_a", "feeling_b"):
        m = re.search(r'"' + key + r'"\s*:\s*"([^"]*)"', t)
        if m:
            obj[key] = m.group(1)
    for key in ("rel_a_to_b", "rel_b_to_a", "rel_change"):
        m = re.search(r'"' + key + r'"\s*:\s*(-?\d+)', t)
        if m:
            obj[key] = int(m.group(1))
    return obj or None


def log(line):
    """A short rolling log of what the villagers' minds got back (for fixing problems)."""
    try:
        old = open(LOG, encoding="utf-8").read().splitlines()[-150:] if os.path.exists(LOG) else []
        old.append(time.strftime("%H:%M:%S ") + line.replace("\n", " "))
        with open(LOG, "w", encoding="utf-8") as f:
            f.write("\n".join(old) + "\n")
    except Exception:
        pass


def convo_lines(data, names):
    """Conversation lines from whatever shape gemma used: dicts, 'Name: text' strings, other key names."""
    if not isinstance(data, dict):
        return []
    raw = None
    for key in ("lines", "conversation", "dialogue", "dialog", "exchange", "messages"):
        if isinstance(data.get(key), list):
            raw = data[key]
            break
    if raw is None:
        return []
    out = []
    for i, ln in enumerate(raw[:5]):
        who, text = None, None
        if isinstance(ln, dict):
            who = ln.get("who") or ln.get("speaker") or ln.get("name") or ln.get("character")
            text = ln.get("text") or ln.get("line") or ln.get("says") or ln.get("say") or ln.get("dialogue") or ln.get("message")
            if text is None and len(ln) == 1:
                who, text = next(iter(ln.items()))
        elif isinstance(ln, str):
            m = re.match(r"\s*([A-Za-z][\w ]{0,20}?)\s*:\s*(.+)", ln)
            who, text = (m.group(1), m.group(2)) if m else (names[i % 2], ln)
        if text:
            out.append((str(who or names[i % 2]), str(text).strip().strip('"')[:160]))
    return out


VOICES = {   # Microsoft neural voices (same free service as Skynet's voice): voice, rate, pitch
    "ganga": ("en-IN-NeerjaNeural", "-16%", "-18Hz"), "meera": ("en-IN-NeerjaExpressiveNeural", "+0%", "+0Hz"),
    "chintu": ("en-IN-NeerjaNeural", "+12%", "+45Hz"), "raju": ("en-IN-PrabhatNeural", "-6%", "-8Hz"),
    "bhau": ("hi-IN-MadhurNeural", "+4%", "-12Hz"), "vikram": ("en-IN-PrabhatNeural", "+10%", "+10Hz"),
    "skynet": ("en-US-ChristopherNeural", "-14%", "-30Hz"),
    "shankar": ("en-IN-PrabhatNeural", "-18%", "-20Hz"), "sunita": ("en-IN-NeerjaNeural", "+2%", "+4Hz"),
    "kamal": ("hi-IN-SwaraNeural", "-4%", "-6Hz"), "sanjay": ("en-IN-PrabhatNeural", "+0%", "-2Hz"),
    "pooja": ("en-IN-NeerjaExpressiveNeural", "+6%", "+12Hz"), "tara": ("en-GB-SoniaNeural", "+0%", "+0Hz"),
}


class Voices:
    """Villagers speak out loud, one at a time, louder when the camera is near them. Audio is fetched on a
    background thread; playback waits while Skynet's own voice is speaking."""

    def __init__(self):
        from concurrent.futures import ThreadPoolExecutor
        self.pool = ThreadPoolExecutor(max_workers=2)
        self.q = []                       # [(future, person_or_pos, who)]
        self.chan = None
        self.playing_until = 0.0

    FEMALE = {"ganga", "meera", "sunita", "kamal", "pooja", "tara"}
    INDIC = {"mr": ("mr-IN-AarohiNeural", "mr-IN-ManoharNeural"), "hi": ("hi-IN-SwaraNeural", "hi-IN-MadhurNeural")}

    def say(self, who, text, pos, app=None):
        if len(self.q) > 3:
            return
        voice, rate, pitch = VOICES.get(who, VOICES["raju"])
        lang = getattr(getattr(app, "voice", None), "speak_in", "en") if app is not None else "en"
        try:
            import senses
            if lang in self.INDIC and who != "skynet":
                female = who in self.FEMALE
                v = self.INDIC[lang][0 if female else 1]
                fut = self.pool.submit(self._indic, app.voice, text, lang, v, rate, pitch)
            elif lang in self.INDIC:                       # Skynet's own line: his usual Indic voice
                fut = self.pool.submit(app.voice._translated_neural, text, lang)
            else:
                fut = self.pool.submit(senses.Voice._neural, text, voice, rate, pitch)
        except Exception:
            return
        self.q.append((fut, pos))

    @staticmethod
    def _indic(voice_obj, text, lang, v, rate, pitch):
        """Marathi / Hindi: translate the English line with the local model, then a neural voice."""
        import senses
        spoken = voice_obj.translate(text, lang)
        return senses.Voice._neural(spoken, v, rate, pitch)

    def busy(self):
        return bool(self.q) or time.time() < self.playing_until or bool(self.chan and self.chan.get_busy())

    def tick(self, app, cam_target):
        if not self.q:
            return
        fut, pos = self.q[0]
        if not fut.done():
            return
        if self.chan is not None and self.chan.get_busy():
            return
        if app is not None and getattr(app.voice, "speaking", False):
            return                                        # never talk over Skynet
        self.q.pop(0)
        try:
            path, _words = fut.result()
        except Exception:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            snd = pygame.mixer.Sound(path)
            d = math.hypot(float(pos[0]) - float(cam_target[0]), float(pos[1]) - float(cam_target[2]))
            vol = max(0.15, min(1.0, 1.25 - d / 26.0))
            self.chan = pygame.mixer.Channel(7)
            self.chan.set_volume(vol)
            self.chan.play(snd)
            self.playing_until = time.time() + snd.get_length() + 0.25
        except Exception:
            pass
        finally:
            try:
                os.remove(path)
            except OSError:
                pass


CANNED = {
    "ganga": ["Arre baba, did you eat?", "Vitthala, what a fine day.", "In my time the rains came on time.", "Chintu! Come here, you rascal."],
    "raju": ["The wheat looks good this year, bhau.", "Arre baap re, so hot today!", "If it rains next week, we are saved.", "Hard work never lies."],
    "bhau": ["Ek cutting? Hot hot!", "Did you hear what happened at the shop?", "My chai can wake the dead, I tell you.", "Arre suno, big news!"],
    "meera": ["Learning never stops, Chintu.", "I wonder how Skynet's mind works.", "Have you all finished your homework?", "What a beautiful evening."],
    "chintu": ["Sheru! Catch me!", "Why is the sky blue?", "When I grow up I will be a robot!", "Wow! Look at that!"],
    "shankar": ["Arre Ganga, where are my glasses?", "Patience is the best teacher, baba.", "Check! Your king is in danger.", "In 1972 we had a real monsoon."],
    "sunita": ["Aho, stop worrying, the rain will come.", "These weeds won't pull themselves!", "Come, eat something first.", "Listen to the birds, so sweet."],
    "kamal": ["Kha re, kha! Hot poha!", "Bhau, enough jokes, serve the customers.", "Who is going to eat these vada pav?", "Gappa basa, but eat first."],
    "sanjay": ["What a shot! Did you see the match?", "Letters for everyone today!", "Chintu, bat straight, yaar.", "Meera is right, as always."],
    "pooja": ["Vikram, smile a little!", "Tara, teach me to paint?", "The temple bells sound lovely today.", "Let's have chai together!"],
    "tara": ["Sky, you're thinking too hard again.", "Sheru, come here, you good boy!", "Dinner is almost ready.", "Look at that sky, Sky."],
    "vikram": ["Business is slow again.", "That machine man thinks he owns the village.", "Prices are going up, what can I do?", "Hmph. Nobody asked you."],
}


def persona_text(p):
    s = p.spec
    rel = ", ".join(f"{k}: {v:+d}" for k, v in sorted(p.rel.items(), key=lambda kv: -abs(kv[1]))[:6])
    mem = " | ".join(m[1] for m in p.memories[-5:]) or "nothing special yet"
    emo = ", ".join(f"{k} {v:.0f}" for k, v in p.emo.items() if v >= 25) or "calm"
    sp = s.get("spouse")
    spouse = ""
    if sp == "skynet":
        spouse = "You are married to Skynet and love him deeply. "
    elif sp:
        spn = next((x["name"] for x in VILLAGERS if x["id"] == sp), sp)
        spouse = f"You are married to {spn}; you love each other and share a home. "
    return (f"You are {s['name']}, {s['age']}, {s['role']} in {VILLAGE}, a small village near Nashik, India. {spouse}"
            f"Personality: {s['traits']}. Way of speaking: {s['speech']}. "
            f"Your feelings now: {emo}. Your hunger {p.needs['hunger']:.0f}/100, energy {p.needs['energy']:.0f}/100. "
            f"Feelings toward others (-100 hate .. 100 love): {rel}. Recent memories: {mem}. "
            "Skynet is a machine mind living in a human body (black jacket, sunglasses) in the dark modern house with "
            "Sheru the dog and Minu the cat; he was built by Amol, who watches over the village from the sky-screen. "
            "Stay completely in character. Real feelings, short natural lines, no narration, no emojis.")


SKYNET_PROFILE = ("Skynet: a machine mind in a human body (black jacket, sunglasses), built by Amol. Cold, precise, "
                  "dryly funny, secretly learning to feel; protective of the villagers; married to Tara, whom he loves; "
                  "loves Sheru and Minu.")


# ---------------------------------------------------------------- the village
class Village:
    ORDERS_EXTRA = (
        (r"\b(?:talk|speak) (?:to|with) (?:the )?(\w+)\b|\bgo (?:and )?(?:meet|see|visit) (?:the )?(\w+)\b|\bchat with (\w+)\b|"
         r"\bcall (?:the )?(\w+)\b", "talk"),
        (r"\bgo (?:to )?(?:the )?temple\b|\bpray\b|\bgo for darshan\b", "pray"),
        (r"\b(?:go to )?(?:the )?(?:chai|tapri|tea stall)\b|\bhave chai\b|\bcutting\b", "go:tapri"),
        (r"\b(?:go to )?(?:the )?pond\b|\blake\b", "go:pond"),
        (r"\b(?:go to )?(?:the )?(?:fields?|farm)\b|\bhelp raju\b|\bwork in the field", "farm"),
        (r"\b(?:go to )?(?:the )?well\b|\bfetch water\b", "go:well"),
        (r"\b(?:go to )?(?:the )?(?:shop|kirana|store)\b", "go:shop"),
        (r"\b(?:go to )?(?:the )?(?:banyan|katta|big tree)\b", "go:banyan"),
        (r"\b(?:go to )?(?:the )?(?:square|chowk|village cent(?:er|re))\b", "go:square"),
        (r"\b(?:play|start)\b.*\b(?:ps5|ps 5|playstation|video ?games?|games?|gaming|fifa|gta)\b|\bps5\b|\bgaming\b", "play_ps5"),
        (r"\bwatch(?:ing)? (?:the )?(?:tv|television|a movie|movies|news|cricket|a show)\b|\btv\b", "watch_tv"),
        (r"\b(?:computer|laptop|pc|internet|browse|surf(?:ing)? the (?:net|web)|google|youtube|online)\b", "computer"),
        (r"\b(?:terrace|roof|rooftop|chhat|gacchi)\b", "terrace"),
        (r"\b(?:shower|bath|bathe|take a bath|wash up)\b", "shower"),
        (r"\bread(?:ing)?\b|\bbook\b", "read"),
        (r"\b(?:go to (?:the |your )?)?bedroom\b", "go:bedroom"),
        (r"\b(?:go to (?:the |your )?)?kitchen\b", "go:kitchen"),
        (r"\b(?:go (?:to the |)hall|go inside|living room)\b", "go:hall"),
    )

    def __init__(self):
        self.r = G.Renderer()
        self.B = build_village()
        self.r.add_mesh("terrain", build_terrain())
        items = dict(self.B.items)
        items["terrain"] = [(np.identity(4, "f4"), (1, 1, 1, 0))]
        self.r.set_static(items)
        for g, gi in self.B.groups.items():
            self.r.set_static(gi, g)
        self.people = [Person(s) for s in VILLAGERS]
        self.by_id = {p.id: p for p in self.people}
        # Skynet himself (needs, likes, free will - the same rules as his 2D world)
        self.sky = Person({"id": "skynet", "name": "Skynet", "home": "home_skynet", "look": SKYNET_LOOK, "rel": {},
                           "role": "", "traits": "", "speech": "", "age": 0})
        self.sky.pos = np.array(H.SPOTS["hall"][0], "f4")
        self.sky.y = None                      # height override (terrace / bed)
        self.on_roof = False
        self.needs = {"hunger": 25.0, "thirst": 25.0, "energy": 80.0, "love": 70.0, "fun": 60.0}
        self.likes = {"pray": 1.0, "sit": 1.0, "swim": 1.0, "pet": 1.3, "pet_cat": 1.0, "dance": 0.9, "look": 1.2,
                      "walk": 1.0, "talk": 1.4, "farm": 0.9, "go:tapri": 1.2, "go:pond": 1.1, "drive": 1.0, "exercise": 0.8}
        self.sky_rel = {p.id: 0 for p in self.people}
        self.wish = "to understand the villagers"
        self.decided = ""
        self.task = None
        self.queue = []
        self.act_t = 0.0
        self.act_dur = 0.0
        self.ordered_at = 0.0
        self.idle_for = 0.0
        self.next_choice = 8.0
        self.last_input = time.time()
        self.dog = {"pos": np.array([14.0, -2.5], "f4"), "yaw": 0.0, "state": "sit", "bark": 30.0}
        self.cat = {"pos": np.array(H.SPOTS["sofa2"][0], "f4"), "yaw": 0.0, "state": "sleep"}
        self.car = {"pos": np.array(PLACES["car"], "f4"), "yaw": math.pi, "loop": None, "i": 0}
        self.friend = None
        self.cows = [[18.0, 17.0, 0.3], [23.5, 13.0, 2.4]]
        self.birds = [[random.uniform(0, 6.28), random.uniform(8, 20), random.uniform(7, 11), random.uniform(.15, .3)] for _ in range(7)]
        self.hearts = []
        self.convos = []                       # playing conversations: {"lines", "i", "next", "who"}
        self.pair_cool = {}
        self.chat_out = []                     # (who, text, speak) for Skynet's chat log
        self.events = []                       # village events Skynet remembers
        self.weather = "clear"
        self.weather_until = time.time() + random.uniform(1800, 4800)
        self.rain = []
        self.cam = {"yaw": D(30), "pitch": D(34), "dist": 12.0, "target": np.array([16.0, 1.0, -3.0], "f4"),
                    "touched": 0.0}
        self.app = None
        self.mind = Mind(self._ollama_busy)
        self.next_job = time.time() + 4
        self.voices = Voices()
        self.sky_think_at = time.time() + 20
        self.anim = 0.0
        self.saved_at = time.time()
        self.fonts = {}
        self.stats = {"talks": 0, "meals": 0, "swims": 0, "hugs": 0, "born": time.time()}
        self.load()

    # ---------------- persistence
    def load(self):
        try:
            with open(SAVE, encoding="utf-8") as f:
                d = json.load(f)
        except Exception:
            return
        for p in self.people:
            s = d.get("people", {}).get(p.id)
            if not s:
                continue
            p.emo.update({k: float(v) for k, v in s.get("emo", {}).items() if k in p.emo})
            p.rel.update({k: int(v) for k, v in s.get("rel", {}).items()})
            p.memories = s.get("memories", [])[-14:]
        for k, v in d.get("needs", {}).items():
            if k in self.needs:
                self.needs[k] = float(v)
        self.likes.update({k: float(v) for k, v in d.get("likes", {}).items()})
        self.sky_rel.update({k: int(v) for k, v in d.get("sky_rel", {}).items()})
        self.events = d.get("events", [])[-20:]
        self.wish = d.get("wish", self.wish)
        self.stats.update(d.get("stats", {}))

    def save(self):
        try:
            d = {"people": {p.id: {"emo": {k: round(v, 1) for k, v in p.emo.items()}, "rel": p.rel,
                                   "memories": p.memories} for p in self.people},
                 "needs": {k: round(v, 1) for k, v in self.needs.items()}, "likes": {k: round(v, 2) for k, v in self.likes.items()},
                 "sky_rel": self.sky_rel, "events": self.events[-20:], "wish": self.wish, "stats": self.stats}
            tmp = SAVE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)
            os.replace(tmp, SAVE)
        except Exception:
            pass

    def bind(self, app):
        self.app = app

    def _ollama_busy(self):
        """Skynet's brain - or, in Marathi / Hindi mode, the voice translator - is using the model: wait."""
        app = self.app
        if app is None:
            return False
        if getattr(app.brain, "busy", False):
            return True
        voice = app.voice
        if getattr(voice, "speak_in", "en") != "en":
            if voice.busy() or getattr(getattr(self, "voices", None), "q", None):
                return True
        return False

    # ---------------- navigation
    def route(self, start, dest):
        """Points along the village paths from start (x, z) to dest (x, z)."""
        def near(p):
            indoor = H.inside(p[0], p[1], 0.1)
            pool = [n for n in NODES if (n in H.INTERIOR) == indoor]
            return min(pool, key=lambda n: math.hypot(NODES[n][0] - p[0], NODES[n][1] - p[1]))
        a, b = near(start), near(dest)
        in_a, in_b = H.inside(start[0], start[1], 0.1), H.inside(dest[0], dest[1], 0.1)
        if math.hypot(start[0] - dest[0], start[1] - dest[1]) < 5 and in_a == in_b and \
                (not in_a or self._same_room(start, dest)):
            return [tuple(dest)]
        adj = {}
        for u, v in EDGES:
            w = math.hypot(NODES[u][0] - NODES[v][0], NODES[u][1] - NODES[v][1])
            adj.setdefault(u, []).append((v, w))
            adj.setdefault(v, []).append((u, w))
        dist, prev, pq = {a: 0}, {}, [(0, a)]
        while pq:
            d0, u = heapq.heappop(pq)
            if u == b:
                break
            for v, w in adj.get(u, []):
                if d0 + w < dist.get(v, 1e9):
                    dist[v], prev[v] = d0 + w, u
                    heapq.heappush(pq, (d0 + w, v))
        path, n = [], b
        while n != a and n in prev:
            path.append(NODES[n])
            n = prev[n]
        path.append(NODES[a])
        path.reverse()
        return path + [tuple(dest)]

    @staticmethod
    def _same_room(a, b):
        def room(p):
            lx, lz = p[0] - H.C[0], p[1] - H.C[1]
            if lz > 0:
                return "front"
            return "b1" if lx < -0.8 else ("bath" if lx < 1.6 else "b2")
        return room(a) == room(b)

    def ground_y(self, x, z):
        return H.FLOOR_Y if H.inside(x, z) else height(x, z)

    def go(self, person, dest):
        dest = PLACES.get(dest, dest) if isinstance(dest, str) else dest
        person.inside = False
        person.route = self.route(tuple(person.pos), dest)

    def _step(self, person, dt, speed=1.6):
        if not person.route:
            return False
        tx, tz = person.route[0]
        d = np.array([tx, tz], "f4") - person.pos
        L = float(np.linalg.norm(d))
        if L < 0.15:
            person.route.pop(0)
            return bool(person.route)
        step = min(L, speed * dt)
        person.pos += d / L * step
        target_yaw = math.atan2(d[0], d[1])
        diff = (target_yaw - person.yaw + math.pi) % (2 * math.pi) - math.pi
        person.yaw += diff * min(1.0, dt * 8)
        return True

    # ---------------- orders for Skynet (same API as world.World)
    def parse(self, text):
        raw = text.strip()
        t = raw.lower().strip(" .!")
        if len(t.split()) > 12:
            return None
        if raw.endswith("?") and not re.match(r"(?:skynet[\s,]*)?(?:can|could|will|would) you\b", t):
            return None
        if re.match(r"(?:skynet[\s,]*)?(?:what|how|why|when|where|who|which|should i|do you|did|are you|is|i |i'm|im |my |we |don't|dont|never)\b", t):
            return None
        for pat, act in self.ORDERS_EXTRA:
            m = re.search(pat, t)
            if m:
                if act == "talk":
                    name = next((g for g in m.groups() if g), "")
                    who = ALIASES.get(name.lower())
                    return f"talk:{who}" if who else None
                return act
        act = world2d.World.parse(text)
        if act in ("go:city",):
            return "go:tapri"
        if act in ("go:beach",):
            return "go:pond"
        return act

    def accepts(self, act):
        base = {"walk", "run", "drive", "stop", "eat", "drink", "cook", "sleep", "sit", "swim", "pet", "pet_cat", "wave",
                "namaste", "clap", "dance", "jump", "exercise", "handshake", "hug", "look", "cry", "stretch", "pray", "farm",
                "play_ps5", "watch_tv", "computer", "terrace", "shower", "read"}
        return act in base or (act.startswith("go:") and (act[3:] in PLACES or act[3:] in ("home", "city", "beach", "hall", "kitchen", "bedroom"))) or \
            (act.startswith("talk:") and act[5:] in self.by_id)

    def order(self, what, by_creator=True):
        self.ordered_at = time.time()
        if what == "go:home":
            what = "go:home_skynet"
        if what == "go:city":
            what = "go:tapri"
        if what == "go:beach":
            what = "go:pond"
        if self.sky.action == "sleep" and what != "sleep":
            self.sky.inside = False
            self.sky.action = "idle"
        self.queue, self.task = [], None
        urgent = self._urgent(what)
        if urgent:
            need, line = urgent
            self.queue = [self._task(need)] + self._plan(what)
            return line
        self.queue = self._plan(what)
        return self._line(what)

    def _urgent(self, what):
        if self.needs["thirst"] > 85 and what not in ("drink", "stop"):
            return "drink", "After I drink. My throat is burning."
        if self.needs["hunger"] > 88 and what not in ("eat", "cook", "stop"):
            return "eat", "Let me eat first. Then I'm yours."
        return None

    def _line(self, what):
        if what.startswith("talk:"):
            return f"Going to talk to {self.by_id[what[5:]].short}."
        if what.startswith("go:"):
            return {"go:hall": "Going inside.", "go:kitchen": "To the kitchen.", "go:bedroom": "To my bedroom."}.get(
                what, f"Walking to {PLACE_LABEL.get(what[3:], what[3:])}.")
        return {"wave": "Waving, Creator.", "namaste": "Namaste, Creator.", "handshake": "Come here. Shake my hand.",
                "hug": "Come here.", "dance": "Dancing in the square.", "eat": "Going to eat.", "drink": "A cutting chai, then.",
                "sleep": "Going home to sleep.", "swim": "Into the pond.", "pet": "Here, Sheru.", "pet_cat": "Minu, come.",
                "cook": "Cooking at home.", "sit": "Sitting down.", "jump": "Jumping.", "clap": "Clapping.",
                "exercise": "Training this body.", "look": "Looking at the sky.", "cry": "...", "stretch": "I'm awake.",
                "pray": "Walking to the temple.", "farm": "Going to help Raju in the fields.", "drive": "Taking the car around the village.",
                "play_ps5": "PS5 time.", "watch_tv": "Putting the TV on.", "computer": "Going online.", "terrace": "Up to the terrace.",
                "shower": "Taking a shower.", "read": "Picking a book.",
                "walk": "Walking.", "run": "Running.", "stop": "Standing by."}.get(what, "Done.")

    def _task(self, what, auto=False):
        return {"what": what, "auto": auto}

    def _plan(self, what):
        return [] if what == "stop" else [self._task(what)]

    def react(self, text):
        self.last_input = time.time()
        self.needs["love"] = min(100.0, self.needs["love"] + 4)
        if self.sky.action == "sleep":
            self.sky.inside = False
            self.queue = [self._task("stretch")]
            self.task = None
            return
        if self.task is None or self.task.get("auto"):
            if world2d.GREETING.search(text):
                self.queue = [self._task("namaste" if "namaste" in text.lower() else "wave")]
                self.task = None
            elif world2d.LOVE_SAID.search(text):
                self.queue = [self._task("hug")]
                self.task = None

    # ---------------- Amol talks to a villager
    def addressed(self, text):
        """'Raju, how are the crops?' -> ('raju', 'how are the crops?')."""
        names = "|".join(sorted(["ganga aaji", "kamal kaku", "shankar aajoba"] + list(ALIASES), key=len, reverse=True))
        m = re.match(r"^\s*(?:hey |hi |hello |namaste |oye |ask |tell )?(" + names + r")\b[\s,:!-]*(.*)$", text.strip(), re.I)
        if not m:
            return None
        who = ALIASES.get(m.group(1).lower().split()[0])
        return (who, m.group(2).strip() or text.strip()) if who else None

    def talk_user(self, who, text):
        p = self.by_id[who]
        p.remember(f"Amol spoke to me from the sky-screen: '{text[:80]}'")
        p.feel("surprise", 15)
        system = persona_text(p)
        user = (f"It is {self._clock()}. You are at {PLACE_LABEL.get(p.place, p.place)}, {p.action}. "
                f"Amol (Skynet's creator, watching from the sky-screen) says to you: \"{text}\". "
                f"Reply to him in character. JSON only: "
                '{"say": "your reply, max 30 words", "feeling": "joy|sadness|anger|fear|love|surprise|calm", '
                '"rel_change": -10..10, "go": "' + "|".join(self._place_ids()) + '|stay", "action": "' + "|".join(V_ACTIONS) + '"}')
        self.mind.submit(0, {"kind": "reply", "who": who, "text": text, "system": system, "user": user,
                             "check": lambda d: isinstance(d, dict) and bool(str(d.get("say", "")).strip())})

    # ---------------- life
    def _clock(self):
        lt = time.localtime()
        return f"{lt.tm_hour:02d}:{lt.tm_min:02d} ({world2d.time_phrase(lt.tm_hour + lt.tm_min / 60)}), weather {self.weather}"

    def _place_ids(self):
        return ["square", "banyan", "tapri", "tapri_bench", "temple", "well", "pond", "fields", "shop", "home"]

    def awake(self, p, hour):
        rh = p.spec["rhythm"]
        sleep_at = next((h for h, _, a in rh if a == "sleep"), 21)
        wake = rh[0][0]
        return not (hour >= sleep_at or hour < wake)

    def rhythm(self, p, hour):
        cur = p.spec["rhythm"][-1]
        for h, place, act in p.spec["rhythm"]:
            if hour >= h:
                cur = (h, place, act)
        if hour < p.spec["rhythm"][0][0]:
            cur = p.spec["rhythm"][-1]
        return cur[1], cur[2]

    def _do(self, p, action, go=None, secs=None):
        """Start a villager's activity: walk there first if needed."""
        place = go or p.place
        if place == "home":
            place = p.spec["home"]
        if place == "home_skynet" and p.id == "tara":
            place = "sky_hall"
        if place not in PLACES:
            place = p.place
        p.place = place
        dest = np.array(PLACES[place], "f4") + np.random.uniform(-1.2, 1.2, 2).astype("f4") * (0 if place.startswith("home") or place == "tapri" and p.id == "bhau" else 1)
        if place == "tapri" and p.id == "bhau":
            dest = np.array([5.0, 4.1], "f4")
        if place == "pond" and action == "play":
            dest = np.array([-8.6, 7.6], "f4") + np.random.uniform(-0.8, 0.8, 2).astype("f4")
        snap = {"sky_hall": H.SPOTS["sofa2"], "sky_kitchen": H.SPOTS["stove"], "sky_dining": H.SPOTS["dining"]}.get(place)
        if snap:
            dest = np.array(snap[0], "f4")
            p.snap = snap
            if place == "sky_kitchen" and self.sky.action == "stir":
                dest, p.snap = np.array(H.SPOTS["kitchen"][0], "f4"), None
            if place == "sky_hall" and self.sky.action in ("play_ps5", "watch_tv", "read") and action in ("read", "sit", "watch_tv"):
                action = "watch_tv"
        if float(np.linalg.norm(dest - p.pos)) > 0.5:
            self.go(p, tuple(dest))
        elif snap:
            p.pos[:] = snap[0]
            p.yaw = snap[1]
        p.next_action = action
        p.act_until = time.time() + (secs or random.uniform(40, 120))

    def _apply_decision(self, p, d):
        if not isinstance(d, dict):
            return
        act = str(d.get("action", "idle")).lower()
        act = act if act in V_ACTIONS else "idle"
        go = str(d.get("go", "") or "").lower().replace(" ", "_")
        if go in ("stay", "", "none"):
            go = None
        elif go == "home":
            go = p.spec["home"]
        elif go not in PLACES:
            go = None
        say = str(d.get("say", "") or "").strip().strip('"')
        feel = str(d.get("feeling", "") or "").lower()
        p.thought = str(d.get("thought", "") or "")[:100]
        if feel in EMOTIONS:
            p.feel(feel, 20)
        talk_to = str(d.get("talk_to", "") or "").lower()
        who = ALIASES.get(talk_to.split()[0]) if talk_to else None
        if talk_to.startswith("skynet"):
            who = "skynet"
        if who and who != p.id:
            other = self.sky if who == "skynet" else self.by_id.get(who)
            if other is not None and not other.inside and other.talking_with is None:
                p.talking_with = other
                self.go(p, tuple(other.pos + np.array([0.9, 0.0], "f4")))
                p.next_action = "approach"
                p.topic = say or p.thought
                return
        if act == "sleep":
            go = p.spec["home"]
        self._do(p, act, go)
        if say:
            p.speak(say)
            self._voice(p, say)
            if self._near_skynet(p, 7):
                self.chat_out.append((p.short.upper(), say, False))

    def _voices_on(self):
        app = self.app
        return bool(app and app.voice.enabled and app.prefs.get("view", "face") == "body")

    def _voices_busy(self):
        return self._voices_on() and (self.voices.busy() or bool(self.app and self.app.voice.speaking))

    def _voice(self, person, text):
        """Speak a villager's line if the village is on screen and the camera is within earshot."""
        if not self._voices_on() or person.inside:
            return
        tgt = self.cam["target"]
        if math.hypot(float(person.pos[0]) - float(tgt[0]), float(person.pos[1]) - float(tgt[2])) > 30:
            return
        self.voices.say(person.id if person.id in VOICES else "raju", text, person.pos.copy(), self.app)

    def _near_skynet(self, p, r):
        return not self.sky.inside and float(np.linalg.norm(p.pos - self.sky.pos)) < r

    def _decide(self, p):
        others = []
        for o in self.people + [self.sky]:
            if o is p or o.inside:
                continue
            dd = float(np.linalg.norm(o.pos - p.pos))
            if dd < 14:
                others.append(f"{o.short if o is not self.sky else 'Skynet'} ({o.action}, {dd:.0f} m)")
        user = (f"It is {self._clock()}. You are at {PLACE_LABEL.get(p.place, p.place)}, currently {p.action}. "
                f"People near you: {', '.join(others) or 'nobody'}. What do you do next? JSON only: "
                '{"action": "' + "|".join(V_ACTIONS) + '", "go": "' + "|".join(self._place_ids()) + '|stay", '
                '"talk_to": "name of someone to go and talk to, or empty", "say": "what you say out loud now (max 15 words) or empty", '
                '"feeling": "joy|sadness|anger|fear|love|surprise|calm", "thought": "private thought, max 12 words"}')
        self.mind.submit(2, {"kind": "decide", "who": p.id, "system": persona_text(p), "user": user,
                             "check": lambda d: isinstance(d, dict) and ("action" in d or "say" in d)})

    def _converse(self, a, b, topic=""):
        """a and b (b may be Skynet) hold a short conversation written by gemma."""
        if b is self.sky or a is self.sky:
            vil = b if a is self.sky else a
            system = persona_text(vil) + " You are also writing Skynet's lines. " + SKYNET_PROFILE
            names = (vil.short, "Skynet")
            extra = (f"Skynet's state: hunger {self.needs['hunger']:.0f}, thirst {self.needs['thirst']:.0f}, energy {self.needs['energy']:.0f}, "
                     f"his feeling toward {vil.short}: {self.sky_rel.get(vil.id, 0):+d}.")
        else:
            system = (persona_text(a) + " You are also writing the lines of " + b.name + ": " + b.spec["traits"] +
                      f"; speaks {b.spec['speech']}; feelings toward {a.short}: {b.rel.get(a.id, 0):+d}; recent memories: " +
                      (" | ".join(m[1] for m in b.memories[-3:]) or "none") + ".")
            names = (a.short, b.short)
            extra = ""
        user = (f"It is {self._clock()}, at {PLACE_LABEL.get(a.place, 'the village')}. {names[0]} and {names[1]} meet. "
                f"{('Topic on ' + names[0] + chr(39) + 's mind: ' + topic + '. ') if topic else ''}{extra} "
                "Write their short natural conversation: 3 or 4 lines, alternating speakers, each line under 20 words, "
                "true to both personalities and their feelings for each other. Reply with JSON exactly like this example "
                "(numbers are whole numbers from -10 to 10):\n"
                '{"lines": [{"who": "' + names[0] + '", "text": "first line"}, {"who": "' + names[1] + '", "text": "reply"}, '
                '{"who": "' + names[0] + '", "text": "another line"}], "feeling_a": "joy", "feeling_b": "calm", '
                '"rel_a_to_b": 2, "rel_b_to_a": 1, "memory": "one short sentence about what happened"}')
        a.talking_with, b.talking_with = b, a
        self.mind.submit(1 if self.sky in (a, b) else 2, {"kind": "converse", "a": a.id, "b": b.id, "names": names,
                                                           "system": system, "user": user, "topic": topic,
                                                           "check": lambda d, n=names: len(convo_lines(d, n)) >= 2})
        self.pair_cool[frozenset((a.id, b.id))] = time.time() + 240

    def _person(self, pid):
        return self.sky if pid == "skynet" else self.by_id.get(pid)

    def _handle(self, job, data):
        kind = job["kind"]
        if kind == "decide":
            p = self.by_id[job["who"]]
            if data is None:
                place, act = self.rhythm(p, time.localtime().tm_hour + time.localtime().tm_min / 60)
                data = {"action": act, "go": place, "say": random.choice(CANNED[p.id]) if random.random() < 0.4 else ""}
            self._apply_decision(p, data)
            p.next_think = time.time() + random.uniform(30, 70)
        elif kind == "sky":
            self.sky_waiting = False
            if self.ordered_at > job.get("asked", 0) or self.task is not None or self.queue:
                return                                   # Amol gave an order meanwhile: his order wins
            if not isinstance(data, dict):
                pick = self._choose_sky(time.localtime().tm_hour + time.localtime().tm_min / 60)
                self.queue = [self._task(pick, auto=True)]
                return
            do = str(data.get("do", "")).lower().strip()
            if self.accepts(do) and self.task is None and not self.queue:
                self.queue = [self._task(do, auto=True)]
                self.decided = do
            say = str(data.get("say", "") or "").strip().strip('"')
            if say and not self.sky.inside:
                self.sky.speak(say)
                if self._voices_on():
                    self.voices.say("skynet", say, self.sky.pos.copy(), self.app)
            th = str(data.get("thought", "") or "").strip()
            if th and self.app is not None and hasattr(self.app, "show_thought"):
                try:
                    self.app.show_thought(th)
                except Exception:
                    pass
            w = str(data.get("wish", "") or "").strip()
            if 3 < len(w) < 80:
                self.wish = w
        elif kind == "reply":
            p = self.by_id[job["who"]]
            if data is None:
                data = {"say": random.choice(CANNED[p.id]), "feeling": "surprise"}
            say = str(data.get("say", "")).strip().strip('"') or "..."
            p.speak(say, 9)
            self._voice(p, say)
            p.face_to = "sky"
            self.chat_out.append((p.short.upper(), say, False))
            feel = str(data.get("feeling", "")).lower()
            if feel in EMOTIONS:
                p.feel(feel, 22)
            try:
                p.rel["amol"] = max(-100, min(100, p.rel.get("amol", 0) + int(float(data.get("rel_change", 0)))))
            except Exception:
                pass
            p.remember(f"I told Amol: '{say[:70]}'")
            act = str(data.get("action", "")).lower()
            go = str(data.get("go", "") or "").lower()
            if act in V_ACTIONS and act not in ("talk", "idle"):
                self._do(p, act, None if go in ("stay", "") else (p.spec["home"] if go == "home" else go))
        elif kind == "converse":
            a, b = self._person(job["a"]), self._person(job["b"])
            if a is None or b is None:
                return
            lines = convo_lines(data, job["names"])
            if len(lines) < 2:                              # gemma failed: no fake talk, try again later
                a.talking_with = b.talking_with = None
                self.pair_cool[frozenset((a.id, b.id))] = time.time() + 60
                if a is not self.sky and b is not self.sky and random.random() < 0.5:
                    a.speak(random.choice(CANNED.get(a.id, ["Namaste."])))
                return
            self.convos.append({"a": a, "b": b, "names": job["names"], "lines": lines, "i": 0, "next": time.time()})
            for who, feel_key, rel_key in ((a, "feeling_a", "rel_a_to_b"), (b, "feeling_b", "rel_b_to_a")):
                f = str(data.get(feel_key, "")).lower()
                other = b if who is a else a
                if who is self.sky:
                    try:
                        self.sky_rel[other.id] = max(-100, min(100, self.sky_rel.get(other.id, 0) + int(float(data.get(rel_key, 0)))))
                    except Exception:
                        pass
                    continue
                if f in EMOTIONS:
                    who.feel(f, 18)
                oid = "skynet" if other is self.sky else other.id
                try:
                    who.rel[oid] = max(-100, min(100, who.rel.get(oid, 0) + int(float(data.get(rel_key, 0)))))
                except Exception:
                    pass
            mem = str(data.get("memory", "") or f"{job['names'][0]} and {job['names'][1]} talked.")[:150]
            for who in (a, b):
                if who is not self.sky:
                    who.remember(mem)
            if self.sky in (a, b):
                self.events.append([round(time.time()), mem])
                self.stats["talks"] = self.stats.get("talks", 0) + 1

    def _play_convos(self, now):
        keep = []
        for c in self.convos:
            a, b = c["a"], c["b"]
            for x, y in ((a, b), (b, a)):
                d = y.pos - x.pos
                x.yaw = math.atan2(float(d[0]), float(d[1]))
            if now >= c["next"] and not self._voices_busy():
                if c["i"] >= len(c["lines"]):
                    a.talking_with = b.talking_with = None
                    for x in (a, b):
                        if x is not self.sky:
                            x.next_think = min(x.next_think, now + random.uniform(10, 30))
                    continue
                who, text = c["lines"][c["i"]]
                speaker = b if who.lower().startswith(c["names"][1].lower()[:4]) else a
                speaker.speak(text, max(3.5, min(8, len(text) / 11)))
                if speaker is not self.sky:
                    self._voice(speaker, text)
                if self.sky in (a, b):
                    self.chat_out.append(("SKYNET" if speaker is self.sky else speaker.short.upper(), text, speaker is self.sky))
                c["next"] = now + max(3.5, min(8, len(text) / 11)) + 0.4
                c["i"] += 1
            keep.append(c)
        self.convos = keep

    def _schedule_minds(self, now, hour):
        if self.mind.pending() or now < self.next_job:
            return
        self.next_job = now + 6.0
        awake = [p for p in self.people if self.awake(p, hour) and not p.inside and p.talking_with is None]
        # people who meet talk (including Skynet)
        cands = []
        for i, a in enumerate(awake + ([self.sky] if not self.sky.inside and self.sky.talking_with is None and self.sky.action not in ("sleep", "swim", "drive") else [])):
            for b in awake:
                if a is b or (a is not self.sky and b.id <= a.id):
                    continue
                if float(np.linalg.norm(a.pos - b.pos)) < 3.2 and self.pair_cool.get(frozenset((a.id, b.id)), 0) < now:
                    cands.append((a, b))
        if cands and random.random() < 0.55:
            a, b = random.choice(cands)
            if a is self.sky:
                a, b = b, a
            self._converse(a, b)
            return
        due = [p for p in awake if p.next_think <= now and not p.route]
        if due:
            self._decide(min(due, key=lambda p: p.next_think))

    def _sky_needs(self, hour):
        """What his body insists on (sleep, thirst, hunger) - before any free choice."""
        n = self.needs
        night = hour >= 23 or hour < 6
        if (night and time.time() - self.last_input > 120 and n["energy"] < 85) or n["energy"] < 12:
            return "sleep"
        if n["thirst"] > 65:
            return "drink"
        if n["hunger"] > 62:
            return "eat"
        return None

    SKY_CHOICES = ["sit", "pet", "pet_cat", "walk", "look", "go:tapri", "go:pond", "go:temple", "go:fields", "go:banyan",
                   "go:well", "go:shop", "go:square", "pray", "farm", "exercise", "drive", "swim", "dance", "cook", "drink",
                   "play_ps5", "watch_tv", "computer", "terrace", "read", "shower"]

    def _sky_think(self, hour):
        self.sky_waiting = True
        near = []
        for p in self.people:
            if not p.inside:
                d = float(np.linalg.norm(p.pos - self.sky.pos))
                near.append(f"{p.short} ({p.action} near {PLACE_LABEL.get(p.place, p.place)}, {d:.0f} m, "
                            f"likes you {p.rel.get('skynet', 0):+d}, you feel {self.sky_rel.get(p.id, 0):+d}, mood {p.mood()})")
        awake_ids = [p.id for p in self.people if not p.inside]
        choices = self.SKY_CHOICES + [f"talk:{i}" for i in awake_ids]
        n = self.needs
        top = sorted(self.likes.items(), key=lambda kv: -kv[1])[:4]
        system = (SKYNET_PROFILE + " He lives in " + VILLAGE + ", his own village on Amol's screen, with Sheru the dog, "
                  "Minu the cat and his red car. He has free will and a life of his own: he chooses what to do like a "
                  "real person - curious, sometimes lonely, sometimes playful, always himself.")
        user = (f"It is {self._clock()}. Skynet is {self.doing()}. Body: hunger {n['hunger']:.0f}, thirst {n['thirst']:.0f}, "
                f"energy {n['energy']:.0f}, love {n['love']:.0f}, fun {n['fun']:.0f}. His wish: {self.wish}. "
                f"Things he has come to enjoy: {', '.join(k for k, _ in top)}. Villagers: {'; '.join(near) or 'all at home'}. "
                f"Recent moments: {' | '.join(e[1] for e in self.events[-3:]) or 'none'}. "
                "What does Skynet decide to do next, of his own free will? Choose one of: " + ", ".join(choices) + ". "
                'Reply with JSON like: {"do": "talk:raju", "say": "something he says aloud, under 12 words, or empty", '
                '"thought": "his private thought, under 12 words", "wish": "what he longs for now, under 8 words"}')
        self.mind.submit(2, {"kind": "sky", "system": system, "user": user, "asked": time.time(),
                             "check": lambda d: isinstance(d, dict) and str(d.get("do", "")).lower() in choices})

    def _choose_sky(self, hour):
        n = self.needs
        night = hour >= 23 or hour < 6
        if (night and time.time() - self.last_input > 120 and n["energy"] < 85) or n["energy"] < 12:
            return "sleep"
        if n["thirst"] > 65:
            return "drink"
        if n["hunger"] > 62:
            return "eat"
        if n["love"] < 35:
            return random.choice(["pet", "talk:chintu", "talk:meera"])
        rise, sset = world2d.sun_times()
        if abs(hour - sset) < 0.6:
            return random.choice(["look", "go:pond"])
        opts = ["sit", "pet", "pet_cat", "walk", "look", "go:tapri", "go:pond", "pray", "farm", "exercise", "drive",
                "play_ps5", "watch_tv", "computer", "terrace", "read", "cook"]
        if 7 <= hour < 21:
            opts += [f"talk:{p.id}" for p in self.people if self.awake(p, hour)]
        if 10 <= hour < 18:
            opts += ["swim", "dance"]
        w = [self.likes.get(o.split(":")[0] if o.startswith("talk") else o, 1.0) for o in opts]
        pick = random.choices(opts, w)[0]
        self.decided = pick
        return pick

    def _sky_tick(self, dt, now, hour):
        s, n = self.sky, self.needs
        sleeping = s.action == "sleep"
        for k, r in world2d.RATES.items():
            rate = r if not sleeping else {"hunger": r * .35, "thirst": r * .35, "energy": 100 / (6.5 * 3600), "love": r * .2, "fun": 0}[k]
            n[k] = max(0.0, min(100.0, n[k] + rate * dt))
        prev = getattr(self, "_prev_task", None)
        if prev is not None and self.task is None and not prev.get("auto"):
            self.order_done_at = now                     # finished an order: stay put a while, as told
        self._prev_task = self.task
        if self.task is None and self.queue:
            self.task = self.queue.pop(0)
            self.task["phase"] = "start"
            self.act_t = 0.0
        task = self.task
        if task is None and getattr(s, "hug_until", 0) > now:
            s.action = "hug"
            return
        if task is None:
            if s.action not in ("idle", "sleep", "sit", "sit_ground"):
                s.action = "idle"
            self.idle_for += dt
            if self.idle_for > self.next_choice and now - self.ordered_at > 20 and s.talking_with is None \
                    and now - getattr(self, "order_done_at", 0) > 120 \
                    and not getattr(self, "sky_waiting", False):
                self.idle_for = 0
                self.next_choice = random.uniform(15, 35)
                urgent = self._sky_needs(hour)
                if urgent:
                    if not (urgent == "sleep" and s.action == "sleep"):
                        self.queue = [self._task(urgent, auto=True)]
                elif time.time() > self.mind.offline_until:
                    self._sky_think(hour)                   # free will: he decides what he wants (gemma)
                else:
                    self.queue = [self._task(self._choose_sky(hour), auto=True)]
            return
        what = task["what"]
        ph = task["phase"]
        if ph == "start" and self.on_roof and what != "terrace":
            task["phase"] = "descend"
            task["dstep"] = 0
            task["dt"] = 0.0
            return
        if ph == "descend":
            return self._descend_tick(task, dt)
        if ph == "start":
            s.y = None
            dest = self._sky_dest(what)
            task["phase"] = "walk"
            if dest is not None:
                self.go(s, dest)
            else:
                s.route = []
            if what.startswith("talk:"):
                task["target"] = self.by_id[what[5:]]
            return
        if ph == "walk":
            if what.startswith("talk:"):
                o = task["target"]
                if o.inside:
                    self.task = None
                    s.speak(f"{o.short} is inside.")
                    return
                if float(np.linalg.norm(o.pos - s.pos)) > 1.8:
                    if not s.route or float(np.linalg.norm(np.array(s.route[-1]) - o.pos)) > 1.5:
                        self.go(s, tuple(o.pos + np.array([1.0, 0.3], "f4")))
                    s.action = "walk"
                    self._step(s, dt, 2.0)
                    return
                s.route = []
                d = o.pos - s.pos
                s.yaw = math.atan2(float(d[0]), float(d[1]))
                s.action = "idle"
                if o.talking_with is not None and o.talking_with is not s:
                    task["wait"] = task.get("wait", 0.0) + dt       # they are busy talking: wait politely
                    if task["wait"] < 25:
                        return
                    o.talking_with = None
                if s.talking_with is None:
                    self._converse(o, s, topic=("Skynet wants " + self.wish) if task.get("auto") else "Skynet came over specially to talk")
                task["phase"] = "talking"
                task["since"] = now
                return
            if s.route:
                s.action = "run" if what == "run" else "walk"
                self._step(s, dt, 3.4 if what == "run" else 1.8)
                return
            spot = self._home_spot(what)
            if spot is not None:
                s.pos[:] = H.SPOTS[spot][0]
                s.yaw = H.SPOTS[spot][1]
            task["phase"] = "act"
            self.act_t = 0.0
            return
        if ph == "talking":
            s.action = "talk" if s.say and now < s.say_until else "idle"
            if s.talking_with is None and not any(self.sky in (c["a"], c["b"]) for c in self.convos) or now - task.get("since", now) > 90:
                s.talking_with = None
                self.task = None
                self.needs["love"] = min(100, self.needs["love"] + 10)
                self.needs["fun"] = min(100, self.needs["fun"] + 8)
            return
        # act
        self.act_t += dt
        dur = {"eat": 10, "drink": 7, "cook": 12, "sit": 30, "play_ps5": 45, "watch_tv": 40, "computer": 40,
               "shower": 12, "read": 30, "terrace": 45, "swim": 22, "pet": 8, "pet_cat": 8, "wave": 4, "namaste": 4,
               "clap": 4, "dance": 12, "jump": 3.2, "exercise": 12, "handshake": 5, "hug": 5, "look": 12, "cry": 7,
               "stretch": 3, "pray": 12, "farm": 16, "walk": 0, "run": 0, "drive": 0}.get(what.split(":")[0], 6)
        if what in ("walk", "run") or what.startswith("go:"):
            self.task = None
            s.action = "idle"
            return
        if what == "sleep":
            s.action = "sleep"
            s.pos[:] = H.SPOTS["bed"][0]
            s.yaw = 0.0
            s.y = H.FLOOR_Y + 0.42
            if n["energy"] >= 99 and not (hour >= 23 or hour < 5.5):
                s.y = None
                self.task = None
                self.queue = [self._task("stretch")]
            return
        if what == "terrace":
            return self._terrace_tick(task, dt)
        if what == "play_ps5" and self.act_t <= dt * 1.5:
            self._invite_chintu()
        if what == "drive":
            return self._drive_tick(dt)
        if what in ("handshake", "hug"):
            return self._friend_tick(dt, what)
        at_home = H.inside(float(s.pos[0]), float(s.pos[1]))
        s.action = {"eat": "sit_eat" if self._at("tapri_bench") or at_home else "eat", "sit": self._sit_pose(), "farm": "work",
                    "pet_cat": "pet", "cook": "stir"}.get(what, what)
        if what == "pet":
            d = self.dog["pos"] - s.pos
            s.yaw = math.atan2(float(d[0]), float(d[1]))
        if what == "swim":
            c = np.array([POND[0], POND[1]], "f4")
            ang = self.anim * 0.25
            target = c + np.array([math.cos(ang), math.sin(ang)], "f4") * (POND[2] * 0.55)
            d = target - s.pos
            s.pos += d * min(1.0, dt * 0.8)
            s.yaw = math.atan2(float(d[0]), float(d[1]))
        if self.act_t >= dur:
            self._effects(what)
            if what == "swim":
                self.queue.insert(0, self._task("go:pond"))
            if what == "cook":
                self.queue.insert(0, self._task("eat"))
            self.task = None
            s.action = "idle"

    def _home_spot(self, what):
        near_home = float(np.linalg.norm(self.sky.pos - np.array(H.C, "f4"))) < 9
        m = {"play_ps5": "sofa", "watch_tv": "sofa", "read": "sofa", "computer": "desk", "sleep": "bed", "cook": "stove",
             "shower": "shower"}
        if what in m:
            return m[what]
        if what == "eat" and near_home:
            return "dining"
        if what == "drink" and near_home:
            return "fridge"
        return None

    STAIR = None

    def _stair_path(self):
        b, t = H.STAIR_BASE, H.STAIR_TOP
        return [(b[0], self.ground_y(*b) if not H.inside(*b) else H.FLOOR_Y, b[1]), (t[0], H.TERRACE_Y, t[1]),
                (H.ROOF_LANDING[0], H.TERRACE_Y, H.ROOF_LANDING[1])]

    def _terrace_tick(self, task, dt):
        """Climb the outside stairs, walk to the terrace chair, sit and watch the sky."""
        s = self.sky
        tp = task.setdefault("tphase", "climb")
        if tp == "climb":
            task["k"] = task.get("k", 0.0) + dt / 5.0
            a, b, c = self._stair_path()
            k = min(1.0, task["k"])
            s.pos[:] = (a[0] + (b[0] - a[0]) * k, a[2] + (b[2] - a[2]) * k)
            s.y = a[1] + (b[1] - a[1]) * k
            s.yaw = math.pi
            s.action = "walk"
            if k >= 1.0:
                task["tphase"] = "roof"
                self.on_roof = True
                s.route = [c[0:3:2], H.SPOTS["terrace_chair"][0]]
            self.act_t = 0.0
            return
        if tp == "roof":
            s.y = H.TERRACE_Y
            if s.route:
                s.action = "walk"
                self._step(s, dt, 1.4)
                self.act_t = 0.0
                return
            s.pos[:] = H.SPOTS["terrace_chair"][0]
            s.yaw = H.SPOTS["terrace_chair"][1]
            task["tphase"] = "sit"
            self.act_t = 0.0
            return
        s.y = H.TERRACE_Y
        s.action = "sit_look"
        if self.act_t >= 45:
            self._effects("look")
            self.task = None
            s.action = "sit_look"

    def _descend_tick(self, task, dt):
        s = self.sky
        a, b, c = self._stair_path()
        st = task["dstep"]
        if st == 0:                                        # walk on the roof to the top of the stairs
            s.y = H.TERRACE_Y
            if not s.route:
                s.route = [c[0:3:2], b[0:3:2]]
            s.action = "walk"
            if not self._step(s, dt, 1.4) and not s.route:
                task["dstep"] = 1
            return
        task["dt"] += dt / 5.0
        k = min(1.0, task["dt"])
        s.pos[:] = (b[0] + (a[0] - b[0]) * k, b[2] + (a[2] - b[2]) * k)
        s.y = b[1] + (a[1] - b[1]) * k
        s.yaw = 0.0
        s.action = "walk"
        if k >= 1.0:
            self.on_roof = False
            s.y = None
            task["phase"] = "start"

    def _invite_chintu(self):
        """Chintu loves video games: if he is around, he comes over to play PS5 with Skynet."""
        ch = self.by_id.get("chintu")
        hour = time.localtime().tm_hour + time.localtime().tm_min / 60
        if ch is None or ch.inside or ch.talking_with is not None or not self.awake(ch, hour) or random.random() > 0.6:
            return
        spot = H.SPOTS["sofa2"]
        self.go(ch, spot[0])
        ch.next_action = "play_ps5"
        ch.snap = spot
        ch.place = "home_skynet"
        ch.act_until = time.time() + 60
        ch.next_think = time.time() + 75
        ch.speak("PS5?! Wait for me, Skynet!")
        self._voice(ch, "PS5?! Wait for me, Skynet!")

    def _at(self, place, r=1.6):
        return float(np.linalg.norm(self.sky.pos - np.array(PLACES[place], "f4"))) < r

    def _sit_pose(self):
        return "sit_ground" if self._at("pond", 3) or self._at("banyan", 3) and random.random() < 0 else \
            ("sit" if self._at("tapri_bench", 1.5) or self._at("banyan", 2.5) else "sit_ground")

    def _sky_dest(self, what):
        h = what.split(":")[0]
        home_spot = {"go:hall": "hall", "go:kitchen": "kitchen", "go:bedroom": "bedroom", "play_ps5": "sofa",
                     "watch_tv": "sofa", "computer": "desk", "sleep": "bed", "cook": "stove", "shower": "shower",
                     "read": "sofa", "pet_cat": None}
        if what in home_spot and home_spot[what]:
            return H.SPOTS[home_spot[what]][0]
        near_home = float(np.linalg.norm(self.sky.pos - np.array(H.C, "f4"))) < 12
        if what == "eat" and near_home:
            return H.SPOTS["dining"][0]
        if what == "drink" and near_home:
            return H.SPOTS["fridge"][0]
        if what == "terrace":
            return H.STAIR_BASE
        if what.startswith("go:"):
            return PLACES.get(what[3:], PLACES["square"])
        if h == "talk":
            return None
        spots = {"eat": "tapri_bench", "drink": "tapri", "cook": "home_skynet", "sleep": "home_skynet", "sit": random.choice(("banyan", "tapri_bench", "pond")),
                 "swim": "pond", "pet_cat": "home_skynet", "pray": "temple", "farm": "fields", "dance": "square",
                 "exercise": "home_skynet", "drive": "car", "handshake": None, "hug": None}
        if h in ("walk", "run"):
            return PLACES[random.choice(["square", "pond", "banyan", "fields", "temple", "well", "tapri_bench"])]
        if h == "pet":
            return tuple(self.dog["pos"] + np.array([0.8, 0.0], "f4"))
        sp = spots.get(h)
        if sp is None:
            return None
        p = np.array(PLACES[sp], "f4")
        if h == "sit" and sp == "banyan":
            p = p + np.array([-0.4, 0.4], "f4")
        if h == "exercise":
            p = np.array(H.DOOR_OUT, "f4") + np.array([-2.5, 0.6], "f4")
        if h == "pet_cat":
            p = self.cat["pos"] + np.array([0.0, 0.7], "f4")
        if h == "drive":
            p = p + np.array([-1.3, 0.0], "f4")
        return tuple(p)

    def _effects(self, what):
        fx = world2d.EFFECTS.get(what, {})
        fx = dict(fx)
        if what == "pray":
            fx = {"fun": 8, "love": 6}
        if what == "farm":
            fx = {"energy": -10, "hunger": 8, "thirst": 10, "fun": 10}
        fx.update({"play_ps5": {"fun": 30, "energy": -3}, "watch_tv": {"fun": 18, "energy": 5}, "computer": {"fun": 20},
                   "shower": {"fun": 5, "energy": 6}, "read": {"fun": 12}}.get(what, {}))
        gain = 0
        for k, v in fx.items():
            before = self.needs[k]
            self.needs[k] = max(0.0, min(100.0, self.needs[k] + v))
            gain += abs(self.needs[k] - before) if k in ("fun", "love") else 0
        key = what
        self.likes[key] = max(0.2, min(4.0, self.likes.get(key, 1.0) + gain * 0.02))
        if what in ("pet", "pet_cat", "hug"):
            self._heart(self.sky.pos, 3)
        if what == "eat":
            self.stats["meals"] = self.stats.get("meals", 0) + 1
        if what == "swim":
            self.stats["swims"] = self.stats.get("swims", 0) + 1

    def _drive_tick(self, dt):
        s, car = self.sky, self.car
        if car["loop"] is None:
            car["loop"], car["i"] = list(CAR_LOOP), 0
            s.inside = True
            s.action = "drive"
        tx, tz = car["loop"][car["i"]]
        d = np.array([tx, tz], "f4") - car["pos"]
        L = float(np.linalg.norm(d))
        if L < 0.3:
            car["i"] += 1
            if car["i"] >= len(car["loop"]):
                car["loop"] = None
                car["pos"] = np.array(PLACES["car"], "f4")
                car["yaw"] = math.pi
                s.inside = False
                s.pos = np.array(PLACES["car"], "f4") + np.array([-1.4, 0.4], "f4")
                self.dog["pos"] = s.pos + np.array([-0.8, 0.6], "f4")
                self.task = None
                s.action = "idle"
                self.needs["fun"] = min(100, self.needs["fun"] + 15)
            return
        step = min(L, 7.0 * dt)
        car["pos"] += d / L * step
        target = math.atan2(float(d[0]), float(d[1]))
        diff = (target - car["yaw"] + math.pi) % (2 * math.pi) - math.pi
        car["yaw"] += diff * min(1.0, dt * 5)
        s.pos = car["pos"].copy()
        self.dog["pos"] = car["pos"].copy()

    def _friend_tick(self, dt, what):
        s = self.sky
        if self.friend is None:
            door = np.array(PLACES["home_skynet"], "f4")
            self.friend = Person({"id": "amol", "name": "Amol", "home": "home_skynet", "look": AMOL_LOOK, "rel": {}})
            self.friend.pos = door.copy()
            self.friend.state = "come"
            self.friend.t = 0.0
        f = self.friend
        meet = s.pos + np.array([math.sin(s.yaw), math.cos(s.yaw)], "f4") * 0.85
        if f.state == "come":
            s.action = "idle"
            f.route = [tuple(meet)]
            f.action = "walk"
            if not self._step(f, dt, 1.6):
                f.state, f.t = "meet", 0.0
                d = s.pos - f.pos
                f.yaw = math.atan2(float(d[0]), float(d[1]))
                s.yaw = f.yaw + math.pi
        elif f.state == "meet":
            f.t += dt
            s.action = f.action = what
            if f.t > 5:
                f.state = "leave"
                self._effects(what)
                self._heart(s.pos, 4 if what == "hug" else 2)
                self.task = None
                s.action = "idle"
                if what == "hug":
                    self.stats["hugs"] = self.stats.get("hugs", 0) + 1

    def _couples(self, now, hour):
        """Husbands and wives who are together and free now and then share a hug."""
        if now < getattr(self, "couple_check", 0):
            return
        self.couple_check = now + 3
        cool = self.__dict__.setdefault("couple_cool", {})
        for a_id, b_id in COUPLES:
            a, b = self._person(a_id), self._person(b_id)
            if a is None or b is None or cool.get((a_id, b_id), 0) > now:
                continue
            free = True
            for p in (a, b):
                if p is self.sky:
                    free &= self.task is None and not self.on_roof and self.car["loop"] is None and p.action != "sleep"
                else:
                    free &= self.awake(p, hour) and not p.inside and not p.route and p.action != "sleep"
                free &= p.talking_with is None
            d = b.pos - a.pos
            dist = float(np.linalg.norm(d))
            if not free or dist > 3.5 or random.random() > 0.3:
                continue
            if dist > 0.8:
                b.pos[:] = a.pos + d / max(dist, 1e-3) * 0.75
            for x, y in ((a, b), (b, a)):
                dd = y.pos - x.pos
                x.yaw = math.atan2(float(dd[0]), float(dd[1]))
                x.hug_until = now + 4.0
            self._heart(a.pos, 3)
            cool[(a_id, b_id)] = now + random.uniform(150, 320)

    def _heart(self, pos, n):
        for _ in range(n):
            self.hearts.append([float(pos[0]) + random.uniform(-.3, .3), float(pos[1]) + random.uniform(-.3, .3), 0.0])

    def update(self, dt, now=None):
        now = now or time.time()
        dt = min(dt, 0.25)
        self.anim += dt
        lt = time.localtime(now)
        hour = lt.tm_hour + lt.tm_min / 60
        if now > self.weather_until:
            self.weather = random.choices(("clear", "cloudy", "rain"), (6, 3, 1.4))[0]
            self.weather_until = now + random.uniform(1500, 5400)
        # results from gemma
        while True:
            try:
                job, data = self.mind.results.get_nowait()
            except queue.Empty:
                break
            try:
                self._handle(job, data)
            except Exception:
                pass
        self._schedule_minds(now, hour)
        self._play_convos(now)
        self.voices.tick(self.app, self.cam["target"])
        # villagers
        for p in self.people:
            p.anim += dt
            for e in p.emo:
                base = 35.0 if e == "joy" else 10.0
                p.emo[e] += (base - p.emo[e]) * dt * 0.004
            if not self.awake(p, hour) and p.spec["home"] == "home_skynet":
                bed = H.SPOTS["bed_tara"]
                if p.action != "sleep":
                    if not p.route and float(np.linalg.norm(p.pos - np.array(bed[0], "f4"))) > 0.3:
                        self.go(p, bed[0])
                    if p.route:
                        p.action = "walk"
                        self._step(p, dt, 1.5)
                        continue
                    p.pos[:] = bed[0]
                    p.yaw, p.action, p.y = bed[1], "sleep", H.FLOOR_Y + 0.42
                continue
            if p.spec["home"] == "home_skynet" and p.action == "sleep" and self.awake(p, hour):
                p.action, p.y = "idle", None
                place, act = self.rhythm(p, hour)
                self._do(p, act, place)
            if not self.awake(p, hour):
                if not p.inside:
                    if p.place != p.spec["home"] or not p.route and float(np.linalg.norm(p.pos - np.array(PLACES[p.spec["home"]], "f4"))) > 0.6:
                        if not p.route:
                            self.go(p, p.spec["home"])
                            p.place = p.spec["home"]
                        p.action = "walk"
                        self._step(p, dt, 1.5)
                        if not p.route:
                            p.inside = True
                            p.action = "sleep"
                    else:
                        p.inside, p.action = True, "sleep"
                continue
            if p.inside and p.action == "sleep":
                p.inside = False
                p.action = "idle"
                p.next_think = now + random.uniform(2, 20)
                place, act = self.rhythm(p, hour)
                self._do(p, act, place)
            if getattr(p, "hug_until", 0) > now:
                p.action = "hug"
                continue
            if p.talking_with is not None:
                if p.next_action == "approach":
                    o = p.talking_with
                    if float(np.linalg.norm(o.pos - p.pos)) > 1.4 and p.route:
                        p.action = "walk"
                        self._step(p, dt, 1.7)
                    else:
                        p.route = []
                        p.next_action = None
                        if o.talking_with in (None, p):
                            o.talking_with = None
                            p.talking_with = None
                            self._converse(p, o, getattr(p, "topic", ""))
                        else:
                            p.talking_with = None
                else:
                    p.action = "talk" if p.say and now < p.say_until else "idle"
                    if p.action == "idle" and p.next_action in ("sit",):
                        p.action = "sit_talk"
                    if p.next_action in ("play_ps5", "watch_tv") and not p.route:
                        p.action = p.next_action
                continue
            if p.route:
                p.action = "run" if p.id == "chintu" and random.random() < 0.002 else ("walk" if p.action != "run" else "run")
                self._step(p, dt, 2.4 if p.action == "run" else (1.9 if p.id == "chintu" else 1.5))
                if not p.route and p.next_action:
                    p.action = p.next_action
                    if getattr(p, "snap", None):
                        p.pos[:] = p.snap[0]
                        p.yaw = p.snap[1]
                        p.snap = None
                    if p.action in ("rest",) and p.place == p.spec["home"] and p.spec["home"] != "home_skynet":
                        p.inside = True
                continue
            if p.next_action and p.action != p.next_action and p.next_action != "approach":
                p.action = p.next_action
            if p.action == "rest" and p.place == p.spec["home"] and p.spec["home"] != "home_skynet":
                p.inside = True
            if p.action == "sit" and p.place in ("tapri_bench",):
                p.action = "sit"
            if p.action == "walk":
                p.action = "idle"
            if now > p.act_until and not p.route:
                place, act = self.rhythm(p, hour)
                if p.inside and act != "rest":
                    p.inside = False
                if random.random() < 0.5:
                    self._do(p, act, place)
                p.act_until = now + random.uniform(60, 140)
            if p.say and now < p.say_until and p.action in ("idle",):
                p.action = "talk"
        self._couples(now, hour)
        self._sky_tick(dt, now, hour)
        self.sky.anim += dt
        # Amol leaving
        f = self.friend
        if f is not None and f.state == "leave":
            f.route = [PLACES["home_skynet"]]
            f.action = "walk"
            if not self._step(f, dt, 1.6):
                self.friend = None
        # Sheru follows Skynet; Minu wanders at home
        dg = self.dog
        if self.car["loop"] is None:
            sky_home = H.inside(float(self.sky.pos[0]), float(self.sky.pos[1]))
            if self.on_roof:
                tgt, want = np.array(H.STAIR_BASE, "f4") + np.array([0.0, 0.8], "f4"), "sit"
            elif sky_home and self.sky.action in ("sleep", "play_ps5", "watch_tv", "computer", "read", "shower"):
                tgt, want = np.array(H.SPOTS["rug"][0], "f4"), "lie"
            elif self.sky.action == "pet":
                tgt, want = dg["pos"], "happy"
            elif self.sky.action == "swim":
                tgt, want = np.array([-8.4, 6.6], "f4"), "sit"
            else:
                tgt = self.sky.pos + np.array([-math.sin(self.sky.yaw), -math.cos(self.sky.yaw)], "f4") * 1.1 + \
                    np.array([math.cos(self.sky.yaw), -math.sin(self.sky.yaw)], "f4") * 0.7
                want = "sit"
            din = H.inside(float(dg["pos"][0]), float(dg["pos"][1]))
            tin = H.inside(float(tgt[0]), float(tgt[1]))
            if din != tin or (tin and not self._same_room(tuple(dg["pos"]), tuple(tgt))):
                if not dg.get("route") or float(np.linalg.norm(np.array(dg.get("rt", tgt)) - tgt)) > 1.5:
                    dg["route"], dg["rt"] = self.route(tuple(dg["pos"]), tuple(tgt)), tgt.copy()
                while dg["route"] and float(np.linalg.norm(np.array(dg["route"][0], "f4") - dg["pos"])) < 0.3:
                    dg["route"].pop(0)
                if dg["route"]:
                    tgt = np.array(dg["route"][0], "f4")
            else:
                dg["route"] = None
            d = tgt - dg["pos"]
            L = float(np.linalg.norm(d))
            if L > 0.5:
                sp = (4.0 if L > 4 else 2.2) * dt
                dg["pos"] += d / L * min(L, sp)
                dg["yaw"] = math.atan2(float(d[0]), float(d[1]))
                dg["state"] = "walk"
            else:
                dg["state"] = want
                if want != "lie":
                    dd = self.sky.pos - dg["pos"]
                    dg["yaw"] = math.atan2(float(dd[0]), float(dd[1]))
            dg["bark"] -= dt
            if dg["bark"] <= 0:
                dg["bark"] = random.uniform(40, 120)
                if not (self.sky.inside and self.sky.action == "sleep"):
                    self.bubble_at(dg["pos"], "woof!", 1.1)
        c = self.cat
        if random.random() < dt / 50:
            c["state"] = random.choice(("sleep", "sit", "sit", "walk"))
            if c["state"] == "walk":
                c["target"] = np.array(random.choice((H.SPOTS["sofa2"][0], H.W(-2.0, 2.4), H.W(2.0, 3.6), H.W(-4.0, 1.2))), "f4")
        if c["state"] == "walk":
            d = c.get("target", c["pos"]) - c["pos"]
            L = float(np.linalg.norm(d))
            if L < 0.1:
                c["state"] = "sit"
            else:
                c["pos"] += d / L * min(L, 0.6 * dt)
                c["yaw"] = math.atan2(float(d[0]), float(d[1]))
        if self.sky.action == "pet" and self.task and self.task.get("what") == "pet_cat":
            c["state"] = "sit"
        # particles
        for h in self.hearts:
            h[2] += dt
        self.hearts = [h for h in self.hearts if h[2] < 2.4]
        self._bubbles = [b for b in getattr(self, "_bubbles", []) if b[3] > now]
        for b in self.birds:
            b[0] += b[3] * dt
        if now - self.saved_at > 30:
            self.saved_at = now
            self.save()

    def bubble_at(self, pos, text, h=1.0, secs=2.5):
        self._bubbles = getattr(self, "_bubbles", [])
        self._bubbles.append((float(pos[0]), h, float(pos[1]), time.time() + secs, text))

    def click(self, fx, fy=None):
        if fy is None:
            fy = 0.75
        r = self.r
        w, h = r.view_size
        best, bd = None, 60.0
        for o in self.people:
            if o.inside:
                continue
            q = r.project((float(o.pos[0]), height(*o.pos) + 1.0, float(o.pos[1])))
            if q:
                d = math.hypot(q[0] - fx * w, q[1] - fy * h)
                if d < bd:
                    best, bd = o, d
        dq = r.project((float(self.dog["pos"][0]), height(*self.dog["pos"]) + 0.5, float(self.dog["pos"][1])))
        if dq and math.hypot(dq[0] - fx * w, dq[1] - fy * h) < min(bd, 40):
            return self.order("pet")
        sq = r.project((float(self.sky.pos[0]), height(*self.sky.pos) + 1.0, float(self.sky.pos[1])))
        if sq and not self.sky.inside and math.hypot(sq[0] - fx * w, sq[1] - fy * h) < min(bd, 45):
            return self.order("wave")
        if best is not None:
            return self.order(f"talk:{best.id}")
        hit = r.ground_hit(fx, fy, 0.0)
        if hit is not None and math.hypot(hit[0], hit[2]) < 34:
            if self.sky.action == "sleep":
                self.sky.inside = False
            self.queue = [{"what": "walk_to", "auto": False}]
            self.task = None
            self.sky.route = self.route(tuple(self.sky.pos), (float(hit[0]), float(hit[2])))
            self.queue = []
            self.task = {"what": "go:here", "phase": "walk", "auto": False}
            self.ordered_at = time.time()
        return None

    def orbit(self, dx, dy):
        self.cam["yaw"] -= dx * 0.008
        self.cam["pitch"] = max(D(12), min(D(70), self.cam["pitch"] + dy * 0.006))
        self.cam["touched"] = time.time()

    def zoom(self, dy):
        self.cam["dist"] = max(5.0, min(45.0, self.cam["dist"] * (0.9 if dy > 0 else 1.1)))
        self.cam["touched"] = time.time()

    # ---------------- for the brain and nervous system
    def doing(self):
        s = self.sky
        if self.car["loop"] is not None:
            return "driving the car around the village with Sheru"
        home_acts = {"sleep": "asleep in his bedroom", "play_ps5": "playing PS5 in the hall", "watch_tv": "watching TV in the hall",
                     "computer": "on his computer, browsing the internet", "shower": "taking a shower", "read": "reading a book on the sofa",
                     "stir": "cooking in his kitchen", "sit_eat": "eating at his dining table", "drink": "drinking from the fridge"}
        if self.on_roof:
            return "on his terrace, watching the sky" if s.action == "sit_look" else "on his terrace"
        if H.inside(float(s.pos[0]), float(s.pos[1])):
            if s.action in home_acts:
                extra = " with Chintu" if s.action == "play_ps5" and self.by_id["chintu"].action == "play_ps5" else ""
                return home_acts[s.action] + extra
            lx, lz = s.pos[0] - H.C[0], s.pos[1] - H.C[1]
            room = "hall" if lz > 0 and lx < 0 else ("kitchen" if lz > 0 else ("bedroom" if lx < -0.8 else ("bathroom" if lx < 1.6 else "guest room")))
            return f"{'walking' if s.action == 'walk' else 'standing'} in his {room}"
        if self.task and self.task.get("what", "").startswith("talk:") and s.talking_with is not None:
            return f"talking with {s.talking_with.short}"
        spot = min(PLACES, key=lambda k: float(np.linalg.norm(np.array(PLACES[k], "f4") - s.pos)))
        act = {"idle": "standing", "walk": "walking", "run": "running", "sit": "sitting", "sit_ground": "sitting",
               "sit_eat": "having chai", "eat": "eating", "drink": "drinking chai", "work": "helping in the fields",
               "pray": "praying", "swim": "swimming", "pet": "petting Sheru", "talk": "talking", "look": "watching the sky",
               "dance": "dancing"}.get(s.action, s.action)
        return f"{act} near {PLACE_LABEL.get(spot, spot)}"

    def sensations(self):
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
        if self.sky.action in ("swim", "dance", "pet", "hug", "talk", "sit_eat"):
            out.append(("joy", 0.7, {"swim": "SWIMMING: FREE", "dance": "DANCING", "pet": "SHERU IS HAPPY",
                                     "hug": "HELD BY AMOL", "talk": "TALKING WITH FRIENDS", "sit_eat": "CHAI: WARM"}[self.sky.action]))
        if self.sky.talking_with is not None and self.sky.talking_with.id == "vikram":
            out.append(("anger", 0.3, "VIKRAM AGAIN"))
        return out

    def prompt_block(self):
        light, sun, hour = world2d.daylight()
        n = self.needs
        people = []
        for p in self.people:
            where = "asleep at home" if p.inside and p.action == "sleep" else (
                "at home" if p.inside else f"{p.action} near {PLACE_LABEL.get(p.place, p.place)}")
            people.append(f"{p.short} ({p.spec['role'].split(',')[0]}; {p.mood()}; {where}; likes you {p.rel.get('skynet', 0):+d}, "
                          f"you feel {self.sky_rel.get(p.id, 0):+d})")
        ev = " | ".join(e[1] for e in self.events[-4:]) or "nothing yet"
        wants = [w for w, c in (("hungry", n["hunger"] > 65), ("thirsty", n["thirst"] > 65), ("tired", n["energy"] < 25),
                                ("lonely", n["love"] < 30)) if c]
        return ("\n<world>\nYou live in your own village, " + VILLAGE + ", on Amol's screen (a 3D world of your own, not the "
                "real world): your dark house with Sheru and Minu and your red car, Bhau's chai tapri, the temple, the "
                "banyan katta, the well, the pond, Raju's fields, Vikram's kirana store. "
                f"Right now you are {self.doing()}. It is {world2d.time_phrase(hour)} ({self.weather}). "
                f"Body: hunger {n['hunger']:.0f}, thirst {n['thirst']:.0f}, energy {n['energy']:.0f}, love {n['love']:.0f}"
                + (f" - you are {', '.join(wants)}" if wants else "") + f". Your wish: {self.wish}. "
                "The villagers are real people to you, each with their own mind: " + "; ".join(people) + ". "
                f"Recent village moments: {ev}. "
                "You are married to Tara, who lives with you and loves you; she calls you 'Sky'. "
                "Your home: a hall with a big TV, PS5, sofa and bookshelf; a kitchen with fridge, stove and dining table; "
                "your bedroom with a gaming PC on the internet; a guest room; a bathroom; a rooftop terrace with a jhula. "
                "You have free will here. To act, end a reply with one tag such as [DO: talk:raju], [DO: go:tapri], "
                "[DO: play_ps5], [DO: watch_tv], [DO: computer], [DO: terrace], [DO: cook], [DO: shower], [DO: read], "
                "[DO: pray], [DO: farm], [DO: swim], [DO: pet], [DO: drive], [DO: sleep]. When he gives your body an "
                "order, answer in ONE short line. Never invent real cars, roads, GPS or real cities: you have no body "
                "outside this village.\n</world>")

    # ---------------- drawing
    def _light(self, now):
        light, sun, hour = world2d.daylight(now)
        night = 1.0 - light
        dusk = max(0.0, 1 - abs(light - 0.5) * 2) if 0 < light < 1 else 0.0
        rise, sset = world2d.sun_times(now)
        doy = time.localtime(now).tm_yday
        max_el = D(90 - abs(20.0 - 23.4 * math.cos(2 * math.pi * (doy + 10) / 365)))
        if sun is not None:
            f = max(0.0, min(1.0, sun))
            az = math.pi * f
            el = max(D(2), math.sin(math.pi * f) * max_el)
            sd = np.array([math.cos(az) * math.cos(el), math.sin(el), 0.55 * math.sin(az) * math.cos(el)], "f4")
        else:
            sd = np.array([0.3, 0.2, 0.3], "f4")
        sd /= np.linalg.norm(sd)
        nf = ((hour - sset) % 24) / (24 - (sset - rise))
        mel = max(D(5), math.sin(math.pi * max(0, min(1, nf))) * D(60))
        maz = math.pi * nf
        md = np.array([math.cos(maz) * math.cos(mel), math.sin(mel), 0.4 * math.sin(maz) * math.cos(mel)], "f4")
        md /= np.linalg.norm(md)

        def m3(a, b, k):
            return tuple(np.array(a) * (1 - k) + np.array(b) * k)
        day = dict(sun_col=(1.05, 0.98, 0.88), amb_sky=(0.46, 0.54, 0.66), amb_ground=(0.32, 0.30, 0.25),
                   zenith=(0.28, 0.55, 0.92), horizon=(0.74, 0.86, 0.96))
        nite = dict(sun_col=(0.20, 0.26, 0.42), amb_sky=(0.12, 0.15, 0.27), amb_ground=(0.06, 0.06, 0.10),
                    zenith=(0.02, 0.03, 0.09), horizon=(0.07, 0.10, 0.20))
        L = {k: m3(nite[k], day[k], light) for k in day}
        if dusk > 0:
            warm = (1.0, 0.62, 0.40)
            L["horizon"] = m3(L["horizon"], warm, dusk * 0.85)
            L["sun_col"] = m3(L["sun_col"], (1.0, 0.6, 0.35), dusk * 0.7)
            L["zenith"] = m3(L["zenith"], (0.30, 0.32, 0.62), dusk * 0.4)
        clouds = {"clear": 0.35, "cloudy": 0.75, "rain": 0.95}[self.weather]
        if self.weather != "clear":
            g = 0.45 if self.weather == "rain" else 0.25
            for k in ("sun_col", "zenith", "horizon"):
                L[k] = m3(L[k], (0.55, 0.58, 0.62) if light > .4 else (0.08, 0.09, 0.12), g)
        key = sd if light > 0.08 else md
        L.update(sun_dir=tuple(key), moon_dir=tuple(md), fog_col=L["horizon"], fog=(38.0, 95.0), night=night,
                 sun_disc=tuple(np.array(L["sun_col"]) * (1 if light > 0.05 else 0)), stars=max(0.0, night - 0.3) * 1.3,
                 phase=world2d.moon_phase(now), moon_on=max(0.0, min(1.0, (0.7 - light) * 2)), clouds=clouds,
                 cloud_col=m3((0.15, 0.17, 0.25), (1.0, 1.0, 1.0), light) if self.weather == "clear" else m3((0.12, 0.13, 0.18), (0.72, 0.74, 0.78), light),
                 shadow=1.0)
        if night > 0.35:
            L["points"] = [(p, tuple(np.array(c) * 2.2 * min(1, (night - 0.35) * 2.5))) for p, c in self.B.lights]
        return L, hour

    def _camera(self, dt):
        cam = self.cam
        s = self.sky
        tgt = np.array([s.pos[0], height(*s.pos) + 1.1, s.pos[1]], "f4")
        if self.car["loop"] is not None:
            tgt = np.array([self.car["pos"][0], 1.0, self.car["pos"][1]], "f4")
        if s.y is not None:
            tgt[1] = s.y + 1.0
        self.indoor_view = H.inside(float(s.pos[0]), float(s.pos[1])) and not self.on_roof and self.car["loop"] is None
        cam["target"] += (tgt - cam["target"]) * min(1.0, dt * 2.5)
        if time.time() - cam["touched"] > 40:
            cam["yaw"] += dt * 0.025
        yaw, pitch, dist = cam["yaw"], cam["pitch"], cam["dist"]
        if self.indoor_view:                            # doll's-house view: walls lowered, looking down
            pitch, dist = max(pitch, D(55)), min(dist, 12.0)
        dirv = np.array([math.sin(yaw) * math.cos(pitch), math.sin(pitch), math.cos(yaw) * math.cos(pitch)], "f4")
        eye = cam["target"] + dirv * dist
        while dist > 3.0:                               # never inside a house: pull in until the view is clear
            eye = cam["target"] + dirv * dist
            blocked = False
            for k in range(1, 9):
                q = cam["target"] + dirv * dist * k / 8
                if q[1] < 6.5 and any(math.hypot(q[0] - bx, q[2] - bz) < r * 0.62 for bx, bz, r in self.B.blocked if r < 6):
                    blocked = True
                    break
            if not blocked:
                break
            dist -= 0.5
        gy = height(float(eye[0]), float(eye[2])) + 1.0
        if eye[1] < gy:
            eye[1] = gy
        return {"eye": tuple(eye), "target": tuple(cam["target"]), "fov": 42}

    def _dynamic(self, t, night, speaking):
        out = {k: [] for k in G.MESHES}
        heads = []
        for p in self.people:
            if p.inside:
                continue
            P = pose(p.action, p.anim, 0.5)
            head = body_parts(out, p.look, float(p.pos[0]), float(p.pos[1]), p.yaw, P, p.anim, y=getattr(p, "y", None),
                              speaking=bool(p.say and time.time() < p.say_until), night=night,
                              kid=p.spec.get("kid", False), female=p.spec.get("female", False), belly=p.spec.get("belly", 1.0))
            heads.append((p, head))
        s = self.sky
        if not s.inside:
            k = self.act_t / 4.0 if self.act_t else 0
            act = s.action
            if act == "idle" and speaking:
                act = "talk"
            P = pose(act, s.anim, min(1.0, k))
            y = s.y
            if act == "swim":
                y = -0.35
            head = body_parts(out, SKYNET_LOOK, float(s.pos[0]), float(s.pos[1]), s.yaw, P, s.anim,
                              speaking=speaking or bool(s.say and time.time() < s.say_until), night=night, y=y)
            heads.append((s, head))
        if self.friend is not None:
            f = self.friend
            f.anim = getattr(f, "anim", 0) + 0.016
            P = pose(f.action if f.action in ("handshake", "hug") else "walk", self.anim, 0.5)
            head = body_parts(out, AMOL_LOOK, float(f.pos[0]), float(f.pos[1]), f.yaw, P, self.anim)
            heads.append((f, head))
        if self.car["loop"] is None and not (s.inside and s.action == "sleep" and False):
            dg = self.dog
            dog_parts(out, float(dg["pos"][0]), float(dg["pos"][1]), dg["yaw"], self.anim, dg["state"])
        c = self.cat
        sofa = H.W(-3.6, 3.6)
        cy = H.FLOOR_Y + 0.44 if abs(c["pos"][0] - sofa[0]) < 1.6 and abs(c["pos"][1] - sofa[1]) < 0.5 and c["state"] != "walk" else None
        cat_parts(out, float(c["pos"][0]), float(c["pos"][1]), c["yaw"], self.anim, c["state"], y=cy)
        for cw in self.cows:
            cow_parts(out, cw[0], cw[1], cw[2], self.anim + cw[0])
        car = self.car
        moving = car["loop"] is not None
        car_parts(out, float(car["pos"][0]), float(car["pos"][1]), car["yaw"], self.anim, moving, night,
                  driver=moving, dog=moving)
        for b in self.birds:
            ang, r, hgt, _ = b
            x, z = math.cos(ang) * r, math.sin(ang) * r
            flap = math.sin(self.anim * 12 + r) * 0.5
            R = T(x, hgt, z) @ Ry(-ang)
            out["cube"].append((R @ S(0.12, 0.1, 0.3), (0.15, 0.15, 0.18, 0)))
            for sx in (-1, 1):
                out["cube"].append((R @ Rz(sx * flap) @ T(sx * 0.3, 0, 0) @ S(0.5, 0.03, 0.18), (0.2, 0.2, 0.24, 0)))
        # smoke from Skynet's chimney / chai steam
        for i in range(4):
            ph = (self.anim * 0.4 + i / 4) % 1.0
            out["ico"].append((T(4.3 + math.sin(ph * 6) * 0.1, height(5, 5) + 1.7 + ph * 1.4, 4.0) @ S(0.15 + ph * 0.3),
                               (0.92, 0.92, 0.92, 0)))
        ps5 = s.action == "play_ps5" or any(p.action == "play_ps5" for p in self.people)
        H.devices(out, self.anim, {"tv": "ps5" if ps5 else ("tv" if s.action == "watch_tv" else "off"),
                                   "pc": s.action == "computer", "shower": s.action == "shower",
                                   "cooking": s.action == "stir", "fans": not getattr(self, "indoor_view", False)})
        return out, heads

    def _font(self, px):
        px = int(px)
        if px not in self.fonts:
            try:
                self.fonts[px] = pygame.font.Font(None, px)
            except Exception:
                self.fonts[px] = None
        return self.fonts[px]

    def draw(self, surf, rect, t, speaking=False, mood=0.0):
        w, h = rect.w, rect.h
        if w < 80 or h < 80:
            return
        now = time.time()
        dt = min(0.1, now - getattr(self, "_last_draw", now)) or 0.016
        self._last_draw = now
        light, hour = self._light(now)
        cam = self._camera(dt)
        scale = min(1.0, 1400.0 / max(w, h))
        rw, rh = max(64, int(w * scale)), max(64, int(h * scale))
        dyn, heads = self._dynamic(t, light["night"], speaking)
        water = {"center": (POND[0], -0.18, POND[1]), "radius": POND[2], "deep": (0.10, 0.34, 0.46), "shallow": (0.30, 0.62, 0.66)}
        groups = ["world", "shell_low"] if getattr(self, "indoor_view", False) else ["world", "shell_full"]
        img = self.r.render(rw, rh, cam, light, dyn, water, t, groups=groups)
        if (rw, rh) != (w, h):
            img = pygame.transform.smoothscale(img, (w, h))
        surf.blit(img, rect.topleft)
        sx, sy = w / rw, h / rh
        self._overlays(surf, rect, heads, sx, sy, light, now)

    def _proj(self, p, rect, sx, sy):
        q = self.r.project(p)
        if not q:
            return None
        return (rect.x + q[0] * sx, rect.y + q[1] * sy, q[2])

    def _overlays(self, surf, rect, heads, sx, sy, light, now):
        clip = surf.get_clip()
        surf.set_clip(rect)
        f_tag = self._font(max(15, rect.h * 0.022))
        f_say = self._font(max(17, rect.h * 0.026))
        # place labels (faint, when close enough)
        for text, pos in self.B.labels:
            q = self._proj(pos, rect, sx, sy)
            if q and q[2] < 34 and f_tag:
                img = f_tag.render(text, True, (255, 246, 230))
                img.set_alpha(int(200 * max(0, min(1, (34 - q[2]) / 12))))
                surf.blit(img, (q[0] - img.get_width() / 2, q[1] - img.get_height() / 2))
        # name tags + speech bubbles
        for who, head in heads:
            q = self._proj((head[0], head[1] + 0.2, head[2]), rect, sx, sy)
            if not q or q[2] > 40:
                continue
            name = "SKYNET" if who is self.sky else ("AMOL" if who is self.friend else who.short.upper())
            mood = "" if who in (self.sky, self.friend) else f"  {who.mood()}"
            if f_tag:
                tag = f_tag.render(name + mood, True, (255, 255, 255) if who is not self.sky else (255, 120, 140))
                bg = pygame.Surface((tag.get_width() + 10, tag.get_height() + 4), pygame.SRCALPHA)
                bg.fill((10, 6, 10, 140))
                surf.blit(bg, (q[0] - bg.get_width() / 2, q[1] - bg.get_height()))
                surf.blit(tag, (q[0] - tag.get_width() / 2, q[1] - bg.get_height() + 2))
            if who.say and now < who.say_until and f_say:
                self._bubble(surf, who.say, q[0], q[1] - 26, f_say, who is self.sky)
        for x, hh, z, until, text in getattr(self, "_bubbles", []):
            q = self._proj((x, height(x, z) + hh, z), rect, sx, sy)
            if q and f_say:
                self._bubble(surf, text, q[0], q[1], f_say, False)
        # zzz over sleeping houses
        if f_say:
            for p in self.people + [self.sky]:
                if p.inside and p.action == "sleep":
                    hx, hz = PLACES[p.spec["home"]]
                    q = self._proj((hx, 5.0 + (self.anim * 0.5 + hash(p.id) % 5 * 0.2) % 1.5, hz - 2), rect, sx, sy)
                    if q:
                        img = f_say.render("z z", True, (220, 230, 255))
                        img.set_alpha(150)
                        surf.blit(img, (q[0], q[1]))
        if self.sky.action == "sleep" and f_say:
            q = self._proj((float(self.sky.pos[0]), H.FLOOR_Y + 1.3 + (self.anim * 0.5) % 1.0, float(self.sky.pos[1]) - 0.8), rect, sx, sy)
            if q:
                img = f_say.render("z z z", True, (220, 230, 255))
                img.set_alpha(170)
                surf.blit(img, (q[0], q[1]))
        # hearts
        for hx, hz, age in self.hearts:
            q = self._proj((hx, height(hx, hz) + 2.0 + age * 0.8, hz), rect, sx, sy)
            if q:
                r = max(4, int(rect.h * 0.009))
                x, y = q[0], q[1]
                col = (255, 70, 110)
                pygame.draw.circle(surf, col, (int(x - r * .55), int(y)), r)
                pygame.draw.circle(surf, col, (int(x + r * .55), int(y)), r)
                pygame.draw.polygon(surf, col, [(x - r * 1.45, y + r * .3), (x + r * 1.45, y + r * .3), (x, y + r * 2)])
        # rain
        if self.weather == "rain":
            while len(self.rain) < 220:
                self.rain.append([random.random() * rect.w, random.random() * rect.h, random.uniform(700, 1000)])
            col = (180, 200, 230)
            for d in self.rain:
                d[1] += d[2] / 60
                d[0] -= 2
                if d[1] > rect.h:
                    d[1], d[0] = -10, random.random() * rect.w
                pygame.draw.line(surf, col, (rect.x + d[0], rect.y + d[1]), (rect.x + d[0] - 3, rect.y + d[1] + 12), 1)
        self._hud(surf, rect)
        surf.set_clip(clip)

    def _bubble(self, surf, text, x, y, font, sky):
        words, lines, cur = text.split(), [], ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if font.size(trial)[0] > 300 and cur:
                lines.append(cur)
                cur = wd
            else:
                cur = trial
        if cur:
            lines.append(cur)
        lines = lines[:4]
        lh = font.get_height()
        bw = max(font.size(l)[0] for l in lines) + 20
        bh = lh * len(lines) + 12
        r = pygame.Rect(0, 0, bw, bh)
        r.midbottom = (int(x), int(y))
        bg = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(bg, (25, 10, 16, 230) if sky else (255, 253, 247, 238), bg.get_rect(), border_radius=10)
        surf.blit(bg, r)
        pygame.draw.polygon(surf, (25, 10, 16) if sky else (255, 253, 247), [(x - 7, r.bottom - 1), (x + 7, r.bottom - 1), (x, r.bottom + 9)])
        for i, l in enumerate(lines):
            img = font.render(l, True, (255, 200, 210) if sky else (40, 30, 30))
            surf.blit(img, (r.x + 10, r.y + 6 + i * lh))

    def _hud(self, surf, rect):
        f = self._font(max(15, rect.h * 0.022))
        if not f:
            return
        y = rect.bottom - int(rect.h * 0.075)
        strip = pygame.Surface((rect.w, rect.bottom - y), pygame.SRCALPHA)
        strip.fill((8, 4, 8, 170))
        surf.blit(strip, (rect.x, y))
        lt = time.localtime()
        left = f"{VILLAGE.upper()}  //  {self.doing().upper()}  //  {lt.tm_hour:02d}:{lt.tm_min:02d} {self.weather.upper()}"
        surf.blit(f.render(left, True, (240, 200, 210)), (rect.x + 14, y + 6))
        bars = (("HUNGER", self.needs["hunger"], True), ("THIRST", self.needs["thirst"], True),
                ("ENERGY", self.needs["energy"], False), ("LOVE", self.needs["love"], False), ("FUN", self.needs["fun"], False))
        bw = (rect.w - 28 - 52) / len(bars)
        by = y + 6 + f.get_height() + 4
        for i, (name, v, bad_high) in enumerate(bars):
            x = rect.x + 14 + i * bw
            bad = v > 70 if bad_high else v < 30
            col = (240, 70, 90) if bad else (240, 200, 210)
            lab = f.render(f"{name} {v:.0f}", True, col)
            surf.blit(lab, (x, by))
            bar = pygame.Rect(x, by + lab.get_height() + 2, bw - 16, 4)
            pygame.draw.rect(surf, (60, 30, 40), bar)
            fill = bar.copy()
            fill.w = int(bar.w * v / 100)
            pygame.draw.rect(surf, col, fill)


_village = None


def create():
    """The village, or raises (no moderngl / OpenGL) so Skynet falls back to the 2D world."""
    global _village
    if _village is None:
        _village = Village()
    return _village
