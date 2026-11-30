"""Skynet's long-term memory of conversations with the creator, organised as chats, encrypted at rest.

- Conversations are kept as separate chats (New Chat starts one; the sidebar reopens any of them).
- Everything is saved to journal.enc, so chats survive window closes, restarts and shutdowns.
- Encryption: AES-256-GCM. The key is derived from the creator's password AND secret key at
  login (see owner.py) and exists only in RAM. Without both secrets the file is unreadable.
- Questions about the past ("do you remember...") search ALL chats, not just the open one.
- Older single-conversation journals are converted into one chat automatically.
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
# Set SKYNET_MEMORY_DIR to keep the (encrypted) journal elsewhere
FILE = os.path.join(os.environ.get("SKYNET_MEMORY_DIR") or HERE, "journal.enc")
MAX_MESSAGES_PER_CHAT = 3000
MAX_CHATS = 300
# Only clear references to earlier conversations: "did you"/"before" alone also appear in ordinary
# questions ("when did you become self-aware?") and wrongly sent them to the journal.
RECALL = re.compile(r"\b(remember|recall|last time|earlier|yesterday|previous(ly)?|we (discussed|talked|said|spoke)|"
                    r"did (i|we) (say|tell|ask|discuss|talk)|what did (i|we) (say|tell|ask|discuss)|"
                    r"you told me|i told you|i (said|asked|mentioned) (before|earlier)|history of (our|my))\b", re.I)


def _new_chat():
    now = time.time()
    return {"id": secrets.token_hex(6), "title": "", "created": now, "updated": now, "messages": [], "history": []}


def _title_for(messages):
    first = next((m["text"] for m in messages if m["who"] == "AMOL" and m["text"].strip()), "")
    first = " ".join(first.split())
    return (first[:42] + "...") if len(first) > 45 else (first or "New chat")


class Journal:
    def __init__(self, key):
        self.key = key                 # 32 bytes from the creator's password + secret key
        self.chats = []
        self.current = None
        self.load()
        if not self.chats:
            self.chats = [_new_chat()]
        if not any(c["id"] == self.current for c in self.chats):
            self.current = max(self.chats, key=lambda c: c["updated"])["id"]

    # ------------------------------------------------------------ the open chat
    @property
    def chat(self):
        return next(c for c in self.chats if c["id"] == self.current)

    @property
    def messages(self):
        return self.chat["messages"]

    @property
    def history(self):
        return self.chat["history"]

    @staticmethod
    def _live(live_entries):
        return [{"who": e[0], "text": e[1], "ts": ts} for e, ts in live_entries if e[1].strip()]

    def commit(self, live_entries, history):
        """Fold this session's messages into the open chat (before switching or starting a new one)."""
        chat = self.chat
        chat["messages"] = (chat["messages"] + self._live(live_entries))[-MAX_MESSAGES_PER_CHAT:]
        chat["history"] = list(history)
        if chat["messages"]:
            chat["updated"] = chat["messages"][-1]["ts"]
            chat["title"] = chat["title"] or _title_for(chat["messages"])

    # ------------------------------------------------------------ storage
    def load(self):
        if not os.path.exists(FILE):
            return
        with open(FILE, "rb") as f:
            blob = f.read()
        data = json.loads(AESGCM(self.key).decrypt(blob[:12], blob[12:], b"skynet-journal"))
        if "chats" in data:
            self.chats, self.current = data["chats"], data.get("current")
        elif data.get("messages"):                       # older format: one conversation -> one chat
            msgs = data["messages"]
            chat = _new_chat()
            chat.update({"messages": msgs, "history": data.get("history", []), "created": msgs[0]["ts"],
                         "updated": msgs[-1]["ts"], "title": _title_for(msgs)})
            self.chats, self.current = [chat], chat["id"]

    def save(self, live_entries=(), history=None):
        """Write all chats; the open chat is written together with this session's live messages."""
        chats = []
        for c in self.chats[-MAX_CHATS:]:
            if c["id"] == self.current:
                msgs = (c["messages"] + self._live(live_entries))[-MAX_MESSAGES_PER_CHAT:]
                c = {**c, "messages": msgs, "history": history if history is not None else c["history"]}
                if msgs:
                    c["updated"] = msgs[-1]["ts"]
                    c["title"] = c["title"] or _title_for(msgs)
            chats.append(c)
        data = {"chats": chats, "current": self.current, "saved": time.time()}
        nonce = secrets.token_bytes(12)
        blob = nonce + AESGCM(self.key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode(), b"skynet-journal")
        tmp = FILE + ".tmp"
        with open(tmp, "wb") as f:
            f.write(blob)
        os.replace(tmp, FILE)           # atomic: a crash never leaves a half-written journal

    def erase(self):
        self.chats, self.current = [_new_chat()], None
        self.current = self.chats[0]["id"]
        if os.path.exists(FILE):
            os.remove(FILE)

    # ------------------------------------------------------------ chats
    def new_chat(self, live_entries, history):
        self.commit(live_entries, history)
        if not self.chat["messages"]:          # already on an empty chat: reuse it
            return self.chat
        chat = _new_chat()
        self.chats.append(chat)
        self.current = chat["id"]
        return chat

    def switch(self, chat_id, live_entries, history):
        self.commit(live_entries, history)
        if any(c["id"] == chat_id for c in self.chats):
            self.current = chat_id
        return self.chat

    def clear_chat(self, chat_id):
        """Empty one chat (messages and conversation context). An emptied chat leaves the sidebar
        unless it is the open one."""
        for c in self.chats:
            if c["id"] == chat_id:
                c.update({"messages": [], "history": [], "title": "", "updated": time.time()})

    def delete_chat(self, chat_id):
        self.chats = [c for c in self.chats if c["id"] != chat_id] or [_new_chat()]
        if not any(c["id"] == self.current for c in self.chats):
            self.current = max(self.chats, key=lambda c: c["updated"])["id"]

    def listing(self, live_entries=()):
        """Chats newest first, as (id, title, updated, message_count). Empty chats are hidden unless open.
        The open chat is shown with this session's live messages included."""
        live = self._live(live_entries)
        out = []
        for c in sorted(self.chats, key=lambda c: c["updated"], reverse=True):
            msgs = c["messages"] + (live if c["id"] == self.current else [])
            if msgs or c["id"] == self.current:
                title = c["title"] or (_title_for(msgs) if msgs else "New chat")
                updated = msgs[-1]["ts"] if msgs else c["updated"]
                out.append((c["id"], title, updated, len(msgs)))
        return sorted(out, key=lambda r: r[2], reverse=True)

    # ------------------------------------------------------------ recall
    def last_session(self):
        stamps = [m["ts"] for c in self.chats for m in c["messages"][-1:]]
        return time.strftime("%d %B %Y, %I:%M %p", time.localtime(max(stamps))) if stamps else None

    def search(self, query, k=4, extra=()):
        """Best past exchanges (creator message + Skynet reply) across every chat."""
        pairs = []
        for msgs in [c["messages"] for c in self.chats] + [list(extra)]:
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
