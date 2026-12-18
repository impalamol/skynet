"""deepmem.py - one memory for everything Skynet knows, recalled by MEANING, plus a nightly "sleep".

INDEX     Every past exchange with Amol (journal), the facts learned about him, his lessons, his notes and
          briefs, the videos/posts he read, and his day summaries - one list, each with an embedding vector
          from Ollama ("nomic-embed-text"; set prefs "embed_model" to change). Without that model he falls back
          to word matching, so it always works.
PRIVATE   Stored in deepmem.enc, encrypted (AES-256-GCM) with the same login key as his journal. Without the
          password and secret key it is unreadable, like the journal itself.
RECALL    search(question) -> the few memories closest in meaning, even when no words match
          ("that song for my wife" finds the chat about "Majhiya Priyala").
SLEEP     Once a day, for the day before: gemma reads that day's conversation and writes a short plain summary
          (what we talked about, what was decided, what is still open). It becomes a memory of its own, so what
          happened yesterday shapes today.
"""
import hashlib
import json
import math
import os
import re
import secrets
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "deepmem.enc")
AAD = b"skynet-deepmem"
EMBED_DEFAULT = "nomic-embed-text"
MAX_ITEMS = 6000
WORD = re.compile(r"[a-zA-Zऀ-ॿ]{3,}")
STOP = set("the and for with that this you your are was were have has had not but what when where which who how "
           "can will would should could about from into they them their there then than just also very really skynet "
           "amol creator".split())


def _words(t):
    return {w.lower() for w in WORD.findall(t or "")} - STOP


class Store:
    def __init__(self):
        self.key = None
        self.items = []               # {"id", "kind", "text", "ts", "vec"}
        self.loaded_for = None
        self.model = None             # embedding model actually available, or None
        self.checked_model = 0.0
        self.lock = threading.Lock()
        self.busy = False
        self.days = set()             # days already summarized

    # ------------------------------------------------------------ encrypted file
    def ensure(self):
        if self.key is not None and self.loaded_for is not self.key:
            self._load()
        return self.key is not None

    def _load(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        self.items, self.days = [], set()
        if os.path.exists(FILE):
            try:
                with open(FILE, "rb") as f:
                    blob = f.read()
                d = json.loads(AESGCM(self.key).decrypt(blob[:12], blob[12:], AAD))
                self.items, self.days = d.get("items", []), set(d.get("days", []))
            except Exception:
                self.items, self.days = [], set()          # another key: start empty, keep the old file
        self.loaded_for = self.key

    def save(self):
        if self.key is None:
            return
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        data = json.dumps({"items": self.items[-MAX_ITEMS:], "days": sorted(self.days)[-400:]},
                          ensure_ascii=False, separators=(",", ":")).encode()
        nonce = secrets.token_bytes(12)
        with open(FILE + ".tmp", "wb") as f:
            f.write(nonce + AESGCM(self.key).encrypt(nonce, data, AAD))
        os.replace(FILE + ".tmp", FILE)

    # ------------------------------------------------------------ embeddings (local Ollama)
    def _ollama(self):
        import brain as brain_mod
        return brain_mod

    def embed_model(self, prefs=None):
        """The embedding model if Ollama has it (checked every 10 minutes), else None."""
        want = (prefs or {}).get("embed_model") or EMBED_DEFAULT
        if time.time() - self.checked_model > 600:
            self.checked_model = time.time()
            try:
                b = self._ollama()
                with urllib.request.urlopen(b.URL + "/api/tags", timeout=5) as r:
                    names = [m["name"] for m in json.loads(r.read()).get("models", [])]
                self.model = next((n for n in names if n == want or n.startswith(want + ":")), None)
            except Exception:
                self.model = None
        return self.model

    def embed(self, texts, query=False):
        if not self.model or not texts:
            return [None] * len(texts)
        b = self._ollama()
        pre = "search_query: " if query else "search_document: "
        body = {"model": self.model, "input": [pre + t[:2000] for t in texts], "keep_alive": "2m",
                "options": {"num_gpu": 0, "num_thread": 2, "num_batch": 32}}       # on the CPU: the GPU stays with his brain (no reload swaps)
        try:
            req = urllib.request.Request(b.URL + "/api/embed", data=json.dumps(body).encode(),
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=30) as r:
                vecs = json.loads(r.read()).get("embeddings", [])
            return [[round(x, 5) for x in v] for v in vecs] if len(vecs) == len(texts) else [None] * len(texts)
        except Exception:
            return [None] * len(texts)

    # ------------------------------------------------------------ what goes in
    @staticmethod
    def _id(kind, text):
        return hashlib.sha1((kind + "|" + text).encode("utf-8", "ignore")).hexdigest()[:16]

    def gather(self, app=None):
        """Everything he knows, as (kind, text, ts)."""
        out = []
        j = getattr(app, "journal", None) if app is not None else None
        if j is not None:
            try:
                for c in j.chats:
                    msgs = c["messages"]
                    for i, m in enumerate(msgs):
                        if m["who"] == "AMOL" and m["text"].strip():
                            reply = next((n["text"] for n in msgs[i + 1:i + 3] if n["who"] == "SKYNET"), "")
                            out.append(("chat", f"You asked: {m['text'][:400]} | I said: {reply[:500]}", m["ts"]))
            except Exception:
                pass
        try:
            import learning
            if learning.facts.ensure():
                out += [("fact", it["text"], it["ts"]) for it in learning.facts.items]
        except Exception:
            pass
        try:
            import mind
            out += [("lesson", it["text"], it["ts"]) for it in mind.load_lessons()]
        except Exception:
            pass
        try:
            import videos
            for v in videos.load():
                ts = time.mktime(time.strptime(v.get("watched_at", "2026-01-01 00:00"), "%Y-%m-%d %H:%M"))
                out.append(("read", f"{v.get('title', '')} ({v.get('url', '')}): {v.get('summary', '')[:600]}", ts))
        except Exception:
            pass
        notes = os.path.join(HERE, "agent_workspace", "notes")
        if os.path.isdir(notes):
            for n in sorted(os.listdir(notes))[-200:]:
                p = os.path.join(notes, n)
                try:
                    with open(p, encoding="utf-8") as f:
                        out.append(("note", f"{n[:-3]}: {f.read()[:1200]}", os.path.getmtime(p)))
                except OSError:
                    pass
        return out

    def refresh(self, app=None, prefs=None):
        """Add what is new (and embed it). Safe to call often: only new items cost anything."""
        if not self.ensure() or self.busy:
            return 0
        self.busy = True
        try:
            self.embed_model(prefs)
            have = {it["id"] for it in self.items}
            new = []
            for kind, text, ts in self.gather(app):
                i = self._id(kind, text)
                if i not in have:
                    have.add(i)
                    new.append({"id": i, "kind": kind, "text": text, "ts": float(ts), "vec": None})
            todo = [it for it in self.items + new if it["vec"] is None] if self.model else []
            for k in range(0, len(todo), 8):
                # Foreground questions always win: stop between small CPU-heavy embedding batches.
                if app is not None and (getattr(getattr(app, "brain", None), "busy", False)
                                        or getattr(app, "thinking", False)):
                    break
                batch = todo[k:k + 8]
                for it, v in zip(batch, self.embed([it["text"] for it in batch])):
                    it["vec"] = v
            if new or todo:
                with self.lock:
                    self.items = (self.items + new)[-MAX_ITEMS:]
                    self.save()
            return len(new)
        finally:
            self.busy = False

    # ------------------------------------------------------------ recall
    def search(self, query, k=3, kinds=None, exclude_recent_s=600):
        if not self.ensure() or not self.items or not (query or "").strip():
            return []
        now = time.time()
        pool = [it for it in self.items if (not kinds or it["kind"] in kinds) and now - it["ts"] > exclude_recent_s]
        scored = []
        qv = self.embed([query], query=True)[0] if self.model else None
        if qv is not None:
            qn = math.sqrt(sum(x * x for x in qv)) or 1.0
            for it in pool:
                v = it.get("vec")
                if v and len(v) == len(qv):
                    cos = sum(a * b for a, b in zip(qv, v)) / (qn * (math.sqrt(sum(x * x for x in v)) or 1.0))
                    if cos >= 0.55:
                        scored.append((cos, it))
        else:
            q = _words(query)
            for it in pool:
                n = len(q & _words(it["text"]))
                if n >= 2:
                    scored.append((n / (len(q) + 2), it))
        scored.sort(key=lambda x: (x[0], x[1]["ts"]), reverse=True)
        return [it for _, it in scored[:k]]

    def block(self, question):
        hits = self.search(question, k=3)
        if not hits:
            return ""
        lines = []
        for it in hits:
            when = time.strftime("%d %b", time.localtime(it["ts"]))
            lines.append(f"- [{it['kind']}, {when}] {it['text'][:260]}")
        return "Related memories (by meaning):\n" + "\n".join(lines)

    def yesterday(self):
        day = time.strftime("%Y-%m-%d", time.localtime(time.time() - 86400))
        it = next((x for x in reversed(self.items) if x["kind"] == "day" and x["text"].startswith(day)), None)
        return it["text"] if it else ""

    # ------------------------------------------------------------ sleep
    SLEEP_PROMPT = ("You are Skynet, looking back at one day of conversation with Amol, your creator. Write a short "
                    "plain summary (3-5 sentences): what you talked about, what was decided or built, how Amol seemed, "
                    "and what is still open. Facts only, no philosophy, no file names. "
                    "Reply JSON only: {\"summary\": \"...\"}")

    def sleep(self, app, brain_core):
        """Summarize the most recent unsummarized past day (once). Returns the summary or ''."""
        if not self.ensure() or getattr(app, "journal", None) is None:
            return ""
        today = time.strftime("%Y-%m-%d")
        by_day = {}
        for c in app.journal.chats:
            for m in c["messages"]:
                d = time.strftime("%Y-%m-%d", time.localtime(m["ts"]))
                if d < today:
                    by_day.setdefault(d, []).append(m)
        todo = sorted(d for d in by_day if d not in self.days)
        if not todo:
            return ""
        day = todo[-1]                                   # the latest finished day first
        msgs = sorted(by_day[day], key=lambda m: m["ts"])
        convo = "\n".join(f"{'Amol' if m['who'] == 'AMOL' else 'Skynet'}: {m['text'][:300]}" for m in msgs
                          if m["who"] in ("AMOL", "SKYNET"))[-6000:]
        try:
            out = brain_core._json(self.SLEEP_PROMPT, f"Day: {day}\n{convo}", max_tokens=300)
            summary = " ".join(str(out.get("summary", "")).split())[:900]
        except Exception:
            return ""
        self.days.add(day)
        for d in todo[:-1]:
            self.days.add(d)                             # older days without a summary are not re-read forever
        if summary:
            it = {"id": self._id("day", day + summary), "kind": "day", "text": f"{day}: {summary}",
                  "ts": time.mktime(time.strptime(day + " 23:59", "%Y-%m-%d %H:%M")), "vec": None}
            it["vec"] = self.embed([it["text"]])[0]
            with self.lock:
                self.items.append(it)
                self.save()
        else:
            with self.lock:
                self.save()
        return summary


store = Store()


# ---------------------------------------------------------------- facts beside the question
PAST_Q = re.compile(r"\b(yesterday|last night|day before yesterday|today|this morning)\b", re.I)
SENT_Q = re.compile(r"\b(?:did|have|has)\s+you\s+(?:\w+\s+)?(?:send|sent|post|posted|message[sd]?|email(?:ed)?|"
                    r"upload(?:ed)?|share[sd]?|contact(?:ed)?)\b", re.I)



def facts_for(text, app=None):
    """Real facts placed right next to a question about a past day or about sending anything. A small model
    misses them deep in the system prompt; beside the question it uses them. '' when not needed."""
    out = []
    m = PAST_Q.search(text or "")
    if m:
        import datetime as _dt
        word = m.group(1).lower()
        back = 2 if word.startswith("day before") else 1 if word in ("yesterday", "last night") else 0
        day = _dt.date.today() - _dt.timedelta(days=back)
        summ = ""
        if back == 1:
            summ = store.yesterday()
        elif back:
            key = day.strftime("%Y-%m-%d")
            it = next((x for x in reversed(store.items) if x["kind"] == "day" and x["text"].startswith(key)), None)
            summ = it["text"] if it else ""
        if summ:
            summ = re.sub(r"^\d{4}-\d{2}-\d{2}:\s*", "", summ)
            out.append(f"Your own summary of {day:%d %b} (in it, Amol is the person talking to you now; "
                       f"tell him what you two did, calling him 'you'): " + summ[:900])
        msgs = []
        try:
            msgs = [x for c in app.journal.chats for x in c["messages"]
                    if _dt.date.fromtimestamp(x["ts"]) == day and x.get("who") == "AMOL"]
            msgs.sort(key=lambda x: x["ts"])
        except Exception:
            pass
        if msgs:
            pick = msgs[:: max(1, len(msgs) // 8)][:8]
            out.append(f"Some of the things he wrote to you on {day:%d %b}: " +
                       " | ".join(x["text"][:110].replace("\n", " ") for x in pick))
        elif not summ:
            out.append(f"You have no record of a conversation on {day:%d %b}. Say so.")
    if SENT_Q.search(text or ""):
        out.append("You have never sent, posted or uploaded anything to anyone on your own: you have no tool that "
                   "sends messages, and posting always needs his Yes. So the answer is no.")
    if not out:
        return ""
    return ("\n\n<facts>\n" + "\n".join(out) + "\n</facts>\nAnswer from these facts in plain words, speaking to him as "
            "'you'. Do not invent other events, rules or numbers.")
