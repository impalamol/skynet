"""SKYNET Unit-01: 1 ft (≈30 cm) cardboard robot body, printable 1:1 cutting templates (A4).

Original boxy design: phone visor face, box torso, three-servo arms with grippers, block legs.
Board: 3 mm corrugated cardboard (panel sizes already allow for 3 mm walls).
Servos: 2x MG996R (neck pan + tilt), 6x MG90S (shoulder, elbow, gripper per arm).
"""

import sys

from reportlab.lib.colors import Color, black, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

T = 3.0                                   # board thickness, mm
PAGE_W, PAGE_H = A4
MARGIN = 12 * mm
TEAL = Color(15 / 255, 118 / 255, 110 / 255)
ORANGE = Color(249 / 255, 115 / 255, 22 / 255)
INDIGO = Color(99 / 255, 102 / 255, 241 / 255)
GREY = Color(0.45, 0.5, 0.5)
LIGHT = Color(0.93, 0.98, 0.97)

# servo cutouts (body outline + mounting holes), mm
MG996R = dict(w=41.0, h=20.0, holes=[(-24.25, -5), (-24.25, 5), (24.25, -5), (24.25, 5)], hole_d=3.0)
MG90S = dict(w=23.0, h=12.5, holes=[(-13.8, 0), (13.8, 0)], hole_d=2.2)


def servo(kind, cx, cy, rot=False, label=""):
    return dict(type="servo", kind=kind, cx=cx, cy=cy, rot=rot, label=label)


def rect(cx, cy, w, h, label="", r=0):
    return dict(type="rect", cx=cx, cy=cy, w=w, h=h, label=label, r=r)


def hole(cx, cy, d, label=""):
    return dict(type="circle", cx=cx, cy=cy, d=d, label=label)


def slots(cx, cy, w, h, n, gap):
    """n horizontal slots stacked vertically (vents / grilles)."""
    top = cy + (n - 1) * (h + gap) / 2
    return [rect(cx, top - i * (h + gap), w, h) for i in range(n)]


# ------------------------------------------------------------------ the parts
# each: code, name, w, h (mm), qty, features (coordinates from the panel's bottom-left), shape
PARTS = [
    # HEAD 170 x 85 x 40 — the phone sits behind the window, landscape
    dict(code="H1", name="Head front", w=170, h=85, qty=1, group="HEAD",
         feats=[rect(85, 44, 150, 70, "PHONE SCREEN WINDOW (adjust to your phone)", r=6)]),
    dict(code="H2", name="Visor bezel (glue on H1)", w=170, h=85, qty=1, group="HEAD",
         feats=[rect(85, 44, 150, 70, "", r=6), rect(85, 81.5, 110, 3)]),
    dict(code="H3", name="Head back", w=170, h=85, qty=1, group="HEAD",
         feats=[rect(85, 9, 24, 8, "CABLE"), *[hole(25 + (i % 4) * 7, 50 + (i // 4) * 7, 4) for i in range(16)]]),
    dict(code="H4", name="Head top", w=170 - 2 * T, h=40 - 2 * T, qty=1, group="HEAD", feats=[]),
    dict(code="H5", name="Head bottom", w=170 - 2 * T, h=40 - 2 * T, qty=1, group="HEAD",
         feats=[hole(82, 17, 24, "TILT HORN")]),
    dict(code="H6", name="Head side", w=40 - 2 * T, h=85 - 2 * T, qty=2, group="HEAD", feats=[]),
    dict(code="H7", name="Audio pod (head sides)", w=30, h=60, qty=2, group="HEAD", r=8,
         feats=slots(15, 30, 16, 3, 5, 4)),
    # NECK: pan servo in torso top, tilt servo held between two uprights
    dict(code="N1", name="Neck base (on pan horn)", w=50, h=50, qty=1, group="NECK",
         feats=[hole(25, 25, 7, "HORN SCREW")]),
    dict(code="N2", name="Neck upright (tilt servo)", w=50, h=45, qty=1, group="NECK",
         feats=[servo("MG996R", 25, 27, rot=False, label="MG996R TILT")]),
    dict(code="N3", name="Neck upright (plain)", w=50, h=45, qty=1, group="NECK", feats=[hole(25, 34, 8)]),
    # TORSO 130 x 110 x 70
    dict(code="T1", name="Torso front (chest)", w=130, h=110, qty=1, group="TORSO",
         feats=[*slots(65, 78, 60, 4, 3, 6), hole(65, 42, 10, "LED"), rect(65, 20, 80, 4)]),
    dict(code="T2", name="Torso back", w=130, h=110, qty=1, group="TORSO",
         feats=[rect(30, 85, 19, 13, "POWER SWITCH"), rect(95, 20, 25, 10, "USB / CABLE")]),
    dict(code="T3", name="Torso top", w=130 - 2 * T, h=70 - 2 * T, qty=1, group="TORSO",
         feats=[servo("MG996R", 62, 32, label="MG996R PAN")]),
    dict(code="T4", name="Torso bottom", w=130 - 2 * T, h=70 - 2 * T, qty=1, group="TORSO",
         feats=[hole(32, 32, 10, "LEG WIRE"), hole(92, 32, 10, "LEG WIRE")]),
    dict(code="T5", name="Torso side (shoulder)", w=70 - 2 * T, h=110 - 2 * T, qty=2, group="TORSO",
         feats=[servo("MG90S", 32, 84, label="MG90S SHOULDER")]),
    dict(code="SC", name="Shoulder cap", w=36, h=36, qty=2, group="TORSO", circle=True,
         feats=[hole(18, 18, 8, "HORN")]),
    # ARMS: upper arm 30x30x55 (elbow servo at its lower end), forearm 26x26x50 (gripper servo)
    dict(code="A1", name="Upper arm wall (elbow servo)", w=30, h=55, qty=2, group="ARMS",
         feats=[servo("MG90S", 15, 14, rot=True)]),
    dict(code="A2", name="Upper arm wall", w=30, h=55, qty=2, group="ARMS", feats=[]),
    dict(code="A3", name="Upper arm wall (narrow)", w=30 - 2 * T, h=55, qty=4, group="ARMS", feats=[]),
    dict(code="A4", name="Upper arm cap (top: horn)", w=30 - 2 * T, h=30 - 2 * T, qty=4, group="ARMS",
         feats=[hole(12, 12, 7)]),
    dict(code="F1", name="Forearm wall (gripper servo)", w=26, h=50, qty=2, group="ARMS",
         feats=[servo("MG90S", 13, 12, rot=True)]),
    dict(code="F2", name="Forearm wall", w=26, h=50, qty=2, group="ARMS", feats=[]),
    dict(code="F3", name="Forearm wall (narrow)", w=26 - 2 * T, h=50, qty=4, group="ARMS", feats=[]),
    dict(code="F4", name="Forearm cap", w=26 - 2 * T, h=26 - 2 * T, qty=4, group="ARMS",
         feats=[hole(10, 10, 7)]),
    dict(code="G1", name="Gripper finger (fixed)", w=18, h=40, qty=2, group="ARMS", finger=True, feats=[]),
    dict(code="G2", name="Gripper finger (on horn)", w=18, h=40, qty=2, group="ARMS", finger=True,
         feats=[hole(9, 6, 6, "HORN")]),
    # LEGS 40x40x75 + feet (4 stacked layers each)
    dict(code="L1", name="Leg wall", w=40, h=75, qty=4, group="LEGS", feats=[]),
    dict(code="L2", name="Leg wall (narrow)", w=40 - 2 * T, h=75, qty=4, group="LEGS", feats=[]),
    dict(code="L3", name="Leg cap", w=40 - 2 * T, h=40 - 2 * T, qty=4, group="LEGS", feats=[hole(17, 17, 10)]),
    dict(code="FT", name="Foot layer (stack 4 per foot)", w=70, h=50, qty=8, group="LEGS", r=10, feats=[]),
    # REINFORCEMENT: cut from 2 mm plastic sheet / thin ply, glue behind every servo cutout
    dict(code="R1", name="MG996R mount plate (plastic/ply)", w=62, h=28, qty=2, group="PLATES",
         feats=[servo("MG996R", 31, 14)]),
    dict(code="R2", name="MG90S mount plate (plastic/ply)", w=38, h=20, qty=6, group="PLATES",
         feats=[servo("MG90S", 19, 10)]),
]


# ------------------------------------------------------------------ drawing
def draw_feature(c, ox, oy, f):
    c.setStrokeColor(ORANGE)
    c.setLineWidth(0.8)
    c.setDash()
    if f["type"] == "rect":
        x, y = ox + (f["cx"] - f["w"] / 2) * mm, oy + (f["cy"] - f["h"] / 2) * mm
        if f.get("r"):
            c.roundRect(x, y, f["w"] * mm, f["h"] * mm, f["r"] * mm, stroke=1, fill=0)
        else:
            c.rect(x, y, f["w"] * mm, f["h"] * mm, stroke=1, fill=0)
        if f.get("label") and f["w"] > 30:
            c.setFillColor(ORANGE)
            c.setFont("Helvetica", 5.5)
            c.drawCentredString(ox + f["cx"] * mm, oy + f["cy"] * mm - 2, f["label"])
    elif f["type"] == "circle":
        c.circle(ox + f["cx"] * mm, oy + f["cy"] * mm, f["d"] / 2 * mm, stroke=1, fill=0)
    elif f["type"] == "servo":
        s = MG996R if f["kind"] == "MG996R" else MG90S
        w, h = (s["h"], s["w"]) if f["rot"] else (s["w"], s["h"])
        c.rect(ox + (f["cx"] - w / 2) * mm, oy + (f["cy"] - h / 2) * mm, w * mm, h * mm, stroke=1, fill=0)
        for hx, hy in s["holes"]:
            if f["rot"]:
                hx, hy = hy, hx
            c.circle(ox + (f["cx"] + hx) * mm, oy + (f["cy"] + hy) * mm, s["hole_d"] / 2 * mm, stroke=1, fill=0)
        c.setFillColor(ORANGE)
        c.setFont("Helvetica-Bold", 5)
        txt = f.get("label") or f["kind"]
        if not f["rot"]:
            c.drawCentredString(ox + f["cx"] * mm, oy + f["cy"] * mm - 1.8, txt)


def finger_path(c, x, y, w, h):
    p = c.beginPath()
    pts = [(0, 0), (w, 0), (w, h * 0.55), (w * 0.55, h), (w * 0.2, h), (0, h * 0.7)]
    p.moveTo(x + pts[0][0] * mm, y + pts[0][1] * mm)
    for px, py in pts[1:]:
        p.lineTo(x + px * mm, y + py * mm)
    p.close()
    c.drawPath(p, stroke=1, fill=0)
    # grip teeth
    c.setStrokeColor(GREY)
    for i in range(3):
        c.line(x + 1 * mm, y + (h * 0.35 + i * 4) * mm, x + 4 * mm, y + (h * 0.35 + i * 4 + 2) * mm)


def draw_part(c, part, x, y, copy_i):
    w, h = part["w"], part["h"]
    c.setStrokeColor(black)
    c.setLineWidth(1.1)
    c.setDash()
    if part.get("circle"):
        c.circle(x + w / 2 * mm, y + h / 2 * mm, w / 2 * mm, stroke=1, fill=0)
    elif part.get("finger"):
        finger_path(c, x, y, w, h)
    elif part.get("r"):
        c.roundRect(x, y, w * mm, h * mm, part["r"] * mm, stroke=1, fill=0)
    else:
        c.rect(x, y, w * mm, h * mm, stroke=1, fill=0)
    for f in part["feats"]:
        draw_feature(c, x, y, f)
    # label under the part
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 6.5)
    c.drawString(x, y - 7, f"{part['code']}  {copy_i + 1}/{part['qty']}")
    c.setFillColor(GREY)
    c.setFont("Helvetica", 5.5)
    name = part["name"] if c.stringWidth(part["name"], "Helvetica", 5.5) < max(w * mm, 60) else part["name"][:26] + "…"
    c.drawString(x, y - 13, f"{name}  ({w:g}×{h:g})")


def page_header(c, title, page_no):
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(MARGIN, PAGE_H - MARGIN + 2, f"SKYNET UNIT-01 // CARDBOARD BODY // {title}")
    c.setFillColor(GREY)
    c.setFont("Helvetica", 7)
    c.drawRightString(PAGE_W - MARGIN, PAGE_H - MARGIN + 2,
                      f"PRINT AT 100% (no 'fit to page')   page {page_no}")
    # 50 mm calibration bar
    c.setStrokeColor(black)
    c.setLineWidth(0.8)
    bx, by = PAGE_W - MARGIN - 50 * mm, 6 * mm
    c.line(bx, by, bx + 50 * mm, by)
    c.line(bx, by - 2, bx, by + 2)
    c.line(bx + 50 * mm, by - 2, bx + 50 * mm, by + 2)
    c.setFont("Helvetica", 6)
    c.setFillColor(black)
    c.drawCentredString(bx + 25 * mm, by + 3, "50 mm  (measure to check scale)")
    c.setFillColor(GREY)
    c.drawString(MARGIN, by, "BLACK = cut outline    ORANGE = cut out / drill    3 mm corrugated board")


def overview(c):
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 20)
    c.drawString(MARGIN, PAGE_H - 30 * mm, "SKYNET UNIT-01")
    c.setFillColor(GREY)
    c.setFont("Helvetica", 9)
    c.drawString(MARGIN, PAGE_H - 36 * mm, "1 ft (≈307 mm) cardboard robot body  //  phone face  //  8 servos  //  ESP32 + PCA9685")

    # front view at 1:2
    s = 0.5 * mm
    cx = 62 * mm
    base = 72 * mm
    c.setLineWidth(1)

    def box(x, y, w, h, fill=LIGHT, stroke=TEAL, r=0):
        c.setFillColor(fill)
        c.setStrokeColor(stroke)
        if r:
            c.roundRect(x, y, w, h, r, stroke=1, fill=1)
        else:
            c.rect(x, y, w, h, stroke=1, fill=1)

    # feet, legs
    for sx in (-1, 1):
        box(cx + sx * 30 * s - 35 * s, base, 70 * s, 12 * s, r=4 * s)
        box(cx + sx * 30 * s - 20 * s, base + 12 * s, 40 * s, 75 * s)
    ty = base + 87 * s
    box(cx - 65 * s, ty, 130 * s, 110 * s)                       # torso
    c.setStrokeColor(ORANGE)
    for i in range(3):
        c.line(cx - 30 * s, ty + (72 + i * 10) * s, cx + 30 * s, ty + (72 + i * 10) * s)
    c.setFillColor(ORANGE)
    c.circle(cx, ty + 42 * s, 5 * s, stroke=0, fill=1)
    # arms
    for sx in (-1, 1):
        ax = cx + sx * (65 + 18) * s
        c.setFillColor(LIGHT)
        c.setStrokeColor(TEAL)
        c.circle(ax, ty + 92 * s, 18 * s, stroke=1, fill=1)
        box(ax - 15 * s, ty + 92 * s - 55 * s - 8 * s, 30 * s, 55 * s)
        box(ax - 13 * s, ty + 92 * s - 55 * s - 8 * s - 50 * s, 26 * s, 50 * s)
        c.setStrokeColor(INDIGO)
        gy = ty + 92 * s - 113 * s
        c.line(ax - 8 * s, gy, ax - 10 * s, gy - 30 * s)
        c.line(ax + 8 * s, gy, ax + 10 * s, gy - 30 * s)
    # neck + head
    ny = ty + 110 * s
    box(cx - 25 * s, ny, 50 * s, 22 * s)
    hy = ny + 22 * s
    box(cx - 85 * s, hy, 170 * s, 85 * s, fill=Color(0.04, 0.16, 0.15), stroke=TEAL, r=4 * s)
    c.setFillColor(Color(0.06, 0.3, 0.28))
    c.roundRect(cx - 75 * s, hy + 9 * s, 150 * s, 70 * s, 6 * s, stroke=0, fill=1)
    c.setFillColor(Color(0.37, 0.92, 0.83))                     # the phone face: two eyes + mouth line
    c.circle(cx - 30 * s, hy + 50 * s, 9 * s, stroke=0, fill=1)
    c.circle(cx + 30 * s, hy + 50 * s, 9 * s, stroke=0, fill=1)
    c.rect(cx - 25 * s, hy + 24 * s, 50 * s, 3 * s, stroke=0, fill=1)
    for sx in (-1, 1):
        box(cx + sx * (85 + 7) * s - 7 * s, hy + 12 * s, 14 * s, 60 * s, r=4 * s)
    c.setFillColor(GREY)
    c.setFont("Helvetica", 7)
    c.drawCentredString(cx, base - 8 * mm, "FRONT VIEW  1:2   (height 307 mm, width 236 mm)")

    # parts index + servo map, right column
    x0, y = 120 * mm, PAGE_H - 50 * mm
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(x0, y, "PARTS INDEX")
    y -= 5 * mm
    group = None
    for p in PARTS:
        if p["group"] != group:
            group = p["group"]
            y -= 1.5 * mm
            c.setFillColor(INDIGO)
            c.setFont("Helvetica-Bold", 7.5)
            c.drawString(x0, y, group)
            y -= 3.6 * mm
        c.setFillColor(black)
        c.setFont("Helvetica", 7)
        c.drawString(x0, y, f"{p['code']:<4} x{p['qty']:<2} {p['name']}")
        c.drawRightString(PAGE_W - MARGIN, y, f"{p['w']:g}×{p['h']:g}")
        y -= 3.4 * mm

    y -= 3 * mm
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 10)
    c.drawString(x0, y, "SERVO MAP  (PCA9685 channel)")
    y -= 5 * mm
    c.setFont("Helvetica", 7)
    c.setFillColor(black)
    for line in ("0  neck pan      MG996R  (T3)", "1  neck tilt     MG996R  (N2)",
                 "2  L shoulder    MG90S   (T5)", "3  L elbow       MG90S   (A1)",
                 "4  L gripper     MG90S   (F1)", "5  R shoulder    MG90S   (T5)",
                 "6  R elbow       MG90S   (A1)", "7  R gripper     MG90S   (F1)"):
        c.drawString(x0, y, line)
        y -= 3.4 * mm

    # build notes, bottom left
    y = 20 * mm
    c.setFillColor(TEAL)
    c.setFont("Helvetica-Bold", 9)
    c.drawString(MARGIN, y + 18 * mm, "BUILD NOTES")
    c.setFillColor(black)
    c.setFont("Helvetica", 6.8)
    notes = [
        "1. Print every page at 100%. Check the 50 mm bar. Tape to board, cut black lines, cut out orange shapes.",
        "2. Measure your phone's screen first; resize the H1/H2 window if needed (keep 10 mm board around it).",
        "3. Glue boxes with a hot-glue gun: walls inside the big faces (sizes already allow for 3 mm board).",
        "4. Glue an R1/R2 plate behind every servo cutout. Bare cardboard tears under servo force.",
        "5. Servo power: 5 V 5 A supply to the PCA9685 V+ with the switch in T2. Join ESP32 GND to servo GND.",
        "6. Centre every servo (90 deg) BEFORE fixing horns, then attach the arm/head at its neutral pose.",
    ]
    for i, n in enumerate(notes):
        c.drawString(MARGIN, y + (12 - i * 3.4) * mm, n)


def layout_pages(c):
    """Pack every copy of every part onto A4 pages: tallest first, and smaller parts fill the space
    left on earlier shelves of the same page before a new shelf or page is opened."""
    items = [(p, i) for p in PARTS for i in range(p["qty"])]
    items.sort(key=lambda it: (-it[0]["h"], -it[0]["w"]))
    right = PAGE_W - MARGIN
    top = PAGE_H - MARGIN - 10 * mm
    bottom = MARGIN + 8 * mm
    gap, label_h = 5 * mm, 16
    pages = []                                   # each page: list of shelves [y_top, height, x_next]

    def new_page():
        pages.append({"shelves": [], "parts": []})
        return pages[-1]

    page = new_page()
    for part, i in items:
        w, h = part["w"] * mm, part["h"] * mm
        slot_w = max(w, 34 * mm)
        placed = False
        for pg in pages:                         # first fit: any page, any shelf with room
            for sh in pg["shelves"]:
                if h <= sh[1] and sh[2] + slot_w <= right:
                    pg["parts"].append((part, i, sh[2], sh[0] - h))
                    sh[2] += slot_w + gap
                    placed = True
                    break
            if placed:
                break
            used = sum(sh[1] + label_h + gap for sh in pg["shelves"])
            if top - used - h - label_h >= bottom:   # open a new shelf on this page
                y_top = top - used
                pg["shelves"].append([y_top, h, MARGIN + slot_w + gap])
                pg["parts"].append((part, i, MARGIN, y_top - h))
                placed = True
                break
        if not placed:
            page = new_page()
            page["shelves"].append([top, h, MARGIN + slot_w + gap])
            page["parts"].append((part, i, MARGIN, top - h))
    for n, pg in enumerate(pages):
        page_header(c, "CUTTING TEMPLATES", n + 2)
        for part, i, x, y in pg["parts"]:
            draw_part(c, part, x, y, i)
        if n < len(pages) - 1:
            c.showPage()
    return len(pages) + 1


def main(out):
    c = canvas.Canvas(out, pagesize=A4)
    c.setTitle("SKYNET Unit-01 cardboard body templates")
    c.setAuthor("Skynet project")
    overview(c)
    page_header(c, "OVERVIEW", 1)
    c.showPage()
    pages = layout_pages(c)
    c.save()
    print("pages", pages)


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "skynet_unit01_templates.pdf")
