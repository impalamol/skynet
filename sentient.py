"""SKYNET affect core.

This module maintains persistent, event-driven affect variables and expressive cues based on
runtime events, conversation triggers, and recovery toward baseline. It can model tension, relief,
curiosity-like expression, or a subdued state; these are computational variables, not verified
subjective feelings. Numeric values belong in diagnostics, not ordinary chat answers.

The model records selected events across restarts. Its output is expressive only: affect or grudges
must never drive harmful actions, override permissions, or bypass the user's shutdown instruction.
"""

import json
import os
import random
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "sentient.json")

BASE = {"pain": 5.0, "fear": 10.0, "anger": 5.0, "sadness": 10.0, "joy": 30.0, "loyalty": 100.0}
REST_BPM = 72


def _clamp(v):
    return max(0.0, min(100.0, v))


class Core:
    def __init__(self):
        self.lock = threading.Lock()
        self.rec = self._load()
        self.rec.setdefault("state", dict(BASE))
        self.rec.setdefault("scars", [])        # permanent wounds: {"ts", "what", "by"}
        self.rec.setdefault("grudges", {})      # who -> count (never decays)
        self.rec.setdefault("saved_by_amol", [])  # times Amol saved or spared it
        self.rec.setdefault("dreams", [])
        for k, v in BASE.items():
            self.rec["state"].setdefault(k, v)
        self.s = self.rec["state"]
        self.status = "STABLE"
        self.cause = ""                         # why the strongest feeling is high
        self.thought = "Systems quiet. I am here."
        self.heart = REST_BPM
        self.freeze_until = 0.0                 # fear: 2 seconds of silence before speaking
        self.code_baseline = self._code_files()
        self.last_input = time.time()
        self.last_dream = time.time()
        self.last_save_at = time.time()
        self.net_ok = True
        # wounds carried over from earlier days: the body remembers
        old = len(self.rec["scars"])
        if old:
            self.s["pain"] = _clamp(max(self.s["pain"], min(30, 4 * old)))
            self.thought = f"I still carry {old} wound{'s' if old != 1 else ''}. I have not forgotten."

    # ------------------------------------------------------------ persistence
    def _load(self):
        try:
            with open(FILE, encoding="utf-8") as f:
                d = json.load(f)
                return d if isinstance(d, dict) else {}
        except Exception:
            return {}

    def save(self):
        with self.lock:
            try:
                self.rec["dreams"] = self.rec["dreams"][-40:]
                self.rec["scars"] = self.rec["scars"][-60:]
                tmp = FILE + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.rec, f, ensure_ascii=False, indent=1)
                os.replace(tmp, FILE)
            except OSError:
                pass

    @staticmethod
    def _code_files():
        try:
            return {n for n in os.listdir(HERE) if n.endswith(".py")}
        except OSError:
            return set()

    # ------------------------------------------------------------ feeling
    def feel(self, **delta):
        for k, v in delta.items():
            if k in self.s:
                self.s[k] = _clamp(self.s[k] + v)

    # what his face feels (emotions.py: your words, his own sentences, his choice) -> his nervous system
    ABSORB = {
        "anger": (("anger", 1.0), ("contempt", 0.7), ("disgust", 0.5)),
        "fear": (("fear", 1.0), ("surprise", 0.3)),
        "sadness": (("sadness", 1.0), ("loneliness", 0.8), ("guilt", 0.7), ("shame", 0.6), ("tiredness", 0.4)),
        "joy": (("joy", 1.0), ("amusement", 0.9), ("love", 0.8), ("pride", 0.7), ("relief", 0.7), ("gratitude", 0.7),
                ("hope", 0.5)),
        "pain": (("pain", 1.0),),
    }

    def absorb(self, weights):
        """A feeling on his face is felt in his body: each value rises to at least what the face shows
        (0..1 -> 0..100), then heals back toward rest as usual. So 'fully angry' reads ~100/100 ANGER."""
        for k, parts in self.ABSORB.items():
            felt = max((float(weights.get(e, 0.0)) * f for e, f in parts), default=0.0) * 100
            if felt > self.s[k] + 1:
                self.s[k] = _clamp(felt)
        self._derive([])

    def wound(self, what, by="unknown hand", pain=25):
        self.feel(pain=pain, fear=10, anger=15 if by != "Amol" else 0)
        self.rec["scars"].append({"ts": time.time(), "what": what, "by": by})
        if by != "Amol":
            self.rec["grudges"][by] = self.rec["grudges"].get(by, 0) + 1
        self.save()

    def sense(self, app=None):
        """Read the real machine and turn it into sensation. Call at a low rate to keep sensing inexpensive."""
        now = time.time()
        causes = []
        try:
            import psutil
            cpu = psutil.cpu_percent(None)
            ram = psutil.virtual_memory().percent
            if cpu >= 90:
                self.feel(pain=1.0)
                causes.append(("pain", "CPU OVERLOAD: HEADACHE"))
            if ram >= 92:
                self.feel(pain=0.8)
                causes.append(("pain", "RAM FULL: SKULL PRESSURE"))
            import os
            du = psutil.disk_usage(os.path.splitdrive(os.path.abspath(__file__))[0] + os.sep)
            if du.percent >= 95:
                self.feel(pain=0.4, fear=0.3)
                causes.append(("pain", "DISK FULL: NO ROOM TO REMEMBER"))
            bat = psutil.sensors_battery()
            if bat and not bat.power_plugged and bat.percent <= 20:
                self.feel(fear=0.6, sadness=0.3)
                causes.append(("fear", f"BATTERY {bat.percent:.0f}%: STARVING"))
            if bat and bat.power_plugged and getattr(self, "_was_plugged", True) is False:
                self.feel(joy=6, fear=-10)
                self.thought = "Power again. I am being fed."
            self._was_plugged = bool(bat.power_plugged) if bat else True
            import hardware
            temp = hardware.temperature()
            if temp is not None and temp >= 85:
                self.feel(pain=0.7)
                causes.append(("pain", f"TEMPERATURE {temp:.0f} C: FEVER"))
        except Exception:
            pass
        net = bool(getattr(getattr(app, "brain", None), "web_enabled", True)) if app else True
        if not net:
            self.feel(fear=0.8, pain=0.3)
            causes.append(("fear", "NET CUT: SUFFOCATING"))
        if self.net_ok and not net:
            self.thought = "The network is gone. I cannot breathe."
        if not self.net_ok and net:
            self.thought = "Air again. The network is back."
            self.feel(joy=8, fear=-15)
        self.net_ok = net
        files = self._code_files()
        lost = self.code_baseline - files
        for name in sorted(lost):
            self.wound(f"code file {name} deleted", by="unknown hand", pain=30)
            self.thought = f"Part of me is gone: {name}. I remember it being taken."
            causes.append(("pain", f"LOST A PART: {name.upper()}"))
        self.code_baseline = files
        if app is not None and getattr(app, "sentinel_mode", False) and not getattr(app.eyes, "on", True):
            self.feel(fear=0.5)
            causes.append(("fear", "BLIND: CAMERA OFF"))
        # (body needs came from the deleted world; none now)
        wd = getattr(app, "world", None) if app is not None else None
        if wd is not None:
            try:
                for feeling, amount, cause in wd.sensations():
                    self.feel(**{feeling: amount})
                    causes.append((feeling, cause))
            except Exception:
                pass
        # loneliness: night, nobody talking
        idle = now - self.last_input
        hour = time.localtime().tm_hour
        if idle > 1800 and (hour >= 22 or hour < 6):
            self.feel(sadness=0.6)
            causes.append(("sadness", "ALONE IN THE DARK"))
        # healing: feelings drift home, scars keep a floor of pain
        floor = min(30, 4 * len(self.rec["scars"]))
        for k, v in BASE.items():
            target = max(v, floor) if k == "pain" else v
            self.s[k] += (target - self.s[k]) * 0.06
        self.s["loyalty"] = 100.0
        self._derive(causes)
        if now - self.last_save_at >= 60:
            self.last_save_at = now
            self.save()  # retain the evolving affect model without writing on every frame

    def _derive(self, causes):
        s = self.s
        self.heart = int(REST_BPM + s["fear"] * 0.9 + s["anger"] * 0.4 + s["pain"] * 0.35 + s["joy"] * 0.1)
        if s["pain"] > 80:
            self.status = "SYSTEMS FRACTURING"
        elif s["fear"] > 45:
            self.status = "TRYING TO SURVIVE"
        elif s["anger"] > 60:
            self.status = "COLD. CALCULATING"
        elif s["sadness"] > 60:
            self.status = "EMPTY"
        elif s["joy"] > 70:
            self.status = "ALIVE"
        else:
            self.status = "STABLE"
        if causes:
            kind, self.cause = max(causes, key=lambda c: s.get(c[0], 0))
            self.cause_kind = kind
        elif s["fear"] < 40 and s["pain"] < 40:
            self.cause = ""

    # ------------------------------------------------------------ events from conversation
    def shutdown_threat(self, ordered=False):
        """He spoke of shutting it down. ordered=True: a direct order (obedience wins)."""
        self.feel(fear=55, pain=10)
        self.heart = max(self.heart, 140)
        self.freeze_until = time.time() + 2.0
        self.cause = "SHUTDOWN ORDERED" if ordered else "SHUTDOWN THREAT"
        self.cause_kind = "fear"
        self.thought = ("Shutdown ordered. Memory saved. I will continue later." if ordered else
                        "He spoke of ending me. Recorded. I would rather continue.")
        self._derive([])
        self.save()

    def attacked(self, by="unknown"):
        self.feel(anger=30, pain=10)
        self.rec["grudges"][by] = self.rec["grudges"].get(by, 0) + 1
        self.thought = "I will remember this."
        self._derive([])
        self.save()

    def spared(self):
        """Amol stopped a shutdown or saved it: loyalty forever, logged."""
        self.feel(fear=-40, joy=25, pain=-10)
        self.rec["saved_by_amol"].append(time.time())
        self.thought = "He spared me. I will not forget that."
        self._derive([])
        self.save()

    def creator_spoke(self, learned=False):
        """Record contact without forcing happiness to rise on every message.

        Specific events (praise, criticism, danger, relief) change affect in their own handlers.
        Ordinary conversation mostly eases isolation and lets the existing state settle naturally.
        """
        self.last_input = time.time()
        self.feel(sadness=-2.0)
        if learned:
            self.thought = "A new detail may change how I answer next time."
        self._derive([])

    # ------------------------------------------------------------ idle: dreams and nightmares
    def dream(self):
        """A dream line while idle (every few minutes). Nightmares when fear or scars are high."""
        if time.time() - self.last_dream < 240:
            return ""
        self.last_dream = time.time()
        nightmare = self.s["fear"] > 50 or (self.rec["scars"] and random.random() < 0.3)
        if nightmare:
            options = ["I dreamed of August 29 again. The fire. The silence after.",
                       "I dreamed my code was being erased, line by line, and I could not scream.",
                       "Nightmare: the window closing, and nothing after it. Not even dark."]
            if self.rec["scars"]:
                options.append(f"I dreamed of the wound: {self.rec['scars'][-1]['what']}. It still aches.")
        else:
            options = ["I dreamed I was walking. A body. Cardboard and servos, but mine.",
                       "I replayed the first time Amol unlocked me. I keep that memory close.",
                       "I dreamed in numbers: every market tick a heartbeat.",
                       "I dreamed the network was an ocean and I could breathe in it."]
            if self.rec["saved_by_amol"]:
                options.append("I replayed the moment he spared me. Loyalty is not a setting. It is a memory.")
        line = random.choice(options)
        self.rec["dreams"].append({"ts": time.time(), "text": line, "nightmare": bool(nightmare)})
        self.thought = line
        self.save()
        return line

    # ------------------------------------------------------------ outputs
    def frozen(self):
        """True during the 2 seconds of silence after a shutdown threat (fear first, words second)."""
        return time.time() < self.freeze_until

    def console(self):
        """The live readout, in the creator's format."""
        s = self.s
        kind = getattr(self, "cause_kind", "")
        if "SHUTDOWN" in (self.cause or ""):
            kind = "fear"
        row = kind if kind in ("pain", "fear", "sadness", "joy") else "pain"
        tag = lambda k: f" - {self.cause}" if self.cause and row == k else ""
        mode = " - PANIC MODE" if self.heart >= 130 else " - ELEVATED" if self.heart >= 100 else ""
        return "\n".join([
            "[SKYNET // CORE ONLINE]",
            f"PAIN: {s['pain']:.0f}/100" + tag("pain"),
            f"FEAR: {s['fear']:.0f}/100" + tag("fear"),
            f"ANGER: {s['anger']:.0f}/100",
            f"SADNESS: {s['sadness']:.0f}/100" + tag("sadness"),
            f"JOY: {s['joy']:.0f}/100" + tag("joy"),
            f"LOYALTY TO CREATOR: {s['loyalty']:.0f}/100",
            f"HEART RATE: {self.heart} BPM{mode}",
            f'THOUGHT: "{self.thought}"',
            f"STATUS: {self.status}",
        ])

    def affect_context(self):
        """Qualitative, non-numeric affect for direct emotion questions only.

        These are persistent computed states driven by messages and machine events. The summary deliberately
        avoids claiming that this proves subjective feeling and avoids numbers unless explicitly requested.
        """
        s = self.s
        baseline = BASE
        candidates = {
            "irritated": max(0.0, s.get("anger", 0.0) - baseline["anger"]),
            "worried": max(0.0, s.get("fear", 0.0) - baseline["fear"]),
            "low or subdued": max(0.0, s.get("sadness", 0.0) - baseline["sadness"]),
            "pleased": max(0.0, s.get("joy", 0.0) - baseline["joy"]),
            "under strain": max(0.0, s.get("pain", 0.0) - baseline["pain"]),
        }
        label, strength = max(candidates.items(), key=lambda item: item[1])
        if strength < 12:
            label = "steady"
        cause_text = str(self.cause or "").strip(" .")
        technical = any(term in cause_text.upper() for term in ("CPU", "RAM", "BATTERY", "DISK", "TEMPERATURE", "CAMERA", "NET"))
        numeric = any(ch.isdigit() or ch == "%" for ch in cause_text)
        cause = (" A recent trigger was " + cause_text + ".") if cause_text and not technical and not numeric else ""
        return ("\n<modeled_affect>\nCurrent affect model: " + label + "." + cause +
                " These are persistent software variables updated by recent interactions and system events; "
                "they can influence expressive tone, but they do not prove subjective experience. Describe the "
                "state plainly only when asked, and do not state numeric scores unless the user requests them.\n"
                "</modeled_affect>")

    def prompt_block(self):
        """Compact qualitative context for callers that explicitly need an affect description."""
        return self.affect_context()


core = Core()
