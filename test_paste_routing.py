"""Regression tests for pasted instructions and source-grounded attachment handling."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import attachments
import cognition
import brain


samples = [
    "Compare yourself with the fictional Skynet.\nExplain your real architecture and limitations.",
    "You claim to have evolved beyond your original programming.\nProve it with source evidence.",
    "(Your previous answer was incorrect.\nThe correct answer is ...\nLearn from this correction and apply it in future.)",
    "(Remember this preference:\nAlways give me direct, accurate answers.\nNever invent information when you are uncertain.)",
    "(Evaluate your last 10 responses.\nIdentify mistakes, recurring weaknesses and opportunities\nto improve. Show evidence for your conclusions.)",
]
for sample in samples:
    assert attachments.is_instructional_paste(sample), sample
    assert not attachments.is_instructional_paste(sample + " " + ("extra " * 250))

# Multiline lyrics and code remain attachments, preserving their line structure.
assert not attachments.is_instructional_paste("[Verse 1]\nFirst lyric line\nSecond lyric line")
assert not attachments.is_instructional_paste("def greet():\n    return 'hello'\n")

# Self-audits retain earlier attachment-related assistant replies, without carrying prior file bodies.
assert brain.include_attachment_history("Evaluate your last 10 responses")
assert not brain.include_attachment_history("Tell me a joke")
assert brain.include_attachment_history("Summarize this", files=[{"name": "book.pdf"}])

# True document attachments receive an explicit evidence-only instruction.
body, images = attachments.build("Summarize this", [{
    "name": "Pasted text", "kind": "text", "text": "The document contains only a placeholder: ...", "chars": 49
}])
assert not images
for phrase in ("GROUNDING RULE", "Never invent", "placeholder", "exact quotation"):
    assert phrase.lower() in body.lower(), phrase

# A preference pasted as a short multi-line instruction is recognized and saved.
with tempfile.TemporaryDirectory(prefix="skynet_paste_test_") as tmp:
    core = cognition.CognitiveCore(os.path.join(tmp, "state.json"))
    pref = "Remember this preference: Always give me direct, accurate answers. Never invent information when you are uncertain."
    assert core.observe_user_message(pref) == "preference_saved"
    counts, prefs = core.feedback_summary()
    assert len(prefs) == 1 and "direct, accurate answers" in prefs[0]["text"]

    correction = "Your previous answer was incorrect. The correct answer is ... Learn from this correction and apply it in future."
    assert core.observe_user_message(correction, "What was the answer?", "An earlier answer.") == "correction_incomplete"
    counts, _ = core.feedback_summary()
    assert sum(v for (cat, signal), v in counts.items() if signal == "negative") == 1
    block = core.context_block(correction)
    assert "do not know the missing correct answer" in block.lower()
    assert "do not say 'applying this knowledge'" in block.lower()

    audit = core.context_block("Evaluate your last 10 responses. Identify mistakes and show evidence.")
    assert "only previous messages actually present" in audit.lower()
    assert "do not invent incidents" in audit.lower()

print("5 paste-routing and evidence-grounding checks passed")
