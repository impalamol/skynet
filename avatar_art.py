"""SVG artwork for Skynet's avatar, a cartoon likeness of the creator's reference portrait: a man with crimson
holographic skin, thick dark wavy hair swept up, thick eyebrows, dark eyes, full beard with moustache and goatee,
a dark shirt, and crimson rim light on the shoulders and hair (the holographic look of the reference).

Rendered ONCE per window size (pygame.image.load_sized_svg). Notes for pygame's SVG renderer (nanosvg):
gradients must use gradientUnits="userSpaceOnUse"; transparency on a GRADIENT fill is ignored.
Eyes, brows, mouth and moustache move every frame (avatar.py), on top of these layers.
viewBox 0 0 400 500; head centre x = 200.
"""

VIEW = (400, 500)
EYES = ((171, 216), (229, 216))
EYE_W, EYE_H = 15.0, 6.6
BROWS = (((147, 199), (190, 193)), ((210, 193), (253, 199)))   # (outer, inner) left; (inner, outer) right
MOUTH = (200, 286)
MOUTH_W = 17

FACE_D = ("M200,136 C247,136 273,164 277,204 C281,240 275,268 263,292 C249,322 227,344 200,348 "
          "C173,344 151,322 137,292 C125,268 119,240 123,204 C127,164 153,136 200,136 Z")
HAIR_D = ("M118,238 C94,190 96,108 150,78 C182,58 240,56 272,80 C316,108 318,182 292,240 "
          "C290,212 282,190 270,174 C256,160 238,154 220,156 C202,150 176,154 158,166 C142,178 130,204 118,238 Z")
BEARD_D = ("M124,230 C124,256 130,276 140,294 C154,326 176,356 200,364 C224,356 246,326 260,294 "
           "C270,276 276,256 276,230 L270,238 C268,262 260,282 248,298 C238,292 222,288 210,291 L190,291 "
           "C178,288 162,292 152,298 C140,282 132,262 130,238 Z")
NECK_D = "M168,334 C170,356 166,374 160,392 L240,392 C234,374 230,356 232,334 Z"
SHOULDERS_D = "M30,500 L40,446 C56,410 104,394 160,388 L240,388 C296,394 344,410 360,446 L370,500 Z"


def _svg(body, defs=""):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="400" height="500" viewBox="0 0 400 500">'
            f'<defs>{defs}</defs>{body}</svg>').encode()


def _lin(id_, x1, y1, x2, y2, stops):
    s = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    return f'<linearGradient id="{id_}" gradientUnits="userSpaceOnUse" x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}">{s}</linearGradient>'


def _rad(id_, cx, cy, r, stops):
    s = "".join(f'<stop offset="{o}" stop-color="{c}"/>' for o, c in stops)
    return f'<radialGradient id="{id_}" gradientUnits="userSpaceOnUse" cx="{cx}" cy="{cy}" r="{r}">{s}</radialGradient>'


SKIN = [(0, "#fa7b8d"), (0.45, "#df1e5a"), (0.8, "#a0003b"), (1, "#52001b")]


def body():
    defs = (_lin("neck", 0, 330, 0, 392, [(0, "#a0003b"), (0.4, "#df1e5a"), (1, "#52001b")])
            + _lin("shirt", 0, 388, 0, 500, [(0, "#1d1015"), (0.6, "#0d070a"), (1, "#050304")]))
    b = [f'<path d="{NECK_D}" fill="url(#neck)"/>',
         '<path d="M176,340 C186,350 214,350 224,340" stroke="#52001b" stroke-width="7" fill="none"/>',
         f'<path d="{SHOULDERS_D}" fill="url(#shirt)"/>',
         '<path d="M160,388 C176,402 224,402 240,388" stroke="#35131f" stroke-width="5" fill="none"/>']
    return _svg("".join(b), defs)


def rim():
    """Crimson rim light alone (blurred and added by avatar.py for the holographic glow)."""
    b = ['<path d="M40,446 C56,410 104,394 160,388" stroke="#df1e5a" stroke-width="3" fill="none" stroke-linecap="round"/>',
         '<path d="M360,446 C344,410 296,394 240,388" stroke="#df1e5a" stroke-width="3" fill="none" stroke-linecap="round"/>',
]
    return _svg("".join(b))


def head():
    defs = (_rad("skin", 196, 222, 150, SKIN)
            + _rad("earL", 116, 236, 26, [(0, "#df1e5a"), (1, "#52001b")])
            + _rad("earR", 284, 236, 26, [(0, "#df1e5a"), (1, "#52001b")])
            + _lin("hair", 0, 58, 0, 240, [(0, "#2a1019"), (0.5, "#16080d"), (1, "#050304")])
            + _lin("beard", 0, 226, 0, 364, [(0, "#211017"), (1, "#050304")]))
    b = ['<path d="M124,214 C110,208 104,232 110,252 C114,266 124,268 129,258 Z" fill="url(#earL)"/>',
         '<path d="M276,214 C290,208 296,232 290,252 C286,266 276,268 271,258 Z" fill="url(#earR)"/>',
         '<path d="M119,224 C113,228 113,242 117,252" stroke="#52001b" stroke-width="2" fill="none"/>',
         '<path d="M281,224 C287,228 287,242 283,252" stroke="#52001b" stroke-width="2" fill="none"/>',
         f'<path d="{FACE_D}" fill="url(#skin)"/>',
         # forehead and cheek light, eye shadows, nose
         '<path d="M170,170 C186,164 214,164 230,170" stroke="#fa7b8d" stroke-width="4" fill="none" stroke-linecap="round"/>',
         '<ellipse cx="171" cy="214" rx="22" ry="12" fill="#52001b"/>',
         '<ellipse cx="229" cy="214" rx="22" ry="12" fill="#52001b"/>',
         '<ellipse cx="171" cy="212" rx="19" ry="9" fill="#a0003b"/>',
         '<ellipse cx="229" cy="212" rx="19" ry="9" fill="#a0003b"/>',
         '<path d="M197,212 C196,232 194,246 191,256" stroke="#fa7b8d" stroke-width="3" fill="none" stroke-linecap="round"/>',
         '<path d="M186,260 C182,256 182,250 187,248" stroke="#52001b" stroke-width="2.4" fill="none" stroke-linecap="round"/>',
         '<path d="M214,260 C218,256 218,250 213,248" stroke="#52001b" stroke-width="2.4" fill="none" stroke-linecap="round"/>',
         '<path d="M188,262 C193,266 197,264 200,266 C203,264 207,266 212,262" stroke="#52001b" stroke-width="2.6" fill="none" stroke-linecap="round"/>',
         '<ellipse cx="200" cy="254" rx="10" ry="7" fill="#fa7b8d"/>',
         # beard (stubble edge as fine dots), goatee below the lip
         f'<path d="{BEARD_D}" fill="none" stroke="#32101b" stroke-width="9" stroke-linejoin="round"/>',
         f'<path d="{BEARD_D}" fill="none" stroke="#17080d" stroke-width="4" stroke-linejoin="round"/>',
         f'<path d="{BEARD_D}" fill="url(#beard)"/>']
    b.append('<path d="M186,306 C192,316 208,316 214,306 C212,326 206,340 200,342 C194,340 188,326 186,306 Z" fill="#050303"/>')
    # hair: a voluminous dark wave swept up, with lighter strand lines
    b.append(f'<path d="{HAIR_D}" fill="url(#hair)"/>')
    for cx, cy, r in ((146, 92, 22), (176, 72, 24), (210, 66, 25), (244, 72, 24), (274, 94, 22), (292, 132, 18),
                      (110, 134, 16), (124, 104, 18)):
        b.append(f'<circle cx="{cx}" cy="{cy}" r="{r}" fill="#171014"/>')
        b.append(f'<path d="M{cx - r * 0.7:.0f},{cy - r * 0.2:.0f} C{cx - r * 0.3:.0f},{cy - r * 0.8:.0f} '
                 f'{cx + r * 0.4:.0f},{cy - r * 0.8:.0f} {cx + r * 0.7:.0f},{cy - r * 0.1:.0f}" stroke="#4b1425" '
                 f'stroke-width="2.2" fill="none" stroke-linecap="round"/>')
    for d in ("M150,150 C168,118 210,104 252,118", "M140,176 C156,136 196,120 238,128",
              "M166,98 C196,86 236,88 262,104", "M246,150 C266,140 280,156 284,186",
              "M134,190 C134,160 146,140 166,128", "M206,112 C232,110 256,122 270,146"):
        b.append(f'<path d="{d}" stroke="#3a1a24" stroke-width="2.4" fill="none" stroke-linecap="round"/>')
    return _svg("".join(b), defs)


LAYERS = {"body": body, "head": head, "rim": rim}
