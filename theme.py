"""Colour themes for Skynet's console. Switch live with "theme teal" / "theme neon" (saved in prefs.json).

C is the active palette. Every drawing function reads its colours from C (or from the module constants
that apply() rewrites), so a switch takes effect on the next frame, no restart needed.

Keys
    primary     accent for titles, highlights, active controls
    secondary   bars and meters
    accent      warnings / attention (critical threat, hot CPU)
    ink         strongest text: values, headings
    text        body text
    muted       labels, hints, inactive controls
    surface     panels and cards
    page        the window behind the panels
    border      panel and control outlines
    track       empty part of bars, inactive chips
    chip_on     active chip / selected row background
    field       input box background
    stage       the centre "display" Skynet's face lives on
    stage_fg    text drawn straight on the stage (title, status line)
"""


def _hex(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


MIN_SPACING = 10


PALETTES = {
    # legacy palette name retained for saved preferences; it now uses the crimson theme too
    "neon": dict(primary=_hex("#df1e5a"), secondary=_hex("#a0003b"), accent=_hex("#fa7b8d"),
                 ink=_hex("#ffe8ed"), text=_hex("#efc3ce"), muted=_hex("#a76578"),
                 surface=_hex("#11060a"), surface_alt=_hex("#1d080f"), page=_hex("#020504"),
                 border=_hex("#451321"), track=_hex("#300813"), chip_on=_hex("#52001b"),
                 field=_hex("#0a0305"), stage=_hex("#020504"), stage_fg=_hex("#fa7b8d"),
                 good=_hex("#fa7b8d"), human=_hex("#df1e5a"), buy_bg=_hex("#230914"),
                 buy_edge=_hex("#df1e5a"), sell_bg=_hex("#300813"), sell_edge=_hex("#fa7b8d")),
    # dark crimson palette sampled from the Paper Heart reference
    "teal": dict(primary=_hex("#df1e5a"), secondary=_hex("#a0003b"), accent=_hex("#fa7b8d"),
                 ink=_hex("#ffe8ed"), text=_hex("#efc3ce"), muted=_hex("#a76578"),
                 surface=_hex("#11060a"), surface_alt=_hex("#1d080f"), page=_hex("#020504"),
                 border=_hex("#451321"),
                 track=_hex("#300813"), chip_on=_hex("#52001b"), field=_hex("#0a0305"),
                 stage=_hex("#020504"), stage_fg=_hex("#fa7b8d"), good=_hex("#fa7b8d"), human=_hex("#df1e5a"),
                 buy_bg=_hex("#230914"), buy_edge=_hex("#df1e5a"), sell_bg=_hex("#300813"),
                 sell_edge=_hex("#fa7b8d")),
}

NAME = "teal"
C = dict(PALETTES[NAME])


def apply(name):
    """Make `name` the active palette. Returns the name actually applied."""
    global NAME
    if not isinstance(name, str) or name not in PALETTES:
        name = "teal"
    NAME = name
    C.clear()
    C.update(PALETTES[name])
    import dashboard
    import face

    dashboard.RED, dashboard.DIM, dashboard.TEXT = C["primary"], C["muted"], C["text"]
    dashboard.HUMAN, dashboard.PANEL_BG, dashboard.EDGE = C["human"], C["surface"], C["border"]
    dashboard.GREEN = C["good"]
    dashboard.SECONDARY = C["secondary"]
    dashboard.PAGE_BG = C["page"]
    dashboard.TRACK_BG = C["track"]
    dashboard.CHIP_BG = C["surface_alt"]
    dashboard.CHIP_ON = C["chip_on"]
    dashboard.MIN_SPACING = MIN_SPACING
    dashboard.BUY_BG, dashboard.BUY_EDGE = C["buy_bg"], C["buy_edge"]
    dashboard.SELL_BG, dashboard.SELL_EDGE = C["sell_bg"], C["sell_edge"]

    face.BG = C["stage"]
    # the face glows in the theme's colours (originals kept so "neon" restores them exactly)
    if not hasattr(face, "_NEON_STATE"):
        face._NEON_STATE, face._NEON_EMO = dict(face.STATE_TINT), dict(face.EMOTION_TINT)
    face.STATE_TINT.clear()
    face.EMOTION_TINT.clear()
    if name == "teal":
        face.STATE_TINT.update(idle=(132, 12, 48), speaking=(160, 20, 60), thinking=(100, 5, 34),
                               listening=(145, 16, 52))
        rose, wine, blush = (135, 10, 45), (90, 5, 28), (165, 20, 58)
        for emo in face._NEON_EMO:
            face.EMOTION_TINT[emo] = blush if emo in ("anger", "contempt", "determination", "disgust") else \
                wine if emo in ("sadness", "loneliness", "shame", "confusion", "boredom", "fear") else rose
    else:
        face.STATE_TINT.update(face._NEON_STATE)
        face.EMOTION_TINT.update(face._NEON_EMO)
    return name
