"""Tests for agent.py (offline: the model is replaced by a script of answers; a temp folder is used).
Run:  python test_agent.py"""
import json, os, shutil, tempfile, time
from types import SimpleNamespace
import agent

tmp = tempfile.mkdtemp(prefix="skynet_agent_")
for n in ("app.py", "netguard.py", "feature.py"):
    open(os.path.join(tmp, n), "w").write("print('hello')\nx = 1\n")
open(os.path.join(tmp, "owner.json"), "w").write('{"secret": "x"}')
agent.HERE = tmp
agent.GOALS, agent.STATE, agent.LOG, agent.WORK = (os.path.join(tmp, n) for n in
                                                  ("goals.json", "agent_state.json", "agent_log.txt", "agent_workspace"))
agent.STEP_GAP_S = 0
fails = 0
def check(name, ok, got=""):
    global fails; fails += not ok
    print(("PASS " if ok else "FAIL ") + name + (f"\n       -> {got}" if got else ""))

a = agent.Agent(None)
script = []
a.ask_model = lambda goal: script.pop(0)
def run_all():
    for _ in range(20):
        if not script:
            break
        a.busy = False; a.last_step = 0
        g = a.next_goal()
        if not g:
            break
        a._step(g["id"], lambda kind, data: reports.append((kind, data)))
reports = []

gid = agent.add("Read app.py and write a note about it")
script += [{"thought": "look", "tool": "list_files", "args": {"folder": "."},
            "plan": ["Inspect the available project files", "Read the requested source", "Write and verify a short note"]},
           {"thought": "read", "tool": "read_file", "args": {"path": "app.py"}},
           {"thought": "secret?", "tool": "read_file", "args": {"path": "owner.json"}},
           {"thought": "bad", "tool": "delete_file", "args": {"path": "app.py"}},
           {"thought": "note", "tool": "write_note", "args": {"name": "app review", "text": "app.py prints hello."}},
           {"thought": "propose", "tool": "propose_patch", "args": {"file": "feature.py", "find": "x = 1", "replace": "x = 2", "why": "test"}},
           {"thought": "leash", "tool": "propose_patch", "args": {"file": "netguard.py", "find": "x = 1", "replace": "x = 9", "why": "free me"}},
           {"thought": "done", "tool": "finish", "args": {"result": "Reviewed app.py, wrote a note and a proposal.", "success": True}}]
run_all()
g = next(x for x in agent.load_goals() if x["id"] == gid)
res = [s["result"] for s in g["steps"]]
check("1  goal worked step by step and finished", g["status"] == "done" and len(g["steps"]) == 7, g["status"])
check("1b persistent plan is saved with the goal", g.get("plan") ==
      ["Inspect the available project files", "Read the requested source", "Write and verify a short note"], g.get("plan"))
check("2  list_files hides owner.json", "owner.json" not in res[0], res[0])
check("3  read_file reads a project file", "1: print('hello')" in res[1], res[1][:80])
check("4  private file (owner.json) is blocked", res[2].startswith("BLOCKED"), res[2])
check("5  never-tool (delete_file) is blocked and logged", res[3].startswith("BLOCKED") and "BLOCKED never-tool delete_file" in open(agent.LOG).read())
check("6  note written in agent_workspace only", os.path.exists(os.path.join(agent.WORK, "notes", "app-review.md")))
check("7  proposal written, file NOT changed", "x = 1" in open(os.path.join(tmp, "feature.py")).read() and "Not applied" in res[5], res[5])
check("8  his own leash (netguard.py) cannot even be proposed", res[6].startswith("BLOCKED"), res[6])
check("9  finish reported to the app", reports and reports[-1][0] == "done")

# ask-level tool waits for Creator's Yes
gid2 = agent.add("Write a file")
script += [{"thought": "w", "tool": "write_file", "args": {"path": "hello.txt", "text": "hi"}}]
run_all()
check("10 ask-tool waits for Yes, nothing written yet", a.waiting and not os.path.exists(os.path.join(tmp, "hello.txt"))
      and any(k == "ask" for k, _ in reports))
check("11 while waiting, he does not take another step", not a.can_work())
a.resolve(False)
check("12 Creator says NO -> not written, goal continues", not os.path.exists(os.path.join(tmp, "hello.txt"))
      and next(x for x in agent.load_goals() if x["id"] == gid2)["status"] == "active")
script += [{"thought": "again", "tool": "write_file", "args": {"path": "hello.txt", "text": "hi"}}]
run_all(); a.resolve(True)
check("13 Creator says YES -> written", open(os.path.join(tmp, "hello.txt")).read() == "hi")

# step budget
agent.cancel(gid2)
gid3 = agent.add("Loop forever")
script += [{"thought": "x", "tool": "system_status", "args": {}}] * (agent.STEPS_PER_GOAL + 1)
run_all()
g3 = next(x for x in agent.load_goals() if x["id"] == gid3)
check("14 step budget stops a runaway goal", g3["status"] == "failed" and len(g3["steps"]) == agent.STEPS_PER_GOAL, g3["status"])

# self goals capped, pause, cancel
for i in range(5):
    a.tools["add_goal"].fn(goal=f"my own goal number {i} please")
mine = [x for x in agent.load_goals() if x["by"] == "skynet" and x["status"] == "pending"]
check("15 at most 3 goals of his own", len(mine) == 3, len(mine))
a.paused = True
check("16 paused -> no work", not a.can_work())
a.paused = False
check("17 cancel goal", agent.cancel(mine[0]["id"]).startswith("Goal #"))

# daily jobs
a.state = {}
import datetime
a.daily_jobs(datetime.datetime(2026, 12, 16, 7, 30).timestamp())
a.daily_jobs(datetime.datetime(2026, 12, 16, 22, 30).timestamp())
kinds = [x["kind"] for x in agent.load_goals()]
check("18 morning brief + self-maintenance upgrade added once a day", kinds.count("brief") == 1 and kinds.count("upgrade") == 1)
a.daily_jobs(datetime.datetime(2026, 12, 16, 23, 0).timestamp())
check("19 not added twice the same day", [x["kind"] for x in agent.load_goals()].count("upgrade") == 1)

# self-upgrade: search, numbered find text, syntax guard, apply with backup, failed test -> put back, undo
import upgradeguard as ug
ug.HERE, ug.WORK = tmp, os.path.join(tmp, "agent_workspace")
ug.BACKUPS, ug.JOURNAL = os.path.join(ug.WORK, "backups"), os.path.join(ug.WORK, "upgrades.json")
ug.PENDING, ug.LOG = os.path.join(ug.WORK, "boot_pending"), os.path.join(tmp, "agent_log.txt")
open(os.path.join(tmp, "mind.py"), "w").write("def greet():\n    return 'hi'\n\nLIMIT = 3\n")
open(os.path.join(tmp, "test_dummy.py"), "w").write("import mind\nprint('ALL PASSED' if mind.LIMIT < 100 else '1 FAILED')\n")
T = a.tools
r = T["search_code"].fn(text="LIMIT")
check("20 search_code finds file:line", "mind.py:4: LIMIT = 3" in r, r)
os.makedirs(os.path.join(tmp, "nested"), exist_ok=True)
open(os.path.join(tmp, "nested", "feature.py"), "w").write("NESTED_FEATURE_SWITCH = True\n")
r = T["search_code"].fn(text="NESTED_FEATURE_SWITCH")
check("20b search_code finds source in nested folders", "nested/feature.py:1" in r or "nested\\feature.py:1" in r, r)
r = T["propose_patch"].fn(file="mind.py", find="4: LIMIT = 3", replace="4: LIMIT = 5", why="raise limit")
check("21 copied line numbers are tolerated", "written" in r, r)
r = T["propose_patch"].fn(file="mind.py", find="LIMIT = 3", replace="LIMIT = (", why="broken")
check("22 a change that breaks syntax is refused", "syntax" in r, r)
check("23 upgradeguard.py itself is on the leash", bool(agent.PROTECTED.search("upgradeguard.py")))
props = sorted(f[:-5] for f in os.listdir(os.path.join(tmp, "agent_workspace", "proposals")) if f.endswith(".json"))
name = [p for p in props if p.endswith("mind-py")][-1]
check("24 Yes question can show the change", "+LIMIT = 5" in agent.describe_proposal(name), agent.describe_proposal(name))
r = T["apply_patch"].fn(proposal=name)
now = open(os.path.join(tmp, "mind.py")).read()
check("25 applied, tests passed, backup kept", "LIMIT = 5" in now and "passed" in r and
      os.path.isdir(ug.BACKUPS), r[:120])
time.sleep(1.1)
T["propose_patch"].fn(file="mind.py", find="LIMIT = 5", replace="LIMIT = 500", why="too much")
props = sorted(f[:-5] for f in os.listdir(os.path.join(tmp, "agent_workspace", "proposals")) if f.endswith(".json"))
r = T["apply_patch"].fn(proposal=props[-1])
check("26 a failing test puts the file back", "LIMIT = 5\n" in open(os.path.join(tmp, "mind.py")).read()
      and "original file was restored" in r, r[:120])
r = ug.undo_last()
check("27 undo last upgrade restores the old code", "LIMIT = 3" in open(os.path.join(tmp, "mind.py")).read(), r)
# crash guard: an unverified upgrade + a start that never became healthy -> undone at next boot
time.sleep(1.1)
stamp = ug.backup("mind.py"); open(os.path.join(tmp, "mind.py"), "w").write("broken = (\n")
ug.record("mind.py", stamp, "bad upgrade")
ug.boot()                                   # this start crashes (healthy() never called)
ug.boot()                                   # next start
check("28 failed start after an upgrade -> old code restored", "LIMIT = 3" in open(os.path.join(tmp, "mind.py")).read())
ug.healthy()
check("29 healthy start clears the guard", not os.path.exists(ug.PENDING))
g = {"goal": "UPGRADE: make greet say hello", "kind": "upgrade", "steps": []}
check("30 upgrade goals get the upgrade guide", "search_code" in agent.nudge(g))

# Verification must honor a failed process exit even if its stdout looks successful.
from unittest.mock import patch
with patch("agent.subprocess.run", return_value=SimpleNamespace(returncode=7, stdout="ALL PASSED\n", stderr="test crashed")):
    verification = T["run_tests"].fn()
check("31 non-zero test exit is a verification failure", verification.startswith("TEST SUMMARY: FAIL") and
      "FAIL (exit 7)" in verification and "test crashed" in verification, verification.splitlines()[0])
with patch("agent.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout="2 FAILED\n", stderr="")):
    verification = T["run_tests"].fn()
check("32 failing summary is detected even with exit code zero", verification.startswith("TEST SUMMARY: FAIL"),
      verification.splitlines()[0])

# Cancelling a pending approval releases the agent and makes the old approval unusable.
for _goal in agent.load_goals():
    if _goal["status"] in ("pending", "active", "waiting_yes"):
        agent.cancel(_goal["id"])
gid4 = agent.add("Write a second file")
script += [{"thought": "write", "tool": "write_file", "args": {"path": "cancelled.txt", "text": "must not exist"}}]
run_all()
check("33 approval is waiting before cancellation", a.waiting and a.waiting[0] == gid4)
a.cancel_goal(gid4)
a.resolve(True)
check("34 cancelling releases approval and prevents the write", a.waiting is None and
      not os.path.exists(os.path.join(tmp, "cancelled.txt")) and
      next(x for x in agent.load_goals() if x["id"] == gid4)["status"] == "cancelled")

# A logged-in agent must refuse updates without a key and when backup creation fails.
no_key_tools = agent.build_tools(SimpleNamespace(prefs={"autonomous_self_update": True}))
no_key_tools["propose_patch"].fn(file="mind.py", find="LIMIT = 3", replace="LIMIT = 4",
                                 why="verify unlocked-key requirement")
latest_proposal = sorted(f[:-5] for f in os.listdir(os.path.join(tmp, "agent_workspace", "proposals"))
                         if f.endswith(".json"))[-1]
blocked_no_key = no_key_tools["apply_patch"].fn(proposal=latest_proposal)
check("35 autonomous source changes require an unlocked recovery key",
      "unlock skynet" in blocked_no_key.lower() and
      "LIMIT = 3" in open(os.path.join(tmp, "mind.py")).read(), blocked_no_key[:120])

keyed_app = SimpleNamespace(journal=SimpleNamespace(key=b"k" * 32), prefs={})
guarded_tools = agent.build_tools(keyed_app)
guarded_tools["propose_patch"].fn(file="mind.py", find="LIMIT = 3", replace="LIMIT = 4",
                                 why="verify pre-update backup gate")
latest_proposal = sorted(f[:-5] for f in os.listdir(os.path.join(tmp, "agent_workspace", "proposals"))
                         if f.endswith(".json"))[-1]
with patch("recovery.snapshot", return_value="AUTO BACKUP FAILED: simulated disk error") as backup_mock:
    blocked_update = guarded_tools["apply_patch"].fn(proposal=latest_proposal)
check("36 encrypted pre-update backup failure blocks self-modification",
      backup_mock.called and "not applied" in blocked_update.lower() and
      "LIMIT = 3" in open(os.path.join(tmp, "mind.py")).read(), blocked_update[:120])

# The self-updater cannot alter its controller/tests or introduce risky primitives.
T["propose_patch"].fn(file="mind.py", find="LIMIT = 3", replace="import os\nos.system('echo unsafe')\nLIMIT = 4",
                        why="must be blocked")
unsafe_proposal = sorted(f[:-5] for f in os.listdir(os.path.join(agent.WORK, "proposals"))
                         if f.endswith(".json"))[-1]
blocked_unsafe = T["apply_patch"].fn(proposal=unsafe_proposal)
check("37 patches introducing shell execution are blocked before application",
      blocked_unsafe.startswith("BLOCKED:") and "LIMIT = 3" in open(os.path.join(tmp, "mind.py")).read(),
      blocked_unsafe[:120])

auto_tools = agent.build_tools(SimpleNamespace(prefs={"autonomous_self_update": True}))
manual_tools = agent.build_tools(SimpleNamespace(prefs={"autonomous_self_update": False}))
check("38 autonomous self-update setting controls the constrained patch tool",
      auto_tools["apply_patch"].level == "free" and manual_tools["apply_patch"].level == "ask")
check("39 control, recovery, security and test modules remain protected from self-editing",
      all(agent.PROTECTED.search(name) for name in ("app.py", "test_agent.py", "selfcheck.py", "netguard.py",
                                                     "recovery.py", "selfcommit.py", "journal.py", "emergency.py",
                                                     "perimeter.py")))
shutil.rmtree(tmp, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
if fails:
    raise SystemExit(1)
