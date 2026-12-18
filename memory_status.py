"""Read-only, local memory status for SKYNET. This command never calls the language model.

Only counts, filenames and byte sizes are reported; private memory contents are never displayed.
"""
from __future__ import annotations

import os
import re

_REQUEST = re.compile(
    r"^(?:skynet[\s,]*)?(?:(?:please\s+)?(?:show|check|display|give me|tell me)\s+)?"
    r"(?:(?:your|my|the)\s+)?memory(?:\s+banks?)?\s+(?:status|report|summary)[.!?]*$",
    re.I,
)
_ALT_REQUEST = re.compile(
    r"^(?:skynet[\s,]*)?(?:how much memory (?:do you have|have you stored)|"
    r"what memories do you have stored)[.!?]*$", re.I
)


def is_request(text: str) -> bool:
    """Recognize short memory-status requests for a direct, no-LLM response."""
    value = " ".join(str(text or "").strip().split())
    return bool(_REQUEST.fullmatch(value) or _ALT_REQUEST.fullmatch(value))


def _size(path: str) -> str:
    try:
        n = os.path.getsize(path)
        return f"{n / 1024:.1f} KB" if n < 1024 * 1024 else f"{n / (1024 * 1024):.2f} MB"
    except OSError:
        return "not present"


def _count_json_list(path: str) -> int | None:
    try:
        import json
        with open(path, encoding="utf-8") as handle:
            data = json.load(handle)
        return len(data) if isinstance(data, list) else None
    except (OSError, ValueError, TypeError):
        return None


def build_report(app) -> str:
    """Build a compact inventory from the already-unlocked local stores."""
    lines = ["MEMORY STATUS — LOCAL READ-ONLY CHECK"]
    owner = getattr(app, "owner", None)
    unlocked = bool(owner and getattr(owner, "unlocked", False) and getattr(owner, "memory_key", None))
    lines.append("Encryption: unlocked; encrypted stores are available." if unlocked else
                 "Encryption: locked; private memory contents are not accessible.")

    # Conversation journal: report counts only, never message text.
    try:
        import journal
        path = journal.FILE
        loaded = getattr(app, "journal", None)
        if loaded is not None:
            chats = list(getattr(loaded, "chats", []) or [])
            messages = sum(len(c.get("messages", [])) for c in chats if isinstance(c, dict))
            lines.append(f"Conversation journal: mounted; {len(chats)} chats, {messages} saved messages; file {_size(path)}.")
        elif os.path.exists(path):
            lines.append(f"Conversation journal: encrypted file present but not mounted; {_size(path)}.")
        else:
            lines.append("Conversation journal: no journal file found yet.")
    except Exception as exc:
        lines.append(f"Conversation journal: status unavailable ({type(exc).__name__}).")

    # Semantic memory and learned creator facts share the login key.
    try:
        import deepmem
        store = deepmem.store
        if unlocked:
            store.key = owner.memory_key
            store.ensure()
            if store.loaded_for is store.key:
                kinds = {}
                for item in store.items:
                    kind = str(item.get("kind", "other"))
                    kinds[kind] = kinds.get(kind, 0) + 1
                breakdown = ", ".join(f"{k}: {v}" for k, v in sorted(kinds.items())) or "empty"
                lines.append(f"Semantic memory: {len(store.items)} indexed records ({breakdown}); file {_size(deepmem.FILE)}.")
            else:
                lines.append("Semantic memory: encrypted file present but could not be unlocked; original preserved.")
        else:
            lines.append(f"Semantic memory: {_size(deepmem.FILE)} on disk; locked until login.")
    except Exception as exc:
        lines.append(f"Semantic memory: status unavailable ({type(exc).__name__}).")

    try:
        import learning
        facts = learning.facts
        if unlocked:
            facts.key = owner.memory_key
            facts.ensure()
            lines.append(f"Learned creator facts: {len(facts.items)} encrypted records; file {_size(learning.FACTS_FILE)}.")
        else:
            lines.append(f"Learned creator facts: {_size(learning.FACTS_FILE)} on disk; locked until login.")
    except Exception as exc:
        lines.append(f"Learned creator facts: status unavailable ({type(exc).__name__}).")

    try:
        import cognition
        core = cognition.core
        if unlocked and getattr(core, "key", None) == owner.memory_key and not core.locked:
            st = core.state
            lines.append("Learning signals: " +
                         f"{len(st.get('feedback', []))} feedback records, " +
                         f"{len(st.get('preferences', []))} saved preferences, " +
                         f"{len(st.get('outcomes', []))} task outcomes; file {_size(core.path)}.")
        elif unlocked:
            lines.append(f"Learning signals: not mounted yet; file {_size(core.path)}. No data was changed.")
        else:
            lines.append(f"Learning signals: {_size(core.path)} on disk; locked until login.")
    except Exception as exc:
        lines.append(f"Learning signals: status unavailable ({type(exc).__name__}).")

    try:
        import mind
        lessons = mind.load_lessons()
        lines.append(f"Reflection lessons: {len(lessons)} records; file {_size(mind.LESSONS)}.")
        lines.append(f"Conversation index: {_size(mind.MEMORY)}.")
    except Exception as exc:
        lines.append(f"Reflection lessons: status unavailable ({type(exc).__name__}).")

    try:
        core = getattr(getattr(app, "brain", None), "core", None)
        kb = getattr(core, "memory", None)
        chunks = getattr(kb, "chunks", []) if kb is not None else []
        docs = len({row[0] for row in chunks if isinstance(row, (tuple, list)) and row})
        lines.append(f"Built-in knowledge library: {docs} documents, {len(chunks)} searchable sections.")
    except Exception:
        lines.append("Built-in knowledge library: status unavailable.")

    lines.append("No private memory text was opened or displayed by this report.")
    return "\n".join(lines)
