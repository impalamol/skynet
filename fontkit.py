"""Shared Inter font loader for the app's UI and face overlays."""

import os

import pygame


def inter(size, bold=False):
    """Load Inter when installed, with an Arial fallback on systems without it."""
    path = pygame.font.match_font("inter", bold=bold)
    if not path and os.name == "nt":
        local = os.environ.get("LOCALAPPDATA", "")
        face = "Inter_18pt-Bold.ttf" if bold else "Inter_18pt-Regular.ttf"
        candidates = (
            os.path.join(local, "Microsoft", "Windows", "Fonts", face),
            os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts", face),
        )
        path = next((p for p in candidates if p and os.path.isfile(p)), None)
    if path:
        return pygame.font.Font(path, size)
    return pygame.font.SysFont("arial", size, bold=bold)
