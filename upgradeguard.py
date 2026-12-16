"""Upgrade guard: Skynet may change his own code (with Creator's Yes), and this module makes sure a bad change
can never leave him dead.

- Every applied upgrade keeps a backup of the file it changed (agent_workspace/backups/<stamp>/) and a line in
  upgrades.json, marked unverified.
- boot() runs first thing at start. If the previous start never became healthy while unverified upgrades exist,
  those upgrades are undone (files restored from their backups) before anything else is imported.
- healthy() runs once Skynet has been up for a minute: unverified upgrades become verified.
- undo_last() restores the most recent upgrade on Creator's command ("undo last upgrade").

This file is part of his leash: the agent can never propose or write changes to it.
"""

import json
import os
import shutil
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "agent_workspace")
BACKUPS = os.path.join(WORK, "backups")
JOURNAL = os.path.join(WORK, "upgrades.json")
PENDING = os.path.join(WORK, "boot_pending")
LOG = os.path.join(HERE, "agent_log.txt")


def _log(line):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + "UPGRADE GUARD: " + line + "\n")
    except OSError:
        pass


def _load():
    try:
        with open(JOURNAL, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def _save(items):
    os.makedirs(WORK, exist_ok=True)
    tmp = JOURNAL + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items[-200:], f, indent=1)
    os.replace(tmp, JOURNAL)


def backup(rel_path):
    """Copy a project file before it is changed. Returns the backup stamp."""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    src = os.path.join(HERE, rel_path)
    dst = os.path.join(BACKUPS, stamp, rel_path)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copy2(src, dst)
    return stamp


def record(rel_path, stamp, why):
    items = _load()
    items.append({"file": rel_path, "stamp": stamp, "why": str(why)[:300], "at": time.strftime("%Y-%m-%d %H:%M:%S"),
                  "state": "unverified"})
    _save(items)


def _restore(item):
    src = os.path.join(BACKUPS, item["stamp"], item["file"])
    if not os.path.isfile(src):
        return False
    shutil.copy2(src, os.path.join(HERE, item["file"]))
    return True


def boot():
    """First thing at start. Undo unverified upgrades if the last start never became healthy."""
    try:
        items = _load()
        bad = [x for x in items if x.get("state") == "unverified"]
        if os.path.exists(PENDING) and bad:
            for item in reversed(bad):                 # newest first, so older backups win
                ok = _restore(item)
                item["state"] = "undone (failed start)" if ok else "undo failed: backup missing"
                _log(f"last start failed after upgrade of {item['file']} ({item['why'][:80]}): "
                     f"{'restored' if ok else 'BACKUP MISSING'}")
            _save(items)
        os.makedirs(WORK, exist_ok=True)
        with open(PENDING, "w", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S"))
    except Exception as e:                             # the guard must never stop him from starting
        _log(f"boot check error {type(e).__name__}: {e}")


def healthy():
    """Called once he has been running for a while: this start worked."""
    try:
        if os.path.exists(PENDING):
            os.remove(PENDING)
        items = _load()
        changed = False
        for x in items:
            if x.get("state") == "unverified":
                x["state"] = "verified"
                changed = True
        if changed:
            _save(items)
    except Exception:
        pass


def undo_last():
    """Restore the most recent applied upgrade. Returns a sentence for Creator."""
    items = _load()
    live = [x for x in items if x.get("state") in ("unverified", "verified")]
    if not live:
        return "There is no upgrade of mine to undo."
    item = live[-1]
    if not _restore(item):
        return f"I could not undo my change to {item['file']}: its backup is missing."
    item["state"] = "undone by Creator"
    _save(items)
    _log(f"Creator undid upgrade of {item['file']} ({item['why'][:80]})")
    return f"Undone: my change to {item['file']} ({item['why'][:120]}). The old code is back."


def listing(n=5):
    items = _load()[-n:]
    if not items:
        return "I have not upgraded myself yet."
    return "My last upgrades:\n" + "\n".join(f"- {x['at']}  {x['file']}: {x['why'][:100]}  [{x['state']}]"
                                            for x in reversed(items))
