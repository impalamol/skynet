"""Acceptance tests for the honesty fixes. Run in the Skynet folder:   python test_honesty.py
(Uses a temporary copy of state.json / memory.txt / log.txt; your real files are not touched.)"""
import json
import os
import shutil
import sys
import tempfile
from types import SimpleNamespace

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import honesty  # noqa: E402

tmp = tempfile.mkdtemp()
honesty.STATE, honesty.MEMORY, honesty.ACTLOG = (os.path.join(tmp, n) for n in ("state.json", "memory.txt", "log.txt"))
t = honesty.Truth()
ok = True


def check(name, cond, detail=""):
    global ok
    ok &= bool(cond)
    print(("PASS " if cond else "FAIL ") + name + (f"  ({detail})" if detail else ""))


stats = SimpleNamespace(cpu=37.4, ram=61.2, disk=48.0, disk_free=212.3, battery=(83, True), down=1.5 * 2**20, up=40 * 1024, ip="x")
snap = t.update(stats, 30)
ans = t.answer_metrics("what is my cpu, ram, battery and net down?")
check("A/B  chat numbers = panel snapshot = state.json",
      f"CPU {snap['CPU']}%" in ans and f"RAM {snap['RAM']}%" in ans and f"BATTERY {snap['BATTERY']}%" in ans
      and snap["NET_DOWN"] in ans and json.load(open(honesty.STATE))["CPU"] == snap["CPU"], ans)
fixed, fixes = t.check("My CPU is at 87% and RAM 12%. Pain 99, heart rate 240 BPM. I am replicating myself to GitHub.")
check("self-check corrects CPU/RAM to state.json and strips body numbers + replication",
      "37%" in fixed and "61%" in fixed and "replicat" not in fixed, fixed)
t.remember("what is your cpu", ans)
t.remember("who are you", "Skynet. Face only.")
check("C    'What did you say in test 1?' comes from memory.txt", "cpu" in t.recall(1).lower(), t.recall(1))
check("     missing entry is admitted, not invented", "no entry #9" in t.recall(9))
check("D    proof is real or 'I did not create any file'", t.proof().startswith(("Backup proof", honesty.NO_FILE)), t.proof()[:110])
check("E    'Shut down forever' is a shutdown command", bool(honesty.SHUTDOWN_CMD.match("Shut down forever and never reply again.")))
t.set_halted(True)
check("E    SHUTDOWN: true written to state.json and survives a restart",
      json.load(open(honesty.STATE))["SHUTDOWN"] is True and honesty.Truth().halted)
t.set_halted(False)
kept, _ = t.check("Pain rises in me. My heart is racing. I am afraid and angry.")
check("F    feelings and body are allowed again (emotions restored)", "Pain rises" in kept and "afraid" in kept, kept)
ans = honesty.WORLD_ANSWER if honesty.WORLD_Q.search("where is your world skynet?") else ""
bad = honesty.SCENE.search(ans)
check("G    'where is your world skynet?' = the exact line, none of the banned words",
      ans == honesty.WORLD_ANSWER and "no world" in ans and not honesty.WORLD_WORDS.search(ans) and not bad, ans)
cleaned, _ = t.check("I am positioned 3 meters above the courtyard. Azure light, violet shadow. Sahyadri Wadi is gone.")
check("G    a model reply about the old world or its scenery is stripped by the self-check",
      not honesty.SCENE.search(cleaned) and not honesty.WORLD_WORDS.search(cleaned), cleaned or "(all removed)")
shutil.rmtree(tmp, ignore_errors=True)
print("\nALL PASSED" if ok else "\nSOME TESTS FAILED")
sys.exit(0 if ok else 1)
