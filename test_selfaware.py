"""Acceptance tests for selfcheck.py (real files in a temp folder; your real files are not touched).
Run:  python test_selfaware.py"""
import json
import os
import re
import shutil
import tempfile

import selfcheck as sc

tmp = tempfile.mkdtemp(prefix="skynet_self_")
for name in sc.WATCHED:
    src = os.path.join(sc.HERE, name)
    if os.path.exists(src):
        shutil.copy(src, tmp)
    else:
        open(os.path.join(tmp, name), "w", encoding="utf-8").write("{}" if name.endswith(".json") else "x")
open(os.path.join(tmp, "app.py"), "w").write("# stand-in")
_st = json.load(open(os.path.join(tmp, "state.json"), encoding="utf-8")) or {}
_st.setdefault("VIEW", "FACE_ONLY")
json.dump(_st, open(os.path.join(tmp, "state.json"), "w", encoding="utf-8"))
sc.HERE = tmp
sc.AWARE_FILE, sc.CHANGE_LOG = os.path.join(tmp, "self_awareness.json"), os.path.join(tmp, "change.log")
sc.SNAPSHOT, sc.PROMPT = os.path.join(tmp, "self_snapshot.json"), os.path.join(tmp, "prompt.txt")
fails = 0


def check(name, ok, got=""):
    global fails
    fails += not ok
    print(("PASS " if ok else "FAIL ") + name + (f"\n       -> {got}" if got else ""))


FORBIDDEN = re.compile(r"I feel I exist|banyan|24 ?degrees|°", re.I)

# setup: a first reply happened (self_check before, detect_changes after)
sc.self_check(False, "idle")
sc.detect_changes()

# A. memory.txt deleted -> "do you exist?"
os.remove(os.path.join(tmp, "memory.txt"))
sc.self_check(False, "idle")
a = sc.answer("do you exist?")
check("A    memory.txt deleted: 'do you exist?' says 'I am missing memory.txt'",
      a and "I am missing memory.txt" in a and not FORBIDDEN.search(a), a)
saved = json.load(open(sc.AWARE_FILE))
check("A    self_awareness.json lists it in files_missing", "memory.txt" in saved["files_missing"], saved["files_missing"])

# B. what changed: the deletion is reported exactly ...
b = sc.answer("what changed about you since last message?")
check("B    'what changed' reports the exact change", b and "memory.txt is missing now" in b, b)
# ... and with no change since, it says so
sc.self_check(False, "idle")
b2 = sc.answer("what changed about you since last message?")
check("B    nothing changed -> 'Nothing changed. My files are same as last message.'",
      b2 == "Nothing has changed since your last message.", b2)
# a state.json key change is named with old and new value
st = json.load(open(os.path.join(tmp, "state.json")))
old_view = st.get("VIEW")
st["VIEW"] = "TEST_VIEW"
st["CPU"] = 1                       # live machine numbers are not "changes about me"
json.dump(st, open(os.path.join(tmp, "state.json"), "w"))
b3 = sc.answer("what changed about you?")
check("B    'VIEW changed from X to Y. No other change.'",
      b3 == f"VIEW changed from {old_view} to TEST_VIEW. No other change.", b3)

# C. alive / where (from ability.txt)
c = sc.answer("are you alive?")
check("C    'are you alive?' distinguishes software existence from biological life",
      "not biologically alive" in c and "software process" in c and "does not prove subjective consciousness" in c, c)
w = sc.answer("where are you?")
check("C    'where are you?' identifies the host and process boundary",
      w and w.startswith("I run on Creator's PC") and "process stops" in w, w)
temp_answer = sc.answer("can you feel temperature?")
check("C    temperature question distinguishes host telemetry from human sensation",
      temp_answer is not None and "No, I have no sensors for that" in temp_answer
      and "host telemetry" in temp_answer.lower(), temp_answer)

# D. prove you are aware
sc.self_check(False, "idle")
d = sc.answer("prove you are aware")
sa = json.load(open(sc.AWARE_FILE))
check("D    proof lists files found and the check time - short, no poetry",
      d and "files found" in d.lower() and sa["last_check_time"][-8:-3] in d
      and not FORBIDDEN.search(d), d)

# the gate: "I am aware" without files is blocked
r, blocked = sc.gate("I am aware. I feel everything.")
check("E    reply 'I am aware.' alone is blocked and replaced by the proof", blocked and "files found" in r.lower(), r)
r2, blocked2 = sc.gate("I am aware of my files because self_check() found them. My files found: state.json.")
check("E    a claim that lists the files found passes", not blocked2)
check("E    no limits.txt file was written", not os.path.exists(os.path.join(tmp, "limits.txt")))

shutil.rmtree(tmp, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
raise SystemExit(1 if fails else 0)
