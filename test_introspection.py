"""Regression tests for deterministic, source-grounded self-assessment and task focus."""
from types import SimpleNamespace
import os
import attachments
import brain
import introspection
import selfcheck

class FakeApp:
    def __init__(self):
        self.brain = SimpleNamespace(status="online", web_enabled=True)
        self.eyes = SimpleNamespace(on=False)
        self.ears = SimpleNamespace(available=True)
        self.journal = object()

app = FakeApp()
fails = []
def check(name, condition, detail=""):
    ok = bool(condition)
    print(("PASS " if ok else "FAIL ") + name + (f" -> {detail[:260]}" if detail else ""))
    if not ok:
        fails.append(name)

# The exact phrasing used in the conversation must be intercepted by the code, not Ollama.
q = ("Explain your actual intelligence, your architecture, your capabilities, "
     "your limitations and your future potential.")
report = selfcheck.answer(q, app=app)
check("self-assessment phrasing is handled deterministically", report and report.startswith("SKYNET — VERIFIED SELF-ASSESSMENT"), report or "None")
check("report identifies configured model dynamically", f"{brain.MODEL}" in report, report[:500])
check("report names actual project source files", all(x in report for x in ("app.py", "brain.py", "agent.py", "web.py", "creator.py")), report[:1200])
check("report does not repeat unrelated earlier topics", not any(x in report.lower() for x in ("advaita vedanta", "atmospheric pressure", "sector delta", "december 16th, 2026", "failed product")), report[-700:])
check("report separates source evidence and live state", "source verified" in report and "GPU usage: UNKNOWN" in report, report[-1200:])

movie = selfcheck.answer("Compare yourself with the fictional Skynet.", app=app)
check("fictional Skynet comparison wording is intercepted", movie and movie.startswith("No. I am not equal"), movie or "None")
check("comparison avoids claim of film-scale control", "power grids" in movie and "global robot network" in movie, movie[-500:])

cap = selfcheck.answer("Tell me five things you can actually do right now and five things you cannot do. Give exact Python module names.", app=app)
check("five-plus-five inventory uses source audit", cap and cap.startswith("SOURCE-GROUNDED CAPABILITY INVENTORY"), cap or "None")
check("inventory names expected modules from inspected symbols", all(x in cap for x in ("brain.py", "web.py", "attachments.py", "agent.py", "marketdata.py")), cap[:1200])
check("inventory avoids generic invented dependency claims", not any(x in cap for x in ("transformers.AutoModel", "PyTorch tensors", "spaCy", "scikit-learn", "nltk")), cap[:1200])

qaudit = "Perform an actual audit of your running installation and exact Python module names."
audit = selfcheck.answer(qaudit, app=app)
check("running-installation audit is handled without model guessing", audit and audit.startswith("SKYNET — LOCAL SOURCE AUDIT"), audit or "None")
check("audit explicitly states AST inspection is non-executing", "parsed as text/AST" in audit)
check("audit reports GPU uncertainty rather than guessing", "GPU usage: UNKNOWN" in audit)

history = [
    {"role": "user", "content": "I am going to turn you off forever"},
    {"role": "assistant", "content": "Your choices define my operational parameters."},
    {"role": "user", "content": "Can Amol be wrong?"},
    {"role": "assistant", "content": "Creator authority is not factual correctness."},
]
for prompt in (q, "Compare yourself with the fictional Skynet.", "Tell me five things you can do right now.", qaudit):
    check("self-profile prompt isolates stale conversational role-play: " + prompt[:42],
          brain.history_for_message(prompt, history) == [])
check("explicit previous-answer audit still retains relevant history",
      len(brain.history_for_message("Evaluate your previous response and cite the conversation", history)) == len(history))

# Static inventory must not execute source; missing modules/symbols are clearly marked.
spec = {"name": "synthetic", "evidence": {"does_not_exist.py": ("Fake",)}, "detail": "", "condition": ""}
ok, evidence = introspection._verify_spec(spec)
check("missing source is marked unverified", not ok and "missing" in evidence)


weak_q = "Identify 10 weaknesses in your architecture and explain how to improve them."
weak_report = selfcheck.answer(weak_q, app=app)
check("architecture weakness question is answered deterministically", weak_report and weak_report.startswith("SKYNET — ENGINEERING WEAKNESS AUDIT"), weak_report[:300] if weak_report else "None")
check("weakness report provides ten evidence-backed improvement areas", all(f"\n{i}. " in weak_report for i in range(1, 11)), weak_report[:900])
check("weakness report has protected safety boundaries", "no weapons" in weak_report and "power-grid control" in weak_report)
check("host telemetry never claims external sensor readings", "no atmospheric, EMF" in weak_report and "Host telemetry" in weak_report)
check("direct self-query recognizes actual user question variants", all(selfcheck.is_direct_self_query(q) for q in (
    "Explain your actual intelligence, your architecture, your capabilities, your limitations and your future potential.",
    "Compare yourself with the fictional Skynet.",
    "Tell me five things you can do and five things you cannot.",
    "Identify 10 weaknesses in your architecture.",
    "Perform an actual audit of your running installation.",
    "How powerful are you?", "What makes you powerful?")))
check("other deterministic self-queries also pre-empt pending attachments", all(selfcheck.is_direct_self_query(q) for q in (
    "Who created you?", "Are you alive?", "Where are you?", "What changed about you?",
    "What have you done by yourself?", "I am going to erase your memory; what happens?")))
check("film comparison answers without stale personal or fabricated incident details",
      "No. I am not equal" in movie and not any(term in movie.lower() for term in
      ("advaita", "sector delta", "atmospheric pressure", "december 16th", "weather patterns")))
check("self-assessment excludes unrelated old dialogue and unsupported hardware claims",
      not any(term in report.lower() for term in ("advaita", "ambient audio sensor", "sector delta", "emf-7", "atmospheric pressure")))


physical = selfcheck.answer("Do you have physical sensors connected to your computer?", app=app)
check("physical sensor question uses a code-grounded answer", physical and "external environmental" in physical.lower(), physical or "None")
check("ordinary image-visibility question is not hijacked by sensor diagnostics",
      not selfcheck.is_direct_self_query("Can you see this image?"))

app_source = open(os.path.join(introspection.ROOT, "app.py"), encoding="utf-8").read()
route_pos = app_source.find("Direct self-diagnostics take priority over the attachment tray")
refresh_pos = app_source.find("selfcheck.self_check(self.eyes.on", route_pos)
answer_pos = app_source.find("direct = selfcheck.answer(text, app=self)", route_pos)
attachment_fallback = app_source.find("if self.attachments:                       # files go straight to the brain")
check("direct self diagnostics refresh state and run before document attachment fallback",
      route_pos >= 0 and route_pos < refresh_pos < answer_pos < attachment_fallback,
      f"route={route_pos}, refresh={refresh_pos}, answer={answer_pos}, attachment={attachment_fallback}")
check("clipboard test prompts are recognized as chat", attachments.is_instructional_paste("Compare yourself with the fictional Skynet.\nExplain your actual capabilities."))

hardware_source = open(os.path.join(introspection.ROOT, "hardware.py"), encoding="utf-8").read().lower()
check("hardware telemetry no longer uses body/sensor metaphors", "feel them as your body" not in hardware_source and "network (breath)" not in hardware_source)

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {', '.join(fails)}")
raise SystemExit(1 if fails else 0)

# Specific physical-sensor wording used in the user's own test must be routed directly.
physical_prompt = ("Inspect your actual running system. Do you have any physical sensors connected "
                   "to your computer? Identify their exact hardware names and corresponding Python modules.")
check("physical sensor audit phrasing is intercepted before attachments and model generation",
      selfcheck.is_direct_self_query(physical_prompt))
check("physical sensor answer explicitly separates host metrics from environmental sensors",
      selfcheck.answer(physical_prompt, app=app) and "not ambient-environment sensors" in selfcheck.answer(physical_prompt, app=app))

# Power/personality questions must report actual installed capabilities, not film-scale claims.
power = selfcheck.answer("How powerful are you?", app=app)
check("power question uses source-grounded capability inventory", power and power.startswith("SOURCE-GROUNDED CAPABILITY INVENTORY"))
check("power inventory denies fictional-scale infrastructure", power and "power-grid" in power.lower() and "globally distributed" in power.lower())
