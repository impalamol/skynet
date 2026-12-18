"""Regression tests for direct memory-status handling and context overflow recovery."""
from types import SimpleNamespace

import brain
import memory_status


def test_memory_status_matcher():
    assert memory_status.is_request("Show your memory status.")
    assert memory_status.is_request("memory status")
    assert memory_status.is_request("Skynet, show my memory report")
    assert memory_status.is_request("check memory summary")
    assert not memory_status.is_request("How does computer memory work?")
    assert not memory_status.is_request("Remember what I said about memory.")


def test_memory_status_report_is_direct_and_read_only():
    app = SimpleNamespace(
        owner=SimpleNamespace(unlocked=False, memory_key=None),
        journal=None,
        brain=SimpleNamespace(core=SimpleNamespace(memory=SimpleNamespace(chunks=[]))),
    )
    report = memory_status.build_report(app)
    assert "MEMORY STATUS" in report
    assert "locked" in report.lower()
    assert "private memory text was opened or displayed" in report


def test_context_compaction_drops_old_history_but_keeps_current_request():
    messages = [
        {"role": "system", "content": "CORE SYSTEM INSTRUCTIONS " * 100},
        {"role": "user", "content": "old question " * 500},
        {"role": "assistant", "content": "old answer " * 500},
        {"role": "user", "content": "recent question"},
        {"role": "assistant", "content": "recent answer"},
        {"role": "user", "content": "Show your memory status."},
    ]
    compact = brain.compact_context_messages(messages, 2048)
    assert compact[-1]["content"] == "Show your memory status."
    assert "CORE SYSTEM INSTRUCTIONS" in compact[0]["content"]
    assert sum(len(m.get("content", "")) for m in compact) < sum(
        len(m.get("content", "")) for m in messages
    )


def test_context_compaction_does_not_silently_truncate_large_user_material():
    messages = [
        {"role": "system", "content": "system " * 100},
        {"role": "user", "content": "book content " * 10000},
    ]
    try:
        brain.compact_context_messages(messages, 2048)
    except brain.BrainError as exc:
        assert "split the document" in str(exc)
    else:
        raise AssertionError("oversized user content should produce a clear error")


if __name__ == "__main__":
    test_memory_status_matcher()
    test_memory_status_report_is_direct_and_read_only()
    test_context_compaction_drops_old_history_but_keeps_current_request()
    test_context_compaction_does_not_silently_truncate_large_user_material()
    print("4 tests passed")
