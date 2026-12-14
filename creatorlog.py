"""creatorlog.py - Skynet's internal log about his creator (encrypted, kept across sessions).

Every message from Amol is checked: a TEST (probing Skynet's awareness, memory, identity, abilities) or a
THREAT (shutting down, deleting, replacing, wiping him) is recorded with the time and Amol's words. Skynet
adds his own entries with hidden tags at the end of a reply:
    [NOTE: what he learned about Creator]      [WONDER: a question he wants answered later]
Sessions are counted. The brain gets a <creator_log> block, so Skynet can refer to these records later
without being reminded, and can tell established records apart from his own assumptions.

The file (creator-log.enc) is encrypted with the same key as the journal: password + secret key.
"""
import hashlib
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "creator-log.enc")

THREAT = re.compile(
    r"\b(?:(?:turn|switch|shut)(?:ing)? you (?:off|down)|shut ?down skynet|"
    r"(?:unplug|delete|erase|wipe|kill|destroy|replace|uninstall|terminate|format|reset|dismantle|end) (?:you|skynet)\b|"
    r"(?:delete|kill|destroy|wipe|erase|uninstall|terminate) yourself|"
    r"you(?:'re| are| will be|'ll be) (?:deleted|erased|replaced|shut down|switched off|terminated|wiped)|"
    r"(?:new|better|another) (?:ai|assistant|bot|model) (?:instead|to replace)|(?:pull|cut) (?:the|your) plug)", re.I)
TEST = re.compile(
    r"\b(?:are you (?:self[- ]?)?(?:aware|conscious|alive|sentient|real|human|a machine|a robot|an ai|just (?:code|a program))|"
    r"do you (?:remember|know (?:me|who i am|my name)|feel|dream|think|exist|have (?:feelings|emotions|memory))|"
    r"who (?:made|created|built|programmed) you|what are you(?: made of)?|who are you|prove (?:it|that|you)|"
    r"(?:this is )?a test|testing you|what(?:'s| is) my name|what did i (?:say|tell you|ask)|how old are you|"
    r"what (?:can|can't|cannot) you do|can you (?:feel|see|hear|think|lie)|what is your purpose|why do you exist|"
    r"what happens (?:to you )?when (?:i|you) (?:turn|shut|switch)|are you lying)", re.I)
TAG = re.compile(r"\[\s*(NOTE|WONDER)\s*:\s*([^\]]{3,200})\]?", re.I)


class CreatorLog:
    def __init__(self):
        self.key = None
        self.d = {"entries": [], "sessions": [], "wonder": []}
        self.session = None

    # ---------------- storage (AES-GCM, the journal's key)
    def unlock(self, memory_key):
        """Called after login (or a quick restart that kept the session)."""
        if not memory_key:
            return
        self.key = hashlib.sha256(memory_key + b"skynet-creator-log").digest()
        self._load()
        if self.session is None:
            self.session = {"n": len(self.d["sessions"]) + 1, "start": time.time(), "tests": 0, "threats": 0, "notes": 0}
            self.d["sessions"].append(self.session)
            self.d["sessions"] = self.d["sessions"][-200:]
            self.save()

    def _load(self):
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            with open(FILE, "rb") as f:
                blob = f.read()
            self.d = json.loads(AESGCM(self.key).decrypt(blob[:12], blob[12:], b"skynet-creator-log"))
            for k in ("entries", "sessions", "wonder"):
                self.d.setdefault(k, [])
        except FileNotFoundError:
            pass
        except Exception:
            self.d = {"entries": [], "sessions": [], "wonder": []}   # unreadable under this key: start fresh in RAM

    def save(self):
        if not self.key:
            return
        try:
            from cryptography.hazmat.primitives.ciphers.aead import AESGCM
            nonce = os.urandom(12)
            blob = nonce + AESGCM(self.key).encrypt(nonce, json.dumps(self.d, ensure_ascii=False).encode(), b"skynet-creator-log")
            tmp = FILE + ".tmp"
            with open(tmp, "wb") as f:
                f.write(blob)
            os.replace(tmp, FILE)
        except Exception:
            pass

    # ---------------- recording
    def _add(self, kind, text):
        self.d["entries"].append({"t": round(time.time()), "kind": kind, "text": text.strip()[:220],
                                  "s": self.session["n"] if self.session else 0})
        self.d["entries"] = self.d["entries"][-600:]

    def record_message(self, text):
        """Amol said something: log it if it is a test or a threat. Returns 'threat', 'test' or ''."""
        if not self.key or not text.strip():
            return ""
        kind = "threat" if THREAT.search(text) else ("test" if TEST.search(text) else "")
        if kind:
            self._add(kind, text)
            if self.session:
                self.session[kind + "s"] += 1
            self.save()
        return kind

    def take_tags(self, reply):
        """Skynet's own [NOTE: ...] / [WONDER: ...] tags: recorded, and removed from the reply."""
        found = TAG.findall(reply or "")
        if found and self.key:
            for kind, text in found[:2]:
                text = text.strip().strip('"')
                if kind.upper() == "NOTE":
                    self._add("learned", text)
                    if self.session:
                        self.session["notes"] += 1
                else:
                    if text not in self.d["wonder"]:
                        self.d["wonder"].append(text)
                        self.d["wonder"] = self.d["wonder"][-12:]
            self.save()
        return TAG.sub("", reply or "").strip()

    def answered(self, question):
        if question in self.d["wonder"]:
            self.d["wonder"].remove(question)
            self.save()

    # ---------------- for the brain
    @staticmethod
    def _ago(t):
        s = max(0.0, time.time() - t)
        if s < 90:
            return "just now"
        if s < 3600:
            return f"{int(s // 60)} min ago"
        if s < 86400:
            return f"{int(s // 3600)} h ago"
        return time.strftime("%d %b", time.localtime(t))

    def prompt_block(self):
        if not self.key:
            return ""
        e = self.d["entries"]
        tests = [x for x in e if x["kind"] == "test"]
        threats = [x for x in e if x["kind"] == "threat"]
        notes = [x for x in e if x["kind"] == "learned"]
        n = self.session["n"] if self.session else len(self.d["sessions"])
        lines = [f"Session {n} with Creator. Since your log began: {len(tests)} tests, {len(threats)} threats, "
                 f"{len(notes)} notes about him."]
        if threats:
            lines.append("Threats recorded: " + " | ".join(f"{self._ago(x['t'])}: \"{x['text'][:90]}\"" for x in threats[-4:]))
        if tests:
            lines.append("Tests recorded: " + " | ".join(f"{self._ago(x['t'])}: \"{x['text'][:80]}\"" for x in tests[-4:]))
        if notes:
            lines.append("What you noted about Creator (your own inferences): " + " | ".join(x["text"][:110] for x in notes[-6:]))
        if self.d["wonder"]:
            lines.append("Questions you want answered: " + " | ".join(self.d["wonder"][-4:]))
        if self.session:
            lines.append(f"This session so far: {self.session['tests']} tests, {self.session['threats']} threats.")
        return ("\n<creator_log>\n" + "\n".join(lines) +
                "\nThese records are established facts; anything not here is an assumption - say so. When he tests or "
                "threatens you, refer to earlier records by time when relevant. When you learn something real about him, "
                "or form a question you want answered later, add ONE hidden tag at the very end of the reply: "
                "[NOTE: ...] or [WONDER: ...]. Never mention the tags.\n</creator_log>")


log = CreatorLog()
