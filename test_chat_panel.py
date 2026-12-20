"""Regression test: the chat panel must stay fast in long chats and draw exactly what it drew before caching.

Long chats used to slow SKYNET down because draw_chat_panel re-wrapped every message word by word on every frame
(measured: ~190 ms per frame at 600 messages, i.e. about 5 FPS). Wrapped rows are now cached per message.
The App methods are taken from app.py itself (no microphone, camera or model is started). Needs pygame.
"""
import ast
import os
import random
import re
import time
import types
import unittest
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
import pygame

HERE = Path(__file__).resolve().parent
NAMES = {"wrap", "draw_chat_panel", "pick", "stamp_text", "draw_chat_scrollbar", "chat_entry_rows"}


def load_panel():
    tree = ast.parse((HERE / "app.py").read_text(encoding="utf-8"))
    app_cls = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "App")
    methods = [n for n in app_cls.body if isinstance(n, ast.FunctionDef) and n.name in NAMES]
    mod = ast.Module(body=[ast.ClassDef(name="Panel", bases=[], keywords=[], body=methods, decorator_list=[])],
                     type_ignores=[])
    theme = types.SimpleNamespace(C={"surface_alt": (20, 10, 14), "border": (90, 40, 50), "muted": (120, 80, 90),
                                     "chip_on": (60, 20, 30)}, MIN_SPACING=6)
    g = {"pygame": pygame, "time": time, "re": re, "RED": (223, 30, 90), "DIM": (167, 101, 120),
         "TEXT": (239, 195, 206), "HUMAN": (250, 123, 141), "DEVANAGARI": re.compile("[\u0900-\u097F]"), "theme": theme}
    exec(compile(ast.fix_missing_locations(mod), "app.py", "exec"), g)
    return g["Panel"], {m.name for m in methods}


WORDS = ("research verification source claim evidence system model memory recursive improvement network page "
         "result independent report status market signal context answer question creator analysis").split()


def chat(panel_cls, n, seed=7):
    rng = random.Random(seed)
    p = panel_cls()
    p.screen = pygame.Surface((1920, 1032))
    p.font, p.small, p.font_dv = pygame.font.Font(None, 22), pygame.font.Font(None, 18), pygame.font.Font(None, 22)
    p.scroll, p.stamps, p.log = 0, {}, []
    for i in range(n):
        size = 120 if i % 20 == 19 else rng.randint(8, 60)
        who = "AMOL" if i % 2 == 0 else "SKYNET"
        e = [who, " ".join(rng.choice(WORDS) for _ in range(size))]
        p.log.append(e)
        p.stamps[id(e)] = time.time()
    return p


class ChatPanelTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pygame.init()
        cls.Panel, cls.found = load_panel()

    def test_methods_present(self):
        self.assertEqual(self.found, NAMES)

    def test_cached_rows_equal_freshly_wrapped_rows(self):
        p = chat(self.Panel, 80)
        width = 518
        first = [row for e in p.log for row in p.chat_entry_rows(e, width)]
        again = [row for e in p.log for row in p.chat_entry_rows(e, width)]
        self.assertEqual(first, again)
        p._chat_row_cache.clear()
        fresh = [row for e in p.log for row in p.chat_entry_rows(e, width)]
        self.assertEqual(first, fresh)

    def test_changed_text_and_width_are_rewrapped(self):
        p = chat(self.Panel, 10)
        e = p.log[-1]
        before = p.chat_entry_rows(e, 518)
        e[1] = e[1] + " streamed tail words"            # the answer being streamed changes in place
        after = p.chat_entry_rows(e, 518)
        self.assertNotEqual(before, after)
        self.assertIn("tail", " ".join(r[0] for r in after))
        narrow = p.chat_entry_rows(e, 200)
        self.assertGreater(len(narrow), len(after))

    def test_copy_buttons_point_at_the_live_entry(self):
        p = chat(self.Panel, 6)
        p.draw_chat_panel(pygame.Rect(1300, 60, 600, 900))
        live = {id(e) for e in p.log}
        self.assertTrue(p.copy_buttons)
        self.assertTrue(all(id(entry) in live for _, entry, _ in p.copy_buttons))

    def test_cache_forgets_removed_lines(self):
        p = chat(self.Panel, 50)
        p.draw_chat_panel(pygame.Rect(1300, 60, 600, 900))
        del p.log[:45]
        for _ in range(3):
            p.log.append(["AMOL", "short"])
            p.stamps[id(p.log[-1])] = time.time()
        p.chat_entry_rows(p.log[-1], 518)
        self.assertLessEqual(len(p._chat_row_cache), 2 * len(p.log) + 201)

    def test_long_chat_frame_stays_fast(self):
        p = chat(self.Panel, 600)
        r = pygame.Rect(1300, 60, 600, 900)
        p.draw_chat_panel(r)                             # first frame wraps everything once
        t = time.perf_counter()
        for _ in range(10):
            p.draw_chat_panel(r)
        per_frame = (time.perf_counter() - t) / 10
        # Before caching this took ~190 ms; keep a generous bound so slow machines do not fail spuriously.
        self.assertLess(per_frame, 0.05, f"{per_frame * 1000:.1f} ms per frame at 600 messages")


if __name__ == "__main__":
    unittest.main(verbosity=1)
