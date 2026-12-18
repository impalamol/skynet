"""Offline acceptance tests for the metacognitive layer. Run: python test_cognition.py"""
import json
import os
import re
import shutil
import tempfile
import time
from types import SimpleNamespace

import cognition

TMP = tempfile.mkdtemp(prefix="skynet_cognition_")
core = cognition.CognitiveCore(os.path.join(TMP, "cognition_state.json"))
fails = 0


def check(name, ok, detail=""):
    global fails
    fails += not bool(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"\n       -> {detail}" if detail else ""))


try:
    # Feedback should be tracked by category without retaining raw chat text.
    result = core.observe_user_message(
        "You changed the lyrics completely; follow my lyrics and keep the story as it is.",
        "Write a Marathi song verse following my lyrics", "[private previous answer omitted]")
    counts, _ = core.feedback_summary("writing")
    check("1 explicit correction creates a writing feedback signal", result == "negative" and counts[("writing", "negative")] == 1, counts)
    raw = open(core.path, encoding="utf-8").read()
    check("2 feedback file does not retain raw conversation wording", "changed the lyrics completely" not in raw and "private previous answer" not in raw)

    # Positive feedback records a positive signal.
    result = core.observe_user_message("Perfect, exactly what I wanted.", "Design a poster", "[answer omitted]")
    counts, _ = core.feedback_summary("design")
    check("3 explicit praise creates a design feedback signal", result == "positive" and counts[("design", "positive")] == 1, counts)

    # Persistent preferences are only saved when asked explicitly.
    result = core.observe_user_message("Remember that: preserve my original story and only polish the words.")
    counts, prefs = core.feedback_summary("writing")
    check("4 explicit preference is saved", result == "preference_saved" and prefs and "preserve my original story" in prefs[-1]["text"], prefs)
    check("5 no numeric forecast is fabricated without three outcomes",
          core.goal_forecast("write a Python script")["probability"] is None,
          core.goal_forecast("write a Python script"))

    # Forecast is computed from recorded outcomes and carries a wide interval/sample warning.
    for success, verified in ((True, True), (True, False), (False, False), (True, True), (False, False)):
        core.record_goal_outcome("write a Python script", success, steps=3, verified=verified)
    forecast = core.goal_forecast("write a Python script")
    expected = (3 + 1) / (5 + 2)
    check("6 completion forecast uses a smoothed recorded base rate",
          abs(forecast["probability"] - expected) < 1e-9 and forecast["n"] == 5, forecast)
    check("7 forecast distinguishes verified signals and observed completion",
          forecast["verified"] == 2 and "not task quality" in forecast["basis"], forecast)
    check("8 forecast interval contains the smoothed estimate",
          forecast["interval95"][0] <= forecast["probability"] <= forecast["interval95"][1], forecast["interval95"])

    # State reload proves persistence.
    reloaded = cognition.CognitiveCore(core.path)
    check("9 learned stats persist across restarts",
          len(reloaded.state["outcomes"]) == 5 and len(reloaded.state["preferences"]) == 1)

    # Self-realization output is evidence-grounded and does not claim consciousness.
    block = reloaded.context_block("Are you self-aware?", app=None)
    check("10 self-model explains real software monitoring and uncertainty",
          "Operational self-model" in block and "subjective consciousness" in block and "Python program" in block, block[-500:])
    check("11 ordinary tasks do not unnecessarily inject self-identity claims",
          "Operational self-model" not in reloaded.context_block("Can you make a poster for my song?", app=None))

    # General reasoning / prediction policies are present on all turns.
    general = reloaded.context_block("Help me fix a bug")
    check("12 context includes planning, verification, learning provenance and forecast calibration",
          all(s in general for s in ("Think protocol", "Learning protocol", "Prediction protocol", "Do not treat your previous answer as evidence")))

    check("13 report is transparent about learned data and limits",
          "COGNITIVE STATUS" in reloaded.report() and "agent-reported" in reloaded.report() and "not evidence" in reloaded.report())
    user_report = reloaded.context_block("Show your cognitive status and learning report")
    check("14 report request injects the recorded report into chat context",
          "Grounded cognitive report follows" in user_report and "3/5" in user_report, user_report[-450:])

    # The live app's state is encrypted with the login key and hidden when locked.
    encrypted_path = os.path.join(TMP, "private-cognition.enc")
    key = b"k" * 32
    secured = cognition.CognitiveCore(encrypted_path, encrypt=True)
    secured.set_key(key)
    secured.observe_user_message("Remember that: never add text to my posters.")
    blob = open(encrypted_path, "rb").read()
    check("15 encrypted state has authenticated-encryption marker and hides preference text",
          blob.startswith(b"SKC1") and b"never add text" not in blob)
    locked = cognition.CognitiveCore(encrypted_path, encrypt=True)
    check("16 locked state does not expose saved preferences", locked.locked and not locked.state["preferences"])
    wrong_key = cognition.CognitiveCore(encrypted_path, encrypt=True)
    wrong_key.set_key(b"x" * 32)
    check("17 wrong key cannot overwrite or expose encrypted state",
          wrong_key.locked and not wrong_key.state["preferences"] and open(encrypted_path, "rb").read() == blob)
    wrong_key.set_key(key)
    check("18 correct login key restores saved preference",
          not wrong_key.locked and wrong_key.state["preferences"] and "never add text" in wrong_key.state["preferences"][0]["text"])
    wrong_key.set_key(None)
    check("19 logging out clears cognitive state from memory", not wrong_key.state["preferences"] and wrong_key.locked)

    # A phrase like "correct answer is ..." is an incomplete placeholder, not a fact to learn.
    incomplete = "Your previous answer was incorrect. The correct answer is ... Learn from this correction."
    result = reloaded.observe_user_message(incomplete, "A prior question", "An unsupported answer")
    counts, _ = reloaded.feedback_summary()
    check("20 placeholder corrections are not stored as knowledge", result == "correction_incomplete" and counts[("general", "negative")] >= 1)
    guard = reloaded.context_block(incomplete)
    check("21 model is told not to claim it learned a missing correction",
          "do not know the missing correct answer" in guard.lower() and "do not say 'applying this knowledge'" in guard.lower())

    pref = "Remember this preference: Always give me direct, accurate answers. Never invent information when you are uncertain."
    result = reloaded.observe_user_message(pref)
    counts, prefs = reloaded.feedback_summary()
    check("22 'Remember this preference' saves the preference", result == "preference_saved" and any("direct, accurate answers" in x["text"] for x in prefs))

    audit = reloaded.context_block("Evaluate your last 10 responses. Identify mistakes and show evidence.")
    check("23 self-audit requires actual visible evidence", "only previous messages actually present" in audit.lower() and "do not invent incidents" in audit.lower())
finally:
    shutil.rmtree(TMP, ignore_errors=True)

print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
if fails:
    raise SystemExit(1)
