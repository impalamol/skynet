"""Daily, evidence-led cognitive development for SKYNET.

This module consolidates measured learning signals. It does not claim to create consciousness,
change model weights, or infer intelligence from uptime. Daily records are counts only and are
stored inside cognition.py's authenticated encrypted state.
"""
from __future__ import annotations

import datetime as _dt
import os
import time


def _locked(core):
    return bool(getattr(core, "encrypt", False) and
                (getattr(core, "locked", False) or getattr(core, "key", None) is None))


def _safe_count(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError, OverflowError):
        return 0


def _collect(app=None):
    import cognition
    core = cognition.core
    if _locked(core):
        raise RuntimeError("Encrypted cognitive memory is locked; unlock SKYNET before development consolidation.")
    state = getattr(core, "state", {}) or {}
    feedback = list(state.get("feedback", []))
    preferences = list(state.get("preferences", []))
    outcomes = list(state.get("outcomes", []))
    positive = sum(1 for x in feedback if x.get("signal") == "positive")
    negative = sum(1 for x in feedback if x.get("signal") == "negative")
    verified = sum(1 for x in outcomes if x.get("verified"))
    success = sum(1 for x in outcomes if x.get("success"))

    facts_count = semantic_count = sources_count = resolved_market = market_total = 0
    try:
        import learning
        facts_count = len(getattr(learning.facts, "items", []) or [])
        book = getattr(learning, "book", None)
        summary = book.summary() if book and callable(getattr(book, "summary", None)) else {}
        semantic_count = _safe_count(summary.get("resolved", 0)) + _safe_count(summary.get("events", 0))
    except Exception:
        pass
    try:
        import deepmem
        semantic_count += len(getattr(deepmem.store, "items", []) or [])
    except Exception:
        pass
    try:
        import knowledge_library
        sources_count = _safe_count(knowledge_library.count_sources())
    except Exception:
        pass
    try:
        import market_patterns
        market = market_patterns._load()
        forecasts = list(market.get("forecasts", []))
        resolved = [x for x in forecasts if x.get("outcome")]
        resolved_market = len(resolved)
        market_total = len(forecasts)
    except Exception:
        pass
    try:
        import evolution
        evo = evolution._load()
        code_changes = _safe_count(evo.get("applied", 0))
        code_rollbacks = _safe_count(evo.get("rollbacks", 0))
    except Exception:
        code_changes = code_rollbacks = 0

    metrics = {
        "feedback_positive": positive,
        "feedback_negative": negative,
        "saved_preferences": len(preferences),
        "task_outcomes": len(outcomes),
        "task_successes": success,
        "verified_task_outcomes": verified,
        "learned_facts": facts_count,
        "semantic_records": semantic_count,
        "knowledge_sources": sources_count,
        "market_forecasts": market_total,
        "resolved_market_forecasts": resolved_market,
        "verified_code_changes": code_changes,
        "code_rollbacks": code_rollbacks,
    }
    return metrics


def _advice(metrics, previous=None):
    previous = previous or {}
    observations, focus = [], []
    signals = metrics["feedback_positive"] + metrics["feedback_negative"]
    if signals:
        observations.append(f"Recorded {signals} explicit feedback signals; {metrics['feedback_negative']} were negative corrections.")
    else:
        observations.append("No explicit feedback signals are recorded yet; do not claim that preferences were learned from praise or corrections.")
        focus.append("Collect explicit feedback and save durable preferences only when the creator requests it.")
    if metrics["task_outcomes"] >= 3:
        rate = metrics["task_successes"] / metrics["task_outcomes"]
        observations.append(f"Agent-reported task completion: {metrics['task_successes']}/{metrics['task_outcomes']} ({rate:.0%}); {metrics['verified_task_outcomes']} had a verification signal.")
    else:
        observations.append(f"Only {metrics['task_outcomes']} task outcomes are stored; too few for a meaningful task-completion forecast.")
        focus.append("Record verified outcomes for completed agent tasks before making reliability claims.")
    if metrics["knowledge_sources"]:
        observations.append(f"Knowledge library contains {metrics['knowledge_sources']} indexed sources.")
    else:
        focus.append("Index trustworthy source material with provenance before claiming accumulated research knowledge.")
    if metrics["market_forecasts"]:
        observations.append(f"Market forecasts: {metrics['resolved_market_forecasts']} of {metrics['market_forecasts']} have resolved outcomes.")
    if metrics["code_rollbacks"]:
        focus.append("Review rolled-back code proposals and the failing tests before proposing another source change.")
    if metrics["verified_code_changes"] == 0:
        focus.append("Keep code evolution in review-only mode until a change passes baseline and post-change tests.")
    if previous:
        deltas = {k: metrics[k] - _safe_count(previous.get(k, 0)) for k in metrics}
        increased = [k.replace("_", " ") for k, v in deltas.items() if v > 0]
        if increased:
            observations.append("Since the prior development review, recorded counts increased for: " + ", ".join(increased[:6]) + ".")
    return observations[:8], focus[:5]


def daily_cycle(app=None, force=False, now=None):
    """Write one daily encrypted consolidation record; no LLM call and no source-code edit occurs here."""
    import cognition
    if app is not None:
        if not getattr(getattr(app, "owner", None), "unlocked", False):
            return "DAILY DEVELOPMENT PAUSED: unlock SKYNET before consolidating private learning records."
        if getattr(getattr(app, "brain", None), "busy", False) or getattr(app, "thinking", False):
            return "DAILY DEVELOPMENT DEFERRED: the main brain is busy."
        if getattr(app, "halted", False):
            return "DAILY DEVELOPMENT PAUSED: SKYNET is halted."
    core = cognition.core
    if _locked(core):
        return "DAILY DEVELOPMENT PAUSED: encrypted cognitive memory is locked."
    timestamp = float(now if now is not None else time.time())
    day = _dt.datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d")
    existing = core.development_reviews()
    same = next((x for x in reversed(existing) if x.get("date") == day), None)
    if same and not force:
        return f"DAILY DEVELOPMENT ALREADY RECORDED for {day}.\n{_format(same)}"
    metrics = _collect(app)
    previous = next((x for x in reversed(existing) if x.get("date") != day), None)
    observations, focus = _advice(metrics, previous.get("metrics") if previous else None)
    snapshot = {"date": day, "ts": timestamp, "metrics": metrics,
                "observations": observations, "next_focus": focus}
    if not core.record_development_review(snapshot):
        return "DAILY DEVELOPMENT FAILED: encrypted development record could not be saved. No data was changed."
    return "DAILY DEVELOPMENT RECORDED.\n" + _format(snapshot)


def _format(item):
    metrics = item.get("metrics", {})
    lines = [f"Date: {item.get('date', 'UNKNOWN')}", "This is a learning/activity record, not a consciousness or intelligence score.",
             f"Feedback: +{metrics.get('feedback_positive', 0)} / -{metrics.get('feedback_negative', 0)}; preferences: {metrics.get('saved_preferences', 0)}.",
             f"Agent outcomes: {metrics.get('task_successes', 0)}/{metrics.get('task_outcomes', 0)} reported complete; verified signals: {metrics.get('verified_task_outcomes', 0)}.",
             f"Learned facts: {metrics.get('learned_facts', 0)}; semantic records: {metrics.get('semantic_records', 0)}; knowledge sources: {metrics.get('knowledge_sources', 0)}.",
             f"Market outcomes: {metrics.get('resolved_market_forecasts', 0)}/{metrics.get('market_forecasts', 0)} resolved.",
             f"Verified source changes: {metrics.get('verified_code_changes', 0)}; rollbacks: {metrics.get('code_rollbacks', 0)}."]
    if item.get("observations"):
        lines.append("Observations:\n" + "\n".join("- " + x for x in item["observations"]))
    if item.get("next_focus"):
        lines.append("Next development priorities:\n" + "\n".join("- " + x for x in item["next_focus"]))
    lines.append("Model weights are unchanged by this cycle. Durable learning occurs through encrypted memory, source-indexed knowledge, explicit feedback and scored outcomes.")
    return "\n".join(lines)


def status(app=None):
    import cognition
    core = cognition.core
    if _locked(core):
        return "DEVELOPMENT STATUS: encrypted cognitive memory is locked. Unlock SKYNET to inspect private learning records."
    reviews = core.development_reviews()
    if not reviews:
        return "DEVELOPMENT STATUS: no daily development review has been recorded yet. Say 'run development cycle now' while SKYNET is unlocked."
    recent = reviews[-7:]
    lines = ["SKYNET DAILY DEVELOPMENT STATUS", f"Reviews retained: {len(reviews)} (last 90 days).",
             f"Latest review: {reviews[-1].get('date', 'UNKNOWN')}",
             "Development is measured through stored feedback, knowledge and verified outcomes—not uptime or consciousness."]
    for item in recent:
        m = item.get("metrics", {})
        lines.append(f"- {item.get('date')}: feedback +{m.get('feedback_positive', 0)}/-{m.get('feedback_negative', 0)}, preferences {m.get('saved_preferences', 0)}, outcomes {m.get('task_outcomes', 0)}, indexed sources {m.get('knowledge_sources', 0)}, verified code changes {m.get('verified_code_changes', 0)}.")
    lines.append("Use 'run development cycle now' to consolidate today's measured state, or 'self-evolve now' for the separate test-gated code-maintenance cycle.")
    return "\n".join(lines)


def context_summary():
    import cognition
    core = cognition.core
    if _locked(core):
        return "encrypted learning records are locked for this session."
    reviews = core.development_reviews()
    if not reviews:
        return "no daily development review has been recorded yet."
    item = reviews[-1]
    m = item.get("metrics", {})
    return (f"latest review {item.get('date')}; {m.get('feedback_positive', 0) + m.get('feedback_negative', 0)} feedback signals; "
            f"{m.get('saved_preferences', 0)} preferences; {m.get('task_outcomes', 0)} task outcomes; "
            f"{m.get('knowledge_sources', 0)} indexed sources; {m.get('resolved_market_forecasts', 0)} resolved market forecasts.")
