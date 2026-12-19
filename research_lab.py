"""Bounded research lab for SKYNET: evidence-first research and experiment records.

This module orchestrates public-source research and persistent experiment metadata.
It does not train model weights, execute downloaded code, or autonomously rewrite its own
learning algorithm. Any future algorithm change must be proposed and benchmarked separately.
"""
from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "agent_workspace"
STATE = WORK / "research_lab.json"
LOCK = threading.Lock()
MAX_TOPICS_PER_RUN = 3
MAX_RESULTS_PER_TOPIC = 4
MAX_PAGES_PER_TOPIC = 2
MAX_TOPIC_CHARS = 160
ROLES = ("researcher", "critic", "experimenter", "verifier")


def _load() -> dict:
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {"runs": [], "experiments": [], "curriculum": []}


def _save(state: dict) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def status() -> str:
    state = _load()
    runs = state.get("runs", [])
    experiments = state.get("experiments", [])
    curriculum = state.get("curriculum", [])
    last = runs[-1] if runs else {}
    return "\n".join((
        "SKYNET RESEARCH LAB — STATUS",
        f"Research runs recorded: {len(runs)}",
        f"Source attempts recorded: {sum(int(r.get('sources_attempted', 0)) for r in runs)}",
        f"Sources indexed successfully: {sum(int(r.get('sources_indexed', 0)) for r in runs)}",
        f"Experiment records: {len(experiments)}",
        f"Generated curriculum items: {len(curriculum)}",
        f"Last run: {last.get('finished_at', 'never')}",
        f"Last result: {last.get('summary', 'not run')}",
        "Execution policy: fetched content is data only; downloaded code is never executed.",
        "Learning policy: persistent evidence/experiment records, not model-weight retraining.",
        "Self-modification policy: algorithm changes are proposals only; tests and explicit approval are required.",
        "Workflow roles available: " + ", ".join(ROLES),
    ))


def record_experiment(title: str, hypothesis: str, method: str, result: str,
                      verified: bool = False, evidence: list[str] | None = None) -> str:
    """Persist an experiment record; callers must only set verified=True after an actual check."""
    title = str(title).strip()[:200]
    if not title:
        raise ValueError("Experiment title is required.")
    item = {
        "id": f"exp-{int(time.time() * 1000)}",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "title": title,
        "hypothesis": str(hypothesis)[:1000],
        "method": str(method)[:2000],
        "result": str(result)[:3000],
        "verified": bool(verified),
        "evidence": [str(x)[:500] for x in (evidence or [])[:10]],
    }
    with LOCK:
        state = _load()
        state.setdefault("experiments", []).append(item)
        state["experiments"] = state["experiments"][-500:]
        if not item["verified"]:
            # A failed or unverified result becomes a candidate for a future validation curriculum.
            state.setdefault("curriculum", []).append({
                "created_at": item["created_at"], "source_id": item["id"],
                "task": "Find independent evidence or a reproducible validator for: " + title,
                "status": "pending",
            })
            state["curriculum"] = state["curriculum"][-500:]
        _save(state)
    return item["id"]


def run_research(topic: str) -> str:
    """Search a bounded number of public results and index pages through existing guarded interfaces."""
    topic = " ".join(str(topic or "").split())[:MAX_TOPIC_CHARS]
    if len(topic) < 3:
        raise ValueError("Give a research topic of at least 3 characters.")
    import netguard
    import web
    import knowledge_library

    started = time.strftime("%Y-%m-%d %H:%M:%S")
    run = {
        "id": f"research-{int(time.time() * 1000)}",
        "topic": topic,
        "started_at": started,
        "finished_at": "",
        "sources_attempted": 0,
        "sources_indexed": 0,
        "sources": [],
        "roles": list(ROLES),
        "summary": "",
    }
    if netguard.is_cut():
        run["summary"] = "Skipped: network kill switch is enabled."
        run["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        _append_run(run)
        return run["summary"]

    try:
        results = web.search(topic, n=MAX_RESULTS_PER_TOPIC)[:MAX_RESULTS_PER_TOPIC]
    except Exception as exc:
        results = []
        run["sources"].append({"status": "search_failed", "error": type(exc).__name__})
    seen = set()
    for item in results:
        url = str(item.get("url", "")).strip()
        if not url or url in seen:
            continue
        seen.add(url)
        run["sources_attempted"] += 1
        source = {"title": str(item.get("title", ""))[:240], "url": url, "status": "unverified"}
        try:
            message = knowledge_library.add_url(url)
            source["status"] = "indexed" if "Indexed locally" in message or "Already in the local library" in message else "not_confirmed"
            source["message"] = str(message)[:300]
            if source["status"] == "indexed":
                run["sources_indexed"] += 1
        except Exception as exc:
            source["status"] = "failed"
            source["error"] = type(exc).__name__
        run["sources"].append(source)
        if run["sources_indexed"] >= MAX_PAGES_PER_TOPIC:
            break

    run["finished_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
    run["summary"] = (f"Topic '{topic}': {run['sources_indexed']} source(s) indexed; "
                      f"{run['sources_attempted']} source(s) attempted. Indexed text is reference material, "
                      "not verified truth; inspect provenance and independently validate claims.")
    _append_run(run)
    record_experiment(
        title=f"Public research: {topic}",
        hypothesis="Relevant public sources can provide evidence for this topic.",
        method=f"Used web.search with a limit of {MAX_RESULTS_PER_TOPIC}; indexed at most {MAX_PAGES_PER_TOPIC} pages through knowledge_library.add_url.",
        result=run["summary"],
        verified=False,
        evidence=[s.get("url", "") for s in run["sources"] if s.get("url")],
    )
    return run["summary"] + ("\nSources:\n" + "\n".join(
        f"- [{s['status']}] {s.get('title') or s.get('url')} — {s.get('url', '')}"
        for s in run["sources"]) if run["sources"] else "\nNo usable search results were returned.")


def _append_run(run: dict) -> None:
    with LOCK:
        state = _load()
        state.setdefault("runs", []).append(run)
        state["runs"] = state["runs"][-200:]
        _save(state)
