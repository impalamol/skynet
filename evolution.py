"""Evidence-led, bounded self-evolution for SKYNET.

A cycle can modify only a tiny allowlist of ordinary feature modules. It needs a clean baseline,
actual source/test evidence, an unlocked encrypted recovery key, a unique exact patch, and clean
post-change tests. Security, identity, permissions, networking, agent control, recovery and tests
are immutable to this mechanism. No shell commands, new network clients, dynamic imports, or deletions
may be introduced. A model may recommend skipping a cycle; no change is better than a speculative one.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORK = HERE / "agent_workspace"
STATE = WORK / "evolution_state.json"
LOCK = threading.Lock()
COOLDOWN_SECONDS = 7 * 24 * 3600
MAX_CYCLES_PER_30_DAYS = 3
MAX_SOURCE_CHARS = 24000
MAX_FIND_CHARS = 4200
MAX_REPLACE_CHARS = 5200

# Only feature code with an existing offline regression suite is eligible.
TARGETS = {
    "knowledge_library.py": "test_advanced_capabilities.py",
    "market_patterns.py": "test_advanced_capabilities.py",
}
BLOCKED_TEXT = re.compile(
    r"\b(?:subprocess|socket|ctypes|winreg|eval|exec|__import__|importlib|webbrowser|"
    r"powershell|cmd\.exe|shell\s*=\s*True|urllib\s*\.\s*request|requests?\s*\.\s*(?:get|post|put|delete|request)|"
    r"httpx\s*\.\s*(?:get|post|put|delete|request)|aiohttp\s*\.\s*(?:get|post|put|delete|request)|"
    r"os\s*\.\s*(?:system|popen|remove|unlink|rmdir)|shutil\s*\.\s*(?:rmtree|move|copytree)|"
    r"pickle\s*\.\s*loads)\b", re.I)


def _load():
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(data):
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def status():
    state = _load()
    history = state.get("history", [])[-10:]
    lines = ["SKYNET SELF-EVOLUTION STATUS",
             f"Cycles attempted: {int(state.get('attempts', 0))}",
             f"Changes applied: {int(state.get('applied', 0))}",
             f"Rollbacks: {int(state.get('rollbacks', 0))}",
             f"Last cycle: {state.get('last_at', 'never')}",
             f"Last result: {state.get('last_result', 'not run')}",
             "Editable modules: " + ", ".join(TARGETS),
             "Protected: app, brain, agent, auth, permissions, network guard, recovery, backups, tests and evolution engine."]
    if history:
        lines.append("Recent history:")
        lines.extend(f"- {item.get('at', '?')}: {item.get('result', '?')}" for item in reversed(history))
    return "\n".join(lines)


def _resource_gate(app):
    if app is None or not getattr(getattr(app, "owner", None), "unlocked", False):
        return False, "Unlock SKYNET before an evolution cycle."
    if getattr(app, "halted", False) or getattr(getattr(app, "brain", None), "busy", False):
        return False, "Evolution paused: the application is halted or the main brain is busy."
    if not bool((getattr(app, "prefs", {}) or {}).get("autonomous_self_update", True)):
        return False, "Autonomous source updates are disabled in preferences."
    try:
        import psutil
        vm = psutil.virtual_memory()
        cpu = psutil.cpu_percent(interval=0.2)
        available_gb = vm.available / (1024 ** 3)
        if vm.percent >= 82 or available_gb < 4.0:
            return False, (f"Resource guard: RAM {vm.percent:.0f}% used, {available_gb:.1f} GB available. "
                           "Evolution waits until RAM is below 82% and at least 4 GB is available.")
        if cpu >= 65:
            return False, f"Resource guard: CPU {cpu:.0f}% busy; wait for an idle period."
    except Exception:
        return False, "Resource guard: host RAM/CPU could not be measured; refusing to modify source."
    journal = getattr(app, "journal", None)
    key = getattr(journal, "key", None)
    if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
        return False, "Encrypted recovery key is not unlocked; no code will be modified."
    return True, "Resource, login and recovery-key checks passed."


def _target_for_focus(focus="", app=None):
    text = str(focus or "").lower()
    if any(word in text for word in ("market", "trading", "pattern", "forecast")):
        return "market_patterns.py"
    if any(word in text for word in ("book", "document", "research", "library", "source", "reading")):
        return "knowledge_library.py"
    # Use only feedback categories, not raw private chat content.
    try:
        import cognition
        counts, _ = cognition.core.feedback_summary()
        analysis = counts[("analysis", "negative")]
        research = counts[("research", "negative")]
        return "market_patterns.py" if analysis > research else "knowledge_library.py"
    except Exception:
        return "knowledge_library.py"


def _read_source(name):
    path = (HERE / name).resolve()
    if path.parent != HERE or name not in TARGETS:
        raise ValueError("Target is not in the evolution allowlist.")
    return path.read_text(encoding="utf-8")


def _generate_candidate(target, app):
    import brain
    source = _read_source(target)
    test_name = TARGETS[target]
    test_path = HERE / test_name
    test_text = test_path.read_text(encoding="utf-8")
    prompt = f"""Review this SKYNET feature module for ONE concrete, low-risk improvement supported by its existing regression test.
The model must not invent a bug. If no clear improvement is justified, return skip=true.

Constraints:
- Only propose a localized replacement inside {target}; do not change public interfaces.
- The validation test is {test_name}; explain precisely which existing check covers the behavior.
- No new imports, network/process/shell access, file deletion, dynamic execution, permission changes, or hidden behavior.
- Keep the patch small and reversible. If unsure, skip.
- Return JSON only with keys: skip (bool), reason, file, find, replace, test_reference, expected_effect.
- find must be exact text copied from source and occur exactly once. replace contains the complete replacement.

CURRENT SOURCE ({target}):
```python
{source[:MAX_SOURCE_CHARS]}
```

EXISTING TEST ({test_name}):
```python
{test_text[:14000]}
```

Return a single JSON object. Do not discuss unrelated modules."""
    body = {"model": brain.MODEL, "stream": False, "format": "json", "keep_alive": "2m",
            "messages": [
                {"role": "system", "content": "You are a cautious software maintainer. Evidence before changes. Skip when uncertain."},
                {"role": "user", "content": prompt}],
            "options": brain.options(temperature=0.1, num_predict=1100)}
    brain.tune(body)
    req = urllib.request.Request(brain.URL + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=240) as response:
        payload = json.loads(response.read())
    content = payload.get("message", {}).get("content", "")
    if not isinstance(content, str):
        raise ValueError("Model returned no patch text.")
    candidate = json.loads(re.sub(r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.I))
    if not isinstance(candidate, dict):
        raise ValueError("Model output is not a JSON object.")
    return candidate, source, test_name


def _validate(candidate, target, source, test_name):
    if candidate.get("skip") is True:
        return False, str(candidate.get("reason", "No safe improvement justified."))[:500]
    if candidate.get("file") != target or target not in TARGETS:
        return False, "Model proposed a file outside the strict evolution allowlist."
    if candidate.get("test_reference") != test_name:
        return False, "Model did not reference the mapped existing regression test."
    find = str(candidate.get("find", ""))
    replace = str(candidate.get("replace", ""))
    if not find or len(find) > MAX_FIND_CHARS or not replace or len(replace) > MAX_REPLACE_CHARS:
        return False, "Patch size or exact-match constraints failed."
    if source.count(find) != 1:
        return False, "Exact source block is not unique; patch refused."
    if BLOCKED_TEXT.search(replace):
        return False, "Patch introduces blocked process, network, dynamic-execution or destructive operations."
    if re.search(r"(?m)^\s*(?:import|from)\s+", replace):
        return False, "Autonomous patch may not add imports."
    if any(x in target for x in ("agent.py", "app.py", "brain.py", "evolution.py")):
        return False, "Core orchestration modules are protected."
    return True, str(candidate.get("reason", "Evidence-backed feature improvement."))[:500]


def run_cycle(app=None, focus="", force=False):
    """Run one guarded evolution cycle. Returns a factual report; no change is an acceptable result."""
    if not LOCK.acquire(blocking=False):
        return "Evolution is already running; no second cycle was started."
    try:
        ok, gate = _resource_gate(app)
        if not ok:
            return "EVOLUTION NOT STARTED: " + gate
        state = _load()
        now = time.time()
        if not force and now - float(state.get("last_epoch", 0)) < COOLDOWN_SECONDS:
            next_at = time.strftime("%Y-%m-%d %H:%M", time.localtime(float(state.get("last_epoch", 0)) + COOLDOWN_SECONDS))
            return f"Evolution cooldown is active. Next eligible cycle: {next_at}."
        recent = [x for x in state.get("history", []) if now - float(x.get("epoch", 0)) < 30 * 86400]
        if len(recent) >= MAX_CYCLES_PER_30_DAYS:
            return "Evolution paused: monthly change budget reached. More frequent self-edits would increase regression risk."

        tools = getattr(app.get_agent(), "tools", {})
        run_tests_tool = tools.get("run_tests")
        propose_tool = tools.get("propose_patch")
        apply_tool = tools.get("apply_patch")
        if not all((run_tests_tool, propose_tool, apply_tool)):
            return "Evolution unavailable: validated agent patch tools are not registered."
        baseline = run_tests_tool.fn()
        if not str(baseline).startswith("TEST SUMMARY: PASS"):
            _record(state, "blocked", "Baseline tests did not pass; no source was touched.")
            return "EVOLUTION BLOCKED: baseline test suite is not clean.\n" + str(baseline)[:3000]

        target = _target_for_focus(focus, app)
        try:
            candidate, source, test_name = _generate_candidate(target, app)
        except Exception as exc:
            _record(state, "no-change", f"Candidate generation failed: {type(exc).__name__}: {str(exc)[:200]}")
            return f"No code changed: candidate generation failed ({type(exc).__name__}: {str(exc)[:180]})."
        valid, reason = _validate(candidate, target, source, test_name)
        if not valid:
            _record(state, "no-change", reason)
            return "EVOLUTION REVIEW: no change applied. " + reason

        proposal = propose_tool.fn(file=target, find=candidate["find"], replace=candidate["replace"],
                                   why=f"Self-evolution: {reason}; expected: {str(candidate.get('expected_effect', ''))[:240]}")
        match = re.search(r"Proposal ([A-Za-z0-9_-]+) written", str(proposal))
        if not match:
            _record(state, "no-change", str(proposal)[:500])
            return "Evolution proposal rejected by the standard source guard. " + str(proposal)[:800]
        proposal_name = match.group(1)
        if not bool((getattr(app, "prefs", {}) or {}).get("autonomous_self_update", True)):
            _record(state, "proposal", f"Proposal {proposal_name} requires Creator approval.")
            return f"EVOLUTION PROPOSAL READY: {proposal_name}. Autonomous application is disabled; Creator approval is required."

        result = apply_tool.fn(proposal=proposal_name)
        success = str(result).startswith("AUTONOMOUS UPDATE APPLIED:")
        _record(state, "applied" if success else "rolled-back-or-blocked", str(result)[:900], target=target)
        return ("EVOLUTION CHANGE VERIFIED.\n" if success else "EVOLUTION CHANGE NOT RETAINED.\n") + str(result)[:2800]
    finally:
        LOCK.release()


def _record(state, result, detail, target=""):
    now = time.time()
    state["attempts"] = int(state.get("attempts", 0)) + 1
    state["last_epoch"] = now
    state["last_at"] = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(now))
    state["last_result"] = str(detail)[:500]
    if result == "applied":
        state["applied"] = int(state.get("applied", 0)) + 1
    if result in ("rolled-back-or-blocked",):
        state["rollbacks"] = int(state.get("rollbacks", 0)) + 1
    history = state.setdefault("history", [])
    history.append({"epoch": now, "at": state["last_at"], "result": result, "target": target,
                    "detail": str(detail)[:500]})
    state["history"] = history[-40:]
    _save(state)
