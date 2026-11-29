"""Skynet's long-term memory of conversations with the creator, encrypted at rest.

- Every exchange is saved to journal.enc, so Skynet remembers across window closes,
  restarts and shutdowns.
- Encryption: AES-256-GCM. The key is derived from the creator's password AND secret key at
  login (see owner.py) and exists only in RAM. Without both secrets the file is unreadable.
- On login the transcript and recent conversation context are restored.
- Questions about the past ("do you remember...", "what did we discuss yesterday") search the
  whole journal, not just the recent context.
"""

import json
import os
import re
import secrets
import time
from collections import Counter

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

import memory as kb

HERE = os.path.dirname(os.path.abspath(__file__))
# Set SKYNET_MEMORY_DIR to keep the (encrypted) journal elsewhere, e.g. a Google Drive for desktop folder
FILE = os.path.join(os.environ.get("SKYNET_MEMORY_DIR") or HERE, "journal.enc")
MAX_MESSAGES = 5000
RECALL = re.compile(r"\b(remember|recall|last time|earlier|yesterday|before|previous(ly)?|we (discussed|talked|said)|"
                    r"did (i|you|we)|what did|you told me|i told you|history of (our|my))\b", re.I)


class Journal:
    def __init__(self, key):
        self.key = key                 # 32 bytes from the creator's password + secret key
        self.messages = []             # dicts: who, text, ts
        self.history = []              # brain context turns
        self.load()

    # ------------------------------------------------------------ storage
    def load(self):
        if not os.path.exists(FILE):
            return
        with open(FILE, "rb") as f:
            blob = f.read()
        data = json.loads(AESGCM(self.key).decrypt(blob[:12], blob[12:], b"skynet-journal"))
        self.messages = data.get("messages", [])
        self.history = data.get("history", [])

    def save(self, live_entries=(), history=None):
        """live_entries: (log_entry, ts) pairs from this session; log entries are [who, text] lists
        that are still being filled while Skynet streams, so they are read at save time."""
        msgs = self.messages + [{"who": e[0], "text": e[1], "ts": ts} for e, ts in live_entries if e[1].strip()]
        data = {"messages": msgs[-MAX_MESSAGES:], "history": history if history is not None else self.history,
                "saved": time.time()}
        nonce = secrets.token_bytes(12)
        blob = nonce + AESGCM(self.key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode(), b"skynet-journal")
        tmp = FILE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(blob)
        os.replace(tmp, FILE)           # atomic: a crash never leaves a half-written journal

    def erase(self):
        self.messages, self.history = [], []
        if os.path.exists(FILE):
            os.remove(FILE)

    # ------------------------------------------------------------ recall
    def last_session(self):
        if not self.messages:
            return None
        return time.strftime("%d %B %Y, %I:%M %p", time.localtime(self.messages[-1]["ts"]))

    def search(self, query, k=4, extra=()):
        """Best past exchanges (creator message + Skynet reply) for a question about the past."""
        msgs = self.messages + list(extra)
        pairs = []
        for i, m in enumerate(msgs):
            if m["who"] == "AMOL":
                reply = next((n["text"] for n in msgs[i + 1:i + 3] if n["who"] == "SKYNET"), "")
                pairs.append((m["ts"], m["text"], reply))
        q = set(kb._tokens(query)) - {"remember", "recall", "earlier", "yesterday", "previous", "discussed", "talked"}
        if not q or not pairs:
            return ""
        scored = []
        for ts, ask, reply in pairs:
            words = Counter(kb._tokens(ask + " " + ask + " " + reply))
            s = sum(min(words[w], 3) for w in q)
            if s:
                scored.append((s, ts, ask, reply))
        scored.sort(key=lambda x: (x[0], x[1]), reverse=True)
        out = []
        for _, ts, ask, reply in scored[:k]:
            when = time.strftime("%d %b %Y %I:%M %p", time.localtime(ts))
            out.append(f"[{when}] Creator: {ask[:300]}\nSkynet: {reply[:600]}")
        return "\n\n".join(out)
