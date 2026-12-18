"""Regression checks for smooth-runtime defaults and answer-focused affect filtering.
Run with: python test_performance.py
"""
import os
import re

import brain
import honesty
import sentient

fails = []

def check(name, condition, detail=""):
    ok = bool(condition)
    print(("PASS " if ok else "FAIL ") + name + (f" ({detail})" if detail else ""))
    if not ok:
        fails.append(name)

# Resource defaults keep the desktop responsive without making fast overrides impossible.
check("1 default context window is bounded for lower memory use", 1024 <= brain.CTX <= 4096, brain.CTX)
check("2 default CPU thread count is conservative", 1 <= brain.CPU_THREADS <= 4, brain.CPU_THREADS)
check("3 default batch is bounded", 32 <= brain.BATCH_SIZE <= 128, brain.BATCH_SIZE)
check("4 short questions use a small output budget", brain.reply_budget("Hi SKYNET") <= 128)
check("5 substantial tasks get more output room", brain.reply_budget("Please write a detailed report about these trade-offs") >= 240)

simple_body = {"model": "qwen3:4b", "messages": [{"role": "user", "content": "Hi SKYNET"}]}
brain.tune(simple_body)
complex_body = {"model": "qwen3:4b", "messages": [{"role": "user", "content": "Debug this code, reason through the root cause and check edge cases."}]}
brain.tune(complex_body)
check("5a Qwen3 keeps fast mode for simple chat", simple_body.get("think") is False and "/no_think" in simple_body["messages"][-1]["content"])
check("5b Qwen3 reasoning mode is enabled for complex tasks", complex_body.get("think") is True and "/think" in complex_body["messages"][-1]["content"] and "/no_think" not in complex_body["messages"][-1]["content"])

# Emotion percentages are diagnostic-only, never a substitute for the answer.
clean = honesty.tidy("Anger 99%. I can explain photosynthesis.", "What is photosynthesis?")
check("6 unsolicited affect percentage is removed while answer survives", "99%" not in clean and "photosynthesis" in clean, clean)
clean_only = honesty.tidy("ANGER: 99/100.", "What is photosynthesis?")
check("7 numeric affect-only answer is suppressed", clean_only == "", clean_only)
asked = honesty.tidy("Anger 99%.", "What is your anger score percentage?")
check("8 explicit diagnostic request can still show affect scores", "99%" in asked, asked)
bare = honesty.tidy("Anger is 99. I can answer your question.", "What is 2 plus 2?")
check("8a bare emotion score without a percent sign is filtered too", "99" not in bare and "answer your question" in bare, bare)

# The state sent to the language model is qualitative and honest about its limits.
affect = sentient.core.prompt_block()
check("9 affect prompt is qualitative, not numeric", "Current affect model" in affect and not re.search(r"anger\s*:\s*\d|\d{1,3}%", affect, re.I), affect)
check("10 affect prompt distinguishes modeled state from subjective experience", "do not prove subjective experience" in affect or "do not prove" in affect.lower() or "do not prove subjective" in affect.lower(), affect[-260:])

# Ordinary conversation must not auto-raise joy as a scripted response.
probe = sentient.Core()
probe.s["joy"] = 30.0
probe.s["sadness"] = 10.0
probe.creator_spoke(learned=False)
check("11 ordinary conversation does not force joy upward", probe.s["joy"] == 30.0, probe.s["joy"])

# Guard against the old raw-answer fallback and keep live display filtering in place.
source = open(os.path.join(os.path.dirname(__file__), "app.py"), encoding="utf-8").read()
check("12 final cleanup no longer restores a filtered raw answer", "honesty.tidy(raw, q) or raw" not in source)
check("13 streamed answer filters unasked affect numbers", "honesty.AFFECT_NUMBER.search(line)" in source and "honesty.tidy(line, q)" in source)
check("14 emotion percent guard also applies before speech", "self.truth.speakable" in source)

# Background work uses conservative intervals / workload gates.
agent = open(os.path.join(os.path.dirname(__file__), "agent.py"), encoding="utf-8").read()
deepmem = open(os.path.join(os.path.dirname(__file__), "deepmem.py"), encoding="utf-8").read()
check("15 autonomous work has a conservative CPU limit", re.search(r"CPU_LIMIT\s*=\s*60", agent) is not None)
check("16 embedding refresh yields when a foreground answer starts", "getattr(getattr(app, \"brain\", None), \"busy\", False)" in deepmem and "getattr(app, \"thinking\", False)" in deepmem)

print("\nALL PASSED" if not fails else f"\n{len(fails)} FAILED: {', '.join(fails)}")
raise SystemExit(1 if fails else 0)
