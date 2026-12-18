"""Live code reload: apply edits to Skynet's code while it keeps running.

- "reload" / F9: every changed module is compile-checked first (a syntax error aborts with nothing
  touched), then reloaded in dependency order. Live objects (the paper desk, alert centre, news watch,
  trade planner, self-model, journal, the open window itself) are kept and switched to the new code,
  so the login, the open chat, alerts and memory all stay as they are.
- Auto-reload: a watcher notices saved .py files and the app reloads them by itself when idle.
- Some modules hold hardware or security state (voice, microphone, camera, the browser, the lock).
  Changes there need a quick restart; Skynet says so instead of reloading them.
- App.__init__ runs only at start: attributes added there do not exist yet in the running window.
  reload() reports them, so a quick restart can be done when they matter.
"""

import ast
import importlib
import importlib.util
import os
import sys
import threading
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
# dependencies first: a module is reloaded after the modules it imports
ORDER = ["markets", "marketdata", "analyst", "memory", "web", "knowledge_library", "creator", "market_patterns", "answers", "wisdom", "guardian", "judgment", "persona", "honesty", "selfcheck", "selfcommit", "mind", "deepmem", "vision", "agent", "past", "creatorlog", "attachments", "paper", "alerts",
         "news", "learning", "tradeplans", "swarm", "standing", "computer", "powers", "advanced_capabilities", "brain", "mission", "selfmodel", "growth", "existence",
         "perimeter", "journal", "backup", "emergency", "studio", "youtube", "dashboard", "emotions", "fontkit", "ui", "avatar_art", "avatar", "cartoon", "face", "theme"]
NEEDS_RESTART = {"senses", "owner", "browser", "hotreload", "skynet"}   # hardware, security, the reloader itself
APP_FILE = os.path.join(HERE, "app.py")


def _source(name):
    return os.path.join(HERE, name + ".py")


def check(names):
    """Compile every file first. Returns an error message, or '' when all compile."""
    for name in names:
        path = APP_FILE if name == "app" else _source(name)
        try:
            with open(path, encoding="utf-8") as f:
                compile(f.read(), path, "exec")
        except SyntaxError as e:
            return f"{os.path.basename(path)} line {e.lineno}: {e.msg}"
        except OSError as e:
            return f"{os.path.basename(path)}: {e}"
    return ""


def _swap(obj, reloaded):
    """Point a live object at the new version of its class (its data stays as it is)."""
    cls = type(obj)
    mod = sys.modules.get(cls.__module__)
    if mod is None or cls.__module__ not in reloaded:
        return
    new = getattr(mod, cls.__name__, None)
    if isinstance(new, type) and new is not cls:
        try:
            obj.__class__ = new
        except TypeError:
            pass


def _reload_module(name, reloaded):
    mod = sys.modules.get(name)
    if mod is None:
        return
    # module-level singletons (paper.desk, alerts.center, ...) keep running: keep the old objects
    keep = {k: v for k, v in vars(mod).items()
            if not isinstance(v, type) and type(v).__module__ == name and not callable(v)}
    importlib.reload(mod)
    reloaded.add(name)
    for k, old in keep.items():
        _swap(old, reloaded)
        setattr(mod, k, old)


def _init_attrs(path):
    """Names assigned as self.X inside App.__init__ in the file on disk."""
    with open(path, encoding="utf-8") as f:
        tree = ast.parse(f.read())
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == "App":
            for fn in node.body:
                if isinstance(fn, ast.FunctionDef) and fn.name == "__init__":
                    return {t.attr for n in ast.walk(fn) if isinstance(n, (ast.Assign, ast.AnnAssign))
                            for t in (n.targets if isinstance(n, ast.Assign) else [n.target])
                            if isinstance(t, ast.Attribute) and isinstance(t.value, ast.Name) and t.value.id == "self"}
    return set()


def reload(app, changed=None):
    """Reload modules (all of ORDER, or only `changed` names) and the App class.
    Returns (ok, report)."""
    names = [n for n in ORDER if changed is None or n in changed]
    with_app = changed is None or "app" in changed
    skipped = sorted(set(changed or ()) & NEEDS_RESTART)
    err = check(names + (["app"] if with_app else []))
    if err:
        return False, f"Reload aborted, nothing changed. Code error: {err}"
    reloaded = set()
    try:
        for name in names:
            _reload_module(name, reloaded)
        if "theme" in names:
            # Reload the selected palette into the modules used by the live window.
            app_module = sys.modules.get("app")
            if app_module is not None:
                prefs = getattr(app, "prefs", {})
                selected = prefs.get("theme", "teal") if isinstance(prefs, dict) else "teal"
                apply = getattr(app_module, "apply_theme", None)
                if apply:
                    apply(selected)
                face_obj = getattr(app, "face", None)
                face_module = sys.modules.get("face")
                if face_obj is not None and face_module is not None and face_obj.style not in ("avatar", "cartoon"):
                    palette = face_module.STATE_TINT
                    face_obj.tint[:] = palette.get(face_obj.state, palette["idle"])
        old_cls = type(app)
        if with_app:
            spec = importlib.util.spec_from_file_location("skynet_app_live", APP_FILE)
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)          # __name__ is not "__main__": nothing starts
            sys.modules["skynet_app_live"] = mod
            app._prev_class, app._reloaded_at = old_cls, time.monotonic()
            app.__class__ = mod.App
            heal = getattr(app, "after_reload", None)     # create attributes the new code expects
            if heal:
                heal()
        # live objects held by the window and the brain switch to their new classes
        holders = [app, getattr(app, "brain", None), getattr(getattr(app, "brain", None), "core", None)]
        for holder in [h for h in holders if h is not None]:
            for value in list(vars(holder).values()):
                _swap(value, reloaded)
    except Exception as e:
        tb = traceback.extract_tb(e.__traceback__)[-1]
        return False, f"Reload fault in {os.path.basename(tb.filename)} line {tb.lineno}: {e}"
    parts = [f"Code reloaded: {', '.join(names + (['app'] if with_app else [])) or 'nothing changed'}."]
    if with_app:
        missing = sorted(a for a in _init_attrs(APP_FILE) if not hasattr(app, a))
        if missing:
            parts.append(f"New startup settings need a quick restart: {', '.join(missing[:6])}.")
    if skipped:
        parts.append(f"{', '.join(s + '.py' for s in skipped)} changed: those need a quick restart.")
    return True, " ".join(parts)


def restart_command(fast=True):
    """Arguments to launch a fresh Skynet (fast = skip the boot sequence)."""
    return [sys.executable, APP_FILE] + (["--fast"] if fast else [])


class Watcher:
    """Polls the project's .py files once a second and reports saved files (after they settle)."""

    def __init__(self, on_change):
        self.on_change = on_change
        self.enabled = True
        self._stamps = self._scan()
        self._pending = {}
        threading.Thread(target=self._loop, daemon=True).start()

    @staticmethod
    def _scan():
        out = {}
        for f in os.listdir(HERE):
            if f.endswith(".py"):
                try:
                    out[f[:-3]] = os.path.getmtime(os.path.join(HERE, f))
                except OSError:
                    pass
        return out

    def _loop(self):
        while True:
            time.sleep(1.0)
            now = self._scan()
            for name, ts in now.items():
                if self._stamps.get(name) != ts:
                    self._pending[name] = time.monotonic()    # wait until the editor finishes writing
            self._stamps = now
            ready = {n for n, t in self._pending.items() if time.monotonic() - t >= 1.0}
            if ready and self.enabled:
                for n in ready:
                    self._pending.pop(n, None)
                self.on_change(sorted(ready))
            elif ready:
                for n in ready:
                    self._pending.pop(n, None)
