"""Skynet's own Chrome window, driven with Playwright.

It uses your installed Google Chrome with a separate profile folder
(skynet/chrome-profile). Log in to TradingView and CoinDCX yourself once in that
window; the logins are remembered there. Skynet never sees or stores passwords.

Playwright must be used from one thread, so all browser work runs on a single
worker thread and callers wait for the result.
"""

import os
import queue
import re
import threading
import time
from concurrent.futures import Future

HERE = os.path.dirname(os.path.abspath(__file__))
PROFILE = os.path.join(HERE, "chrome-profile")
SHOTS = os.path.join(HERE, "screenshots")


class Browser:
    CHANNELS = {"chrome": "chrome", "edge": "msedge"}

    def __init__(self):
        self._q = queue.Queue()
        self._thread = None
        self._ctx = None
        self._page = None
        self.engine = "chrome"   # which installed browser Skynet drives: chrome or edge

    def set_engine(self, name):
        def switch(page):
            if self._ctx:
                try:
                    self._ctx.close()
                except Exception:
                    pass
                self._ctx = None
            self.engine = name
            return f"Controlled browser is now {name}."
        if self._thread is None:
            self.engine = name
            return f"Controlled browser is now {name}."
        return self.call(switch)

    # ------------------------------------------------------------ plumbing
    def call(self, fn, timeout=90):
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        fut = Future()
        self._q.put((fn, fut))
        return fut.result(timeout=timeout)

    def _loop(self):
        from playwright.sync_api import sync_playwright
        pw = sync_playwright().start()
        while True:
            fn, fut = self._q.get()
            try:
                page = self._current(pw)
                fut.set_result(fn(page))
            except Exception as e:
                fut.set_exception(e)

    def _current(self, pw):
        try:
            if self._ctx is not None:
                pages = [p for p in self._ctx.pages if not p.is_closed()]
                self._page = pages[-1] if pages else self._ctx.new_page()
                return self._page
        except Exception:
            self._ctx = None  # the window was closed by hand: start a fresh one
        profile = PROFILE if self.engine == "chrome" else f"{PROFILE}-{self.engine}"
        os.makedirs(profile, exist_ok=True)
        self._ctx = pw.chromium.launch_persistent_context(
            profile, channel=self.CHANNELS[self.engine], headless=False, no_viewport=True,
            args=["--start-maximized", "--disable-blink-features=AutomationControlled"])
        self._page = self._ctx.pages[0] if self._ctx.pages else self._ctx.new_page()
        return self._page

    # ------------------------------------------------------------ actions
    def goto(self, url):
        def go(page):
            page.goto(url, wait_until="domcontentloaded", timeout=45000)
            page.bring_to_front()
            return f"Now viewing {page.title() or url}."
        return self.call(go)

    def read(self, limit=6000):
        def grab(page):
            text = page.inner_text("body", timeout=10000)
            return page.title(), page.url, " ".join(text.split())[:limit]
        return self.call(grab)

    def screenshot(self):
        def shot(page):
            os.makedirs(SHOTS, exist_ok=True)
            path = os.path.join(SHOTS, time.strftime("shot-%Y%m%d-%H%M%S.png"))
            page.screenshot(path=path)
            return f"Visual record saved: {path}"
        return self.call(shot)

    def scroll(self, down=True):
        def sc(page):
            page.mouse.wheel(0, 800 if down else -800)
            return "Scrolled."
        return self.call(sc)

    def back(self):
        return self.call(lambda page: (page.go_back(timeout=20000), "Returned to previous page.")[1])

    def refresh(self):
        return self.call(lambda page: (page.reload(timeout=30000), "Page reloaded.")[1])

    # ------------------------------------------------------------ in-page actions (this tab only)
    @staticmethod
    def _find(page, text, fields=False):
        """Best visible element for `text`: exact names first ("Buy" must not hit "QUICKBUY"),
        then whole word, then partial. With fields=True, input fields are preferred."""
        def layer(exact):
            inputs = [page.get_by_label(text, exact=exact), page.get_by_placeholder(text, exact=exact),
                      page.get_by_role("textbox", name=text, exact=exact),
                      page.get_by_role("spinbutton", name=text, exact=exact)]
            clickables = [page.get_by_role("button", name=text, exact=exact),
                          page.get_by_role("tab", name=text, exact=exact),
                          page.get_by_role("menuitem", name=text, exact=exact),
                          page.get_by_role("link", name=text, exact=exact),
                          page.get_by_title(text, exact=exact), page.get_by_text(text, exact=exact)]
            return inputs + clickables if fields else clickables + inputs
        word = page.get_by_role("button", name=re.compile(rf"\b{re.escape(text)}\b", re.I))
        for loc in layer(True) + [word] + layer(False):
            for i in range(min(loc.count(), 5)):
                el = loc.nth(i)
                if el.is_visible():
                    return el
        raise LookupError(f"No visible button, link or field matching '{text}'.")

    @staticmethod
    def _label(el, fallback):
        try:
            label = el.inner_text(timeout=1000) or el.get_attribute("aria-label") or \
                el.get_attribute("placeholder") or el.get_attribute("title") or fallback
        except Exception:
            label = fallback
        return " ".join(label.split())[:60] or fallback

    def describe(self, text, fields=False):
        """(label, url) of what `text` would hit, without touching it: used for confirmations."""
        def look(page):
            return self._label(self._find(page, text, fields), text), page.url
        return self.call(look)

    def click(self, text):
        def ck(page):
            el = self._find(page, text)
            label = self._label(el, text)
            el.click(timeout=8000)
            page.wait_for_timeout(600)
            return f"Clicked '{label}'."
        return self.call(ck)

    def fill(self, field, value):
        def fl(page):
            el = self._find(page, field, fields=True)
            label = self._label(el, field)
            el.click(timeout=8000)
            el.fill("", timeout=5000)
            el.press_sequentially(value, delay=60)
            return f"Entered '{value}' in '{label}'."
        return self.call(fl)

    def press(self, key):
        def pr(page):
            page.keyboard.press(key)
            page.wait_for_timeout(600)
            return f"Pressed {key}."
        return self.call(pr)

    def current_url(self):
        return self.call(lambda page: page.url)

    def close(self):
        def cl(page):
            ctx, self._ctx = self._ctx, None
            if ctx:
                ctx.close()
            return "Browser terminated."
        return self.call(cl)


browser = Browser()
