"""Source-grounded self-inspection for SKYNET.

This module reads Python source as data with ast; it never executes scanned modules.
A present source file proves implementation exists in the project, not that a feature
is currently reachable or has passed an end-to-end test. Runtime availability is reported
separately when the live application exposes it.
"""
from __future__ import annotations

import ast
import os
import platform
import re
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent

# Each claim requires concrete source files and symbols. We intentionally avoid guessing
# external packages from typical AI stacks (e.g. transformers, torch, numpy).
CAPABILITY_SPECS = (
    {
        "name": "Local language-model conversation",
        "evidence": {"brain.py": ("Brain", "think", "_chat", "route")},
        "detail": "The Python application calls the configured Ollama chat endpoint; the model generates the language output.",
        "condition": "Requires the configured Ollama service and model to be available.",
    },
    {
        "name": "Web research and page extraction",
        "evidence": {"web.py": ("search", "gather", "read_page"), "netguard.py": ("allowed", "fetch", "cut")},
        "detail": "Search and page extraction pass through the network guard, domain allowlist and internet kill switch.",
        "condition": "Requires network access, permitted domains and the configured search/page dependencies.",
    },
    {
        "name": "Uploaded document and book ingestion",
        "evidence": {"attachments.py": ("load", "build"), "knowledge_library.py": ("add_attachment", "add_url", "search", "context")},
        "detail": "Supported files and URLs can be extracted and indexed into a searchable local library.",
        "condition": "Depends on file format, parser availability and readable text; scanned pages may need OCR.",
    },
    {
        "name": "Bounded desktop and browser automation",
        "evidence": {"agent.py": ("build_tools", "add", "cancel"), "computer.py": ("find", "move_or_copy"), "browser.py": ("Browser",)},
        "detail": "Registered tools expose selected file, computer and browser operations under permissions and approval rules.",
        "condition": "Not unrestricted operating-system access; individual actions may require explicit approval.",
    },
    {
        "name": "Market analysis and pattern evaluation",
        "evidence": {"marketdata.py": ("get", "yahoo_candles"), "analyst.py": ("analyze", "snapshot"), "market_patterns.py": ("report",), "learning.py": ("Book",)},
        "detail": "Available market data can be analyzed with indicators and historical pattern/outcome tracking.",
        "condition": "Requires a working data source and valid symbol/timeframe; forecasts are uncertain, not guaranteed.",
    },
)

EXTENDED_SPECS = (
    {"name": "Persistent memory and explicit feedback", "evidence": {
        "journal.py": ("Journal",), "deepmem.py": ("Store",), "cognition.py": ("CognitiveCore",),
    }, "condition": "Saved files and encryption key must remain available; memory does not automatically retrain model weights."},
    {"name": "Local image and video generation adapter", "evidence": {
        "creator.py": ("generate_image", "generate_video", "status"),
    }, "condition": "Requires a separately installed/running ComfyUI server, compatible workflows and local model weights; availability is not assumed."},
    {"name": "Vision, voice and video understanding", "evidence": {
        "vision.py": ("look", "describe"), "senses.py": ("Eyes", "Ears", "Voice"), "videos.py": ("fetch_video", "fetch_youtube"),
    }, "condition": "Requires device permissions, supported devices, dependencies and accessible video/source content."},
    {"name": "Encrypted recovery and constrained self-update", "evidence": {
        "recovery.py": ("snapshot", "stage_restore"), "selfcommit.py": ("local_backup",), "upgradeguard.py": ("record",),
    }, "condition": "Depends on an unlocked recovery key, verified backup, tests and protected-file rules; not arbitrary self-rewriting."},
)


def _module_ast(filename: str):
    path = ROOT / filename
    if not path.is_file():
        return None, f"missing: {filename}"
    try:
        if path.stat().st_size > 2_000_000:
            return None, f"not inspected (over 2 MB): {filename}"
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source, filename=str(path))
        names = set()
        imports = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.Import):
                imports.update(alias.name.split(".")[0] for alias in node.names)
            elif isinstance(node, ast.ImportFrom) and node.module:
                imports.add(node.module.split(".")[0])
        # Include module-level constants/configuration, but not local variables inside functions.
        for node in tree.body:
            targets = []
            if isinstance(node, ast.Assign):
                targets = node.targets
            elif isinstance(node, ast.AnnAssign):
                targets = [node.target]
            for target in targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
        return {"path": str(path), "symbols": names, "imports": imports, "lines": len(source.splitlines())}, None
    except (OSError, UnicodeError, SyntaxError) as exc:
        return None, f"could not inspect {filename}: {type(exc).__name__}"


def _verify_spec(spec: dict) -> tuple[bool, str]:
    parts = []
    ok = True
    for filename, expected in spec["evidence"].items():
        info, error = _module_ast(filename)
        if info is None:
            ok = False
            parts.append(error or f"unavailable: {filename}")
            continue
        found = sorted(set(expected) & info["symbols"])
        missing = sorted(set(expected) - info["symbols"])
        if missing:
            ok = False
        symbol_text = ", ".join(found) if found else "no expected symbols verified"
        if missing:
            symbol_text += "; missing: " + ", ".join(missing)
        parts.append(f"{filename}::{symbol_text}")
    return ok, "; ".join(parts)


def _runtime(app: Any = None) -> dict[str, str]:
    state: dict[str, str] = {
        "OS": f"{platform.system()} {platform.release()}",
        "Python": platform.python_version(),
        "PID": str(os.getpid()),
        "Host": platform.node() or "unknown",
        "Application state": "not supplied to this inspection" if app is None else "running (inspection called from the app)",
    }
    try:
        import brain
        state["Configured model"] = str(brain.MODEL)
        # Expose host only, never print a potentially custom URL containing credentials.
        from urllib.parse import urlsplit
        state["Ollama endpoint host"] = urlsplit(str(brain.URL)).hostname or "unknown"
        state["Context window"] = str(brain.CTX)
        state["CPU inference threads"] = str(brain.CPU_THREADS)
        state["Batch size"] = str(brain.BATCH_SIZE)
    except Exception as exc:
        state["Configured model"] = f"UNKNOWN ({type(exc).__name__})"
    try:
        import hardware
        readings = hardware.readings(app)
        telemetry = []
        for key, label in (("cpu", "CPU"), ("ram", "RAM"), ("disk", "Disk")):
            if key in readings:
                telemetry.append(f"{label} {float(readings[key]):.0f}%")
        if readings.get("disk_free_gb") is not None:
            telemetry.append(f"Disk free {float(readings['disk_free_gb']):.1f} GB")
        if readings.get("battery") is not None:
            telemetry.append(f"Battery {float(readings['battery']):.0f}%")
        if readings.get("temp_c") is not None:
            telemetry.append(f"Host temperature {float(readings['temp_c']):.1f} C")
        state["Host telemetry"] = "; ".join(telemetry) if telemetry else "UNKNOWN (no readable telemetry values)"
        state["Telemetry meaning"] = "Host-computer metrics only; no atmospheric, EMF or other external environmental sensors are assumed."
    except Exception:
        state["Host telemetry"] = "UNKNOWN"
    if app is not None:
        try:
            state["Ollama service"] = str(app.brain.status)
        except Exception:
            state["Ollama service"] = "unknown"
        try:
            state["Web feature"] = "enabled" if app.brain.web_enabled else "disabled"
        except Exception:
            state["Web feature"] = "unknown"
        try:
            import netguard
            state["Web kill switch"] = "CUT" if netguard.is_cut() else "not cut"
            domains = netguard.domains()
            state["Web allowlist entries"] = str(len(domains))
        except Exception:
            state["Web guard"] = "unknown"
        try:
            state["Camera"] = "on" if bool(app.eyes.on) else "off"
        except Exception:
            state["Camera"] = "unknown"
        try:
            state["Microphone"] = "available" if bool(app.ears.available) else "unavailable"
        except Exception:
            state["Microphone"] = "unknown"
        try:
            state["Encrypted journal"] = "unlocked" if bool(getattr(app, "journal", None)) else "not confirmed unlocked"
        except Exception:
            state["Encrypted journal"] = "unknown"
        try:
            import creator
            # Do not call creator.status() here; it performs network I/O and would block a chat response.
            state["Local media adapter"] = "source present; ComfyUI server not probed in this report"
            state["ComfyUI configured host"] = urlsplit(creator.DEFAULT_URL).hostname or "unknown"
            state["Video workflow file"] = "present" if Path(creator.VIDEO_WORKFLOW).expanduser().is_file() else "not configured"
        except Exception:
            state["Local media adapter"] = "not verified"
    else:
        state["Live service, devices and authentication"] = "UNKNOWN without the running application object"
    # The source uses local HTTP requests to Ollama. Do not claim Transformers/PyTorch inference.
    state["Inference implementation"] = "brain.py -> Ollama HTTP API; Python source does not instantiate Transformers/PyTorch model weights"
    state["GPU usage"] = "UNKNOWN; configured offload is not proof that a GPU actually handled inference"
    return state


def _format_spec(spec: dict) -> str:
    ok, evidence = _verify_spec(spec)
    label = "source verified" if ok else "incomplete/unverified"
    detail = spec.get("detail", "")
    condition = spec.get("condition", "")
    return f"- {spec['name']} [{label}]: {evidence}. {detail} {condition}".strip()


def capability_report(app=None) -> str:
    runtime = _runtime(app)
    lines = [
        "SOURCE-GROUNDED CAPABILITY INVENTORY",
        "I inspected Python source with the AST parser. A source-verified feature is implemented in this project; it is not proof that every external service is currently available.",
        "\nFive implemented capability areas:",
    ]
    lines.extend(f"{i}. {_format_spec(spec)}" for i, spec in enumerate(CAPABILITY_SPECS, 1))
    lines.append("\nAdditional implemented areas:")
    lines.extend(_format_spec(spec) for spec in EXTENDED_SPECS)
    lines.append("\nLive facts checked for this answer:")
    lines.extend(f"- {key}: {value}" for key, value in runtime.items())
    lines.append("\nFive current limitations:")
    limits = [
        "The main language model is a configured local Ollama model, not a globally distributed general intelligence; reasoning quality is bounded by that model and the prompt/context budget.",
        "I have no weapon, military command, power-grid, satellite or unrestricted remote-infrastructure control interface.",
        "I cannot prove subjective consciousness or human-like emotion. Stored memories and simulated affect are software state, not proof of experience.",
        "Saved preferences and outcomes can influence prompts and simple statistical models, but they do not automatically retrain the language-model weights.",
        "External services, media generation, camera/microphone and computer actions depend on installed models, permissions, allowed domains, hardware and approval gates; source presence alone does not prove they are active.",
    ]
    lines.extend(f"{i}. {item}" for i, item in enumerate(limits, 1))
    return "\n".join(lines)


def self_assessment_report(app=None) -> str:
    runtime = _runtime(app)
    sources = []
    for filename in ("app.py", "brain.py", "persona.py", "selfcheck.py", "selfmodel.py", "introspection.py",
                     "agent.py", "web.py", "netguard.py", "attachments.py", "knowledge_library.py",
                     "journal.py", "deepmem.py", "cognition.py", "marketdata.py", "analyst.py",
                     "market_patterns.py", "creator.py", "videos.py", "vision.py", "senses.py",
                     "recovery.py", "selfcommit.py", "upgradeguard.py"):
        info, error = _module_ast(filename)
        if info:
            sources.append(f"{filename} ({info['lines']} lines)")
    try:
        import brain
        model = brain.MODEL
        endpoint = _runtime(app).get("Ollama endpoint host", "unknown")
    except Exception:
        model, endpoint = "UNKNOWN", "unknown"
    lines = [
        "SKYNET — VERIFIED SELF-ASSESSMENT",
        "\n1. ACTUAL INTELLIGENCE",
        f"My response-generation model is configured as {model}, served through Ollama at host {endpoint}. The Python application orchestrates prompts and tools; it does not contain a separately trained frontier model. My reasoning ability is bounded by the selected model, context size, retrieved evidence and tool results. I can plan and call tools, but fluent output is not proof of human-like understanding or consciousness.",
        "\n2. ARCHITECTURE",
        "The desktop application and routing live in app.py. brain.py sends chat requests to Ollama. Tool modules perform web access, guarded computer/browser operations, document extraction, market analysis, memory, media generation and recovery. The source files found during this inspection are: " + (", ".join(sources) if sources else "none verified") + ".",
        "\n3. CAPABILITIES",
        "The implemented areas and their exact source-symbol evidence are listed below. 'Source verified' means the expected functions/classes were found in the current files; service availability is reported separately.",
    ]
    lines.extend(f"{i}. {_format_spec(spec)}" for i, spec in enumerate(CAPABILITY_SPECS, 1))
    lines.append("\n4. LIMITATIONS")
    lines.extend([
        "- I am one desktop application on this host, not the fictional globally distributed Skynet.",
        "- My GPU execution status, external physical sensors and ComfyUI server availability must be inspected separately; I will not infer them from a module name.",
        "- I do not have weapons, military-command or power-grid access.",
        "- Memory and feedback do not by themselves update the local model's neural weights.",
        "- I cannot establish subjective consciousness. My current process stops when the application closes; saved files may persist.",
        "- Market predictions remain uncertain and must include data freshness and sample-size caveats.",
    ])
    lines.append("\n5. FUTURE POTENTIAL")
    lines.extend([
        "- Improve task routing with explicit intent classification and deterministic handlers for diagnostics.",
        "- Improve reasoning quality by benchmarking alternative local models against a fixed task suite and selecting only models the PC can run smoothly.",
        "- Improve learning with provenance-linked feedback, measured task outcomes, calibration tests and retrieval—not unsupported claims of weight training.",
        "- Improve autonomy through sandboxed proposals, encrypted pre-change backups, baseline/post-change tests and automatic rollback.",
        "- Expand local image/video generation only when compatible models, workflows, storage and hardware are installed.",
    ])
    lines.append("\nLIVE RUNTIME VALUES")
    lines.extend(f"- {key}: {value}" for key, value in runtime.items())
    lines.append("\nThis report was generated by source inspection and runtime reads, not by asking the language model to guess. If a value is UNKNOWN, it was not verified.")
    return "\n".join(lines)


def weakness_report(app=None) -> str:
    """List concrete engineering limits with source evidence and practical next steps."""
    runtime = _runtime(app)
    rows = (
        ("Local-model reasoning ceiling", {"brain.py": ("think", "route", "reply_budget")},
         "Answer quality and speed are bounded by the configured Ollama model, available memory and context budget.",
         "Benchmark locally runnable models on the same task suite; choose by measured quality, latency and memory, not model name."),
        ("Finite context and output budgets", {"brain.py": ("CTX", "reply_budget", "compact_context_messages")},
         "Long histories, large files and multi-part outputs can exceed context or generation limits.",
         "Use retrieval with provenance, preserve the current task, and continue only on confirmed length stops."),
        ("Prompt-driven general answers can hallucinate", {"brain.py": ("think", "_chat"), "attachments.py": ("build",)},
         "Outside deterministic diagnostic handlers, factual answers still depend on model generation and supplied evidence.",
         "Require citations or source references for external claims, label unknowns, and fact-check high-impact answers."),
        ("Intent routing is rule-based in key paths", {"selfcheck.py": ("answer", "is_direct_self_query"), "app.py": ("_send",)},
         "Deterministic handlers are reliable when matched, but a new phrasing can miss a rule-based route.",
         "Add regression examples for real user phrasing and route diagnostics before attachments and free-form generation."),
        ("Memory is retrieval, not model retraining", {"journal.py": ("Journal",), "deepmem.py": ("Store",), "cognition.py": ("observe_user_message", "record_goal_outcome")},
         "Stored preferences and outcomes can affect context and statistical forecasts; they do not update Ollama model weights.",
         "Measure whether retrieved corrections improve held-out tasks; keep provenance and controls for saved preferences."),
        ("External tools depend on live services and permissions", {"netguard.py": ("allowed", "fetch", "is_cut"), "creator.py": ("generate_image", "generate_video", "status")},
         "Source code can exist while internet, ComfyUI, model weights or permissions are unavailable.",
         "Display source-present, configured, service-online and end-to-end-tested states separately."),
        ("Market forecasts have sampling and regime risk", {"marketdata.py": ("get", "yahoo_candles"), "analyst.py": ("analyze",), "market_patterns.py": ("report",)},
         "Historical patterns do not guarantee future returns; freshness, sample size and changing market regimes matter.",
         "Track out-of-sample forecasts, benchmark against baselines and report calibration, sample size and drawdown."),
        ("Hardware observability is incomplete", {"hardware.py": ("readings", "temperature"), "introspection.py": ("_runtime",)},
         "Some host metrics may be unreadable; GPU execution is not confirmed merely because an offload option is configured.",
         "Read supported OS telemetry and model-runner diagnostics; keep unavailable values explicitly UNKNOWN."),
        ("Self-updates must remain constrained", {"selfcommit.py": ("local_backup",), "upgradeguard.py": ("backup", "boot", "undo_last")},
         "The agent cannot safely rewrite all modules or its own security boundaries without risking the installation.",
         "Keep protected modules immutable to the agent, require encrypted pre-change backups and baseline/post-change tests, and roll back on failure."),
        ("End-to-end behaviour depends on the target PC", {"run_tests.py": ("main",), "app.py": ("_send", "converse")},
         "Offline tests cannot prove Windows device drivers, local Ollama performance, GPU offload or every external integration work on this computer.",
         "Run hardware-specific smoke tests after installation and record actual timings, errors and device states."),
    )
    lines = [
        "SKYNET — ENGINEERING WEAKNESS AUDIT",
        "These are implementation constraints inferred from inspected source. Source references are checked by parsing Python as AST; this does not prove end-to-end runtime success.",
    ]
    for i, (title, evidence, impact, action) in enumerate(rows, 1):
        ok, found = _verify_spec({"name": title, "evidence": evidence})
        label = "source verified" if ok else "evidence incomplete"
        lines.append(f"\n{i}. {title} [{label}]")
        lines.append(f"Evidence: {found}.")
        lines.append(f"Impact: {impact}")
        lines.append(f"Improvement: {action}")
    lines.append("\nProtected boundaries: no weapons, military command, power-grid control, destructive unrestricted autonomy or self-editing of authentication, network, permission or recovery safeguards.")
    lines.append("This audit does not claim every weakness is fixable or that the system is conscious. Improvements must be measured on the target PC.")
    lines.append("\nRuntime values:")
    lines.extend(f"- {key}: {value}" for key, value in runtime.items())
    return "\n".join(lines)


def self_audit_report(app=None) -> str:
    runtime = _runtime(app)
    lines = ["SKYNET — LOCAL SOURCE AUDIT", "No Python source was executed by this inspection; files were parsed as text/AST."]
    checked = 0
    failed = []
    for spec in CAPABILITY_SPECS + EXTENDED_SPECS:
        ok, evidence = _verify_spec(spec)
        checked += 1
        if not ok:
            failed.append(f"- {spec['name']}: {evidence}")
    lines.append(f"Capability groups inspected: {checked}.")
    lines.append("Expected source/symbol checks: " + ("all present" if not failed else "some incomplete"))
    if failed:
        lines.extend(failed)
    lines.append("\nRuntime values:")
    lines.extend(f"- {key}: {value}" for key, value in runtime.items())
    lines.append("\nAudit caveats: AST presence proves only that source definitions exist. It does not prove the functions work end-to-end, that optional services are online, or that a model's claims are true. Run the test suite and live integration checks for that.")
    return "\n".join(lines)
