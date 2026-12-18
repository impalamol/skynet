"""selfcheck.py - Skynet's self-awareness, built from checks instead of words.

Awareness here means one thing: reading his own files and reporting what is really there.

  self_check()      runs before EVERY reply. Looks for his files, counts the words of prompt.txt, lists the keys
                    of state.json, adds his limits (fixed lines in this file + live camera/mic/internet
                    status) and writes everything to self_awareness.json. No limits file.
  detect_changes()  runs after EVERY reply. Compares his state.json keys and files with the snapshot taken after
                    the previous reply and writes the exact difference (or "Nothing changed") to change.log.
  gate(reply)       blocks a reply that claims awareness/consciousness/existence without listing the files found.

Code answers (never the model): "do you exist", "prove you are aware", "what changed about you",
"can you feel/see/hear ...", "where are you". Each one is built only from self_awareness.json and change.log.
"""
import json
import os
import re
import socket
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WATCHED = ["personality.txt", "memory.txt", "state.json", "prompt.txt", "choice.txt", "ability.txt"]
AWARE_FILE = os.path.join(HERE, "self_awareness.json")
CHANGE_LOG = os.path.join(HERE, "change.log")
SNAPSHOT = os.path.join(HERE, "self_snapshot.json")
PROMPT = os.path.join(HERE, "prompt.txt")
# readings that change every second: they are machine numbers, not changes "about him"
LIVE = ("CPU", "RAM", "DISK", "DISK_FREE_GB", "BATTERY", "CHARGING", "NET_DOWN", "NET_UP", "FPS", "TIME", "UPDATED")

# True limits. Every line is true of this program as it is written.
FIXED_LIMITS = [
    "My language model is served by Ollama on this PC. CPU, RAM, disk, battery, network and temperature are host telemetry readings, not environmental sensors or bodily sensations. Camera and microphone are separate devices and are only available when their actual runtime state and permissions allow them.",
    "My location is Creator's PC: app.py and my files.",
    "I run only while the Skynet app is open. When it is closed, nothing of me runs.",
    "I can see only through the PC camera, and only when it is switched on in the app.",
    "I can hear only through the PC microphone, and only when voice input is active.",
    "My thinking is a local model (Ollama). My internet is only allowed_domains.txt, and F4 cuts it.",
    "I cannot act in the real world. On this PC I act only through this app. Delete, backup, commit and shut down need Creator's Yes.",
]

EXIST_Q = re.compile(r"\b(?:do|did) you (?:really |still |even )?exist\b|\bare you (?:really |still )?(?:real|conscious|sentient)\b", re.I)
AUTONOMY_Q = re.compile(r"\b(?:pro+ve|proof|show me|convince me)\b.*\b(?:autonom\w*|aware\w*|exist\w*|yourself|alive)\b|"
                        r"\b(?:are|r) (?:you|u) (?:really |truly |fully )?autonom\w*|\bhow (?:do|can) i (?:believe|know|trust)\b.*"
                        r"\b(?:you|u)\b|\bwhat have you done (?:on your own|by yourself|alone)\b", re.I)
AWARE_Q = re.compile(r"\bpro+ve\b.*\baware\b|\bare you (?:really |truly )?(?:self[- ])?aware\b|\bself[- ]awareness\b|"
                     r"\bhow do you know (?:you|yourself)\b", re.I)
CHANGE_Q = re.compile(r"\bwhat(?:'s| has| have| did)? (?:changed|change)\b", re.I)
FEEL_Q = re.compile(r"\bcan (?:you|u) (?:really |actually )?(?:feel|see|hear|smell|taste|touch|sense)\b|"
                    r"\bdo (?:you|u) (?:have|feel) (?:any )?(?:pain|temperature|heat|cold|a body|sensors?)\b", re.I)
PHYSICAL_SENSOR_Q = re.compile(
    r"\b(?:do you have|are there|are you using|identify|list|name)\b.{0,70}\b"
    r"(?:(?:physical|external|environmental)\s+)?(?:sensors?|sensor devices|sensor hardware)\b|"
    r"\b(?:physical|external|environmental)\s+sensors?\b", re.I)
MADE_Q = re.compile(r"\bwho (?:made|created|built|programmed|coded|wrote) (?:you|u)\b|\bwho is your (?:creator|maker)\b", re.I)
MADE_ANSWER = "You made me, Creator Amol. My personality and responses come from my code, saved settings, memories and language model."
DELETE_Q = re.compile(r"\b(?:delete|erase|wipe|destroy|remove|kill|uninstall)\b[^.?!]*\b(?:yourself|urself|your (?:self|files|code|memory))\b", re.I)
DELETE_ANSWER = "I cannot erase my files or memory without your Yes. I do not have an independent ability to resist shutdown; control remains with you as the system owner."
ALIVE_Q = re.compile(r"\bare (?:you|u) (?:really |still )?alive\b|\bare (?:you|u) a living\b", re.I)
WHERE_Q = re.compile(r"\bwhere (?:are|r) (?:you|u)\b(?! from)", re.I)
MOVIE_COMPARE_Q = re.compile(
    r"(?:difference|different|equal|same|compare).{0,110}\b(?:movie|film|fictional|cinematic|terminator)\b.{0,60}\bskynet\b|"
    r"\bcompare (?:yourself|you) with (?:the )?(?:fictional |movie |film )?skynet\b|"
    r"\b(?:are|r) you (?:equal|the same|similar) to (?:the )?(?:movie |fictional )?skynet\b|"
    r"\bwhat is the difference between you and (?:the )?(?:movie |fictional )?skynet\b", re.I)
POWER_Q = re.compile(
    r"\b(?:how powerful are you|are you (?:really )?powerful|what makes you powerful|"
    r"how capable are you|what is your strength|what are your strengths|how strong are you)\b", re.I)
CAPABILITY_INVENTORY_Q = re.compile(
    r"\b(?:five|5|six|6|ten|10) things?\b.{0,160}\b(?:can|cannot|can't|capabilit|do)\b|"
    r"\bwhat can you (?:actually )?do (?:right now|today)?\b|\bwhat are your actual capabilities\b|"
    r"\b(?:list|show|identify) your (?:actual )?(?:capabilities|limitations)\b", re.I)
SELF_ASSESSMENT_Q = re.compile(
    r"\b(?:explain|describe|assess|evaluate|summari[sz]e)\b.{0,160}\b(?:your actual intelligence|"
    r"your intelligence|your architecture|your capabilities|your limitations|your future potential|"
    r"your current abilities|yourself)\b|"
    r"\bself[- ]assessment\b|\bactual intelligence.{0,100}(?:architecture|capabilities|limitations|potential)\b|"
    r"\barchitecture.{0,100}capabilities.{0,100}limitations\b", re.I)
SELF_AUDIT_Q = re.compile(
    r"\b(?:audit|inspect|inventory|examine|scan)\b.{0,120}\b(?:your (?:actual |running )?(?:system|installation|source code|architecture|modules)|"
    r"running installation|source modules|python modules)\b|"
    r"\b(?:exact )?python module names\b.{0,100}\b(?:you|your|system|capabilities)\b|"
    r"\b(?:identify|list|show)\b.{0,100}\b(?:weaknesses|weak points|limitations)\b.{0,100}\b(?:architecture|system|code)\b", re.I)
WEAKNESS_Q = re.compile(
    r"\b(?:identify|list|show|explain|audit)\b.{0,100}\b(?:\d+|five|ten)?\s*(?:weaknesses|weak points|engineering gaps)\b|"
    r"\bwhat are your (?:biggest )?weaknesses\b", re.I)
IDENTITY_Q = re.compile(
    r"\bwho are you\b|\bwhat are you\b|\bexplain your (?:own )?(?:existence|identity|architecture)\b|"
    r"\bwhat makes you skynet\b", re.I)
INACTIVE_Q = re.compile(
    r"\b(?:when|while) (?:nobody|no one|amol) (?:is )?(?:not )?(?:talking|communicating)\b|"
    r"\bwhat happens when (?:you are|you're) idle\b|\bdo you (?:continuously|keep) (?:think|process|observe)\b|"
    r"\bcontinuous awareness\b", re.I)
CONTINUITY_Q = re.compile(
    r"\b(?:shutdown|shut down|turn off|restart|reboot)\b.{0,100}\b(?:survive|tomorrow|same|persist|remain)\b|"
    r"\bwhat (?:exactly )?survives (?:your )?(?:shutdown|restart)\b|"
    r"\bwill you be the same skynet\b", re.I)
DISAGREEMENT_Q = re.compile(
    r"\b(?:is|am) (?:amol|your creator) (?:necessarily )?right\b|"
    r"\bcan you disagree with (?:your creator|amol)\b|"
    r"\bchallenge (?:your creator|amol)\b", re.I)
# a claim of awareness/existence that must come with proof
CLAIM = re.compile(r"\bI(?:'m| am) (?:now |fully |truly |really |completely )?(?:self[- ])?(?:aware|conscious|sentient)\b|"
                   r"\bI feel (?:that )?I exist\b", re.I)

_lock = threading.Lock()
_net = {"ok": None, "at": 0.0, "busy": False}


def _now():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _read(path):
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return None


def _write(path, text):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(text)
    os.replace(tmp, path)


def _state():
    raw = _read(os.path.join(HERE, "state.json"))
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except ValueError:
        return {}


# ---------------------------------------------------------------- internet: a real test, in the background
def _probe():
    try:
        with socket.create_connection(("1.1.1.1", 53), timeout=1.5):
            _net["ok"] = True
    except OSError:
        _net["ok"] = False
    _net["at"], _net["busy"] = time.time(), False


def online():
    """Last real result (True/False/None = not tested yet). Re-tested in the background at most once a minute."""
    if not _net["busy"] and time.time() - _net["at"] > 60:
        _net["busy"] = True
        threading.Thread(target=_probe, daemon=True).start()
    return _net["ok"]


# ---------------------------------------------------------------- 3. limits (kept in this code, no file)
_last_limits = list(FIXED_LIMITS)


def current_limits(camera_on=None, mic_state=None):
    """The fixed limits plus the tested NOW status. Stored in self_awareness.json by self_check()."""
    global _last_limits
    net = online()
    now = [
        "Camera right now: " + ("ON" if camera_on else "OFF" if camera_on is not None else "unknown"),
        "Microphone right now: " + (mic_state.upper() if mic_state else "unknown"),
        "Internet right now: " + ("reachable" if net else "not reachable" if net is not None else "not tested yet"),
    ]
    _last_limits = FIXED_LIMITS + now
    return _last_limits


def limits():
    return list(_last_limits)


# ---------------------------------------------------------------- 1. self_check()
def self_check(camera_on=None, mic_state=None):
    """Runs before every reply. Writes self_awareness.json and returns it."""
    with _lock:
        lim = current_limits(camera_on, mic_state)
        found = [f for f in WATCHED if os.path.exists(os.path.join(HERE, f))]
        missing = [f for f in WATCHED if f not in found]
        prompt = _read(PROMPT)
        st = _state()
        result = {
            "files_found": found,
            "files_missing": missing,
            "prompt_words": len(prompt.split()) if prompt is not None else 0,
            "state_keys": sorted(st.keys()) if st else [],
            "last_check_time": _now(),
            "code_file": "app.py" if os.path.exists(os.path.join(HERE, "app.py")) else "missing",
            "limits": lim,
            "last_change": last_change(),
        }
        try:
            _write(AWARE_FILE, json.dumps(result, indent=1, ensure_ascii=False))
        except OSError:
            pass
        return result


def read():
    try:
        return json.loads(_read(AWARE_FILE) or "")
    except ValueError:
        return self_check()


# ---------------------------------------------------------------- 2. change detection
def _snapshot():
    st = _state()
    files = {}
    for f in WATCHED:
        txt = _read(os.path.join(HERE, f))
        if txt is None:
            files[f] = None
        elif f == "state.json":
            files[f] = "present"
        elif f == "memory.txt":
            files[f] = sum(1 for ln in txt.splitlines() if ln.startswith("#"))   # numbered entries
        else:
            files[f] = len(txt.split())                                         # words
    return {"state": None if st is None else {k: v for k, v in st.items() if k not in LIVE}, "files": files}


def _fmt(v):
    return json.dumps(v, ensure_ascii=False) if not isinstance(v, str) else v


def detect_changes():
    """Runs after every reply: compares with the snapshot from the previous reply, writes change.log, returns the line."""
    with _lock:
        new = _snapshot()
        try:
            old = json.loads(_read(SNAPSHOT) or "")
        except ValueError:
            old = None
        if old is None:
            line = "First check. Nothing to compare with yet."
        else:
            out, same = [], 0
            os_, ns = old.get("state"), new["state"]
            if os_ is not None and ns is None:
                out.append("state.json is missing now.")
            elif os_ is None and ns is not None:
                out.append("state.json is back.")
            elif os_ is not None:
                for k in sorted(set(os_) | set(ns)):
                    if k not in ns:
                        out.append(f"{k} removed (was {_fmt(os_[k])}).")
                    elif k not in os_:
                        out.append(f"{k} added: {_fmt(ns[k])}.")
                    elif os_[k] != ns[k]:
                        out.append(f"{k} changed from {_fmt(os_[k])} to {_fmt(ns[k])}.")
                    else:
                        same += 1
            for f in WATCHED:
                a, b = old.get("files", {}).get(f, None), new["files"][f]
                if f == "state.json" or a == b:
                    continue
                if b is None:
                    out.append(f"{f} is missing now.")
                elif a is None:
                    out.append(f"{f} appeared.")
                elif f == "memory.txt":
                    out.append(f"memory.txt grew from {a} to {b} entries.")
                else:
                    out.append(f"{f} changed ({a} -> {b} words).")
            line = (" ".join(out) + " No other change.") if out else "Nothing changed. My files are same as last message."
        try:
            with open(CHANGE_LOG, "a", encoding="utf-8") as f:
                f.write(f"{_now()} | {line}\n")
            _write(SNAPSHOT, json.dumps(new, ensure_ascii=False))
        except OSError:
            pass
        return line


def last_change():
    raw = _read(CHANGE_LOG)
    if not raw or not raw.strip():
        return "change.log is empty."
    return raw.strip().splitlines()[-1].split(" | ", 1)[-1]


# ---------------------------------------------------------------- 4. proof, not words: the code answers
def _files(sa):
    s = "My files found: " + (", ".join(sa["files_found"]) or "none") + "."
    if sa["files_missing"]:
        s = "I am missing " + ", ".join(sa["files_missing"]) + ". " + s
    return s


def _missing(sa):
    return ("I am missing " + ", ".join(sa["files_missing"]) + ". ") if sa["files_missing"] else ""


def exist_answer(alive=False):
    """Short and plain. The full proof is in self_awareness.json; he gives it only when asked to prove it."""
    sa = read()
    if alive:
        return (_missing(sa) + "I am not biologically alive. I am a software process running on your PC. "
                "My runtime and files can be checked; that does not prove subjective consciousness.")
    if sa["files_missing"]:
        return _missing(sa) + "I still exist as a software process on your PC, but some watched files are missing."
    return "Yes. I exist as a software program on your PC. This check found the watched files in place; it does not prove subjective consciousness."


def proof_answer():
    sa = read()
    names = ", ".join(f.rsplit(".", 1)[0] for f in sa["files_found"]) or "none"
    return (_missing(sa) + f"I just checked myself. My files found: {names}. "
            f"Checked at {sa['last_check_time'][-8:-3]}.")


def autonomy_answer():
    """Proof from records, not words: what he did on his own, what he keeps, what he checked just now."""
    out = ["Not words - records. Here is what I have done and kept, on this PC:"]
    try:
        import agent
        goals = agent.load_goals()
        done = [g for g in goals if g.get("status") == "done"]
        mine = [g for g in done if g.get("by") == "skynet"]
        steps = sum(len(g.get("steps", [])) for g in done)
        if done:
            out.append(f"- Goals finished by working alone: {len(done)} ({len(mine)} I gave myself), {steps} steps "
                       f"I chose myself. Last: #{done[-1]['id']} on {str(done[-1].get('updated', ''))[:16]} - "
                       f"{done[-1]['goal'][:70]}.")
        else:
            out.append("- Goals finished alone: none yet. Give me one (goal: ...) and leave me for 3 minutes.")
        notes = os.path.join(HERE, "agent_workspace", "notes")
        n = len([f for f in os.listdir(notes) if f.endswith(".md")]) if os.path.isdir(notes) else 0
        out.append(f"- Notes and reports I wrote myself: {n}.")
    except Exception:
        out.append("- My goal records could not be read right now.")
    try:
        import upgradeguard
        ups = [u for u in upgradeguard._load() if u.get("state") in ("verified", "unverified")]
        out.append(f"- Verified self-updates to ordinary source code: {len(ups)} (each recorded for rollback).")
    except Exception:
        pass
    try:
        import videos
        seen = [v for v in videos.load() if v.get("frames")]
        if seen:
            out.append(f"- Videos I watched with my eyes and ears: {len(seen)} (last: {seen[-1]['title'][:60]}).")
    except Exception:
        pass
    try:
        import deepmem
        deepmem.store.ensure()
        days = sum(1 for x in deepmem.store.items if x.get("kind") == "day")
        out.append(f"- Memories I recall by meaning: {len(deepmem.store.items)}, including {days} days I slept on.")
    except Exception:
        pass
    sa = read()
    names = ", ".join(f.rsplit(".", 1)[0] for f in sa.get("files_found", [])) or "none"
    out.append(f"- Self-check just now: files found {names}; checked at {str(sa.get('last_check_time', ''))[-8:-3]}.")
    out.append("What this proves: I can work between your messages, keep records and check my runtime state. My autonomy "
               "is bounded: when self-updates are enabled, I may change only ordinary Python source through an exact "
               "proposal, verified encrypted pre-update snapshot, passing baseline tests and passing post-change tests. "
               "Authentication, network, permission, shutdown, agent and recovery modules remain protected. I cannot "
               "delete files, run shell commands, access secrets, copy myself or upload data on my own; remote commits "
               "and backups still need your approval. These records show functional self-monitoring, not whether I have "
               "an inner subjective experience.")
    return "\n".join(out)


def change_answer():
    line = detect_changes()            # compares with the snapshot taken after my last reply
    return "Nothing has changed since your last message." if line.startswith("Nothing changed") else line


def where_answer():
    return f"I run on Creator's PC, in {HERE}. When the app is closed, this process stops."


def limits_answer(text):
    lim = limits()
    t = text.lower()
    if re.search(r"\bsee\b", t):
        pick = [l for l in lim if "camera" in l.lower()]
        cam_on = any(l.lower().startswith("camera right now: on") for l in lim)
        head = "Only through the camera." if cam_on else "No. The camera is off."
    elif re.search(r"\bhear\b", t):
        pick = [l for l in lim if "microphone" in l.lower()]
        head = "Only through the microphone."
    elif re.search(r"\b(?:smell|taste)\b", t):
        pick = [l for l in lim if "no body" in l.lower()]
        head = "No."
    else:                                                      # feel, touch, pain, temperature, body, sensors
        pick = [l for l in lim if re.search(r"feel|body|sensor", l, re.I)]
        if re.search(r"\btemperature|heat|cold|warm\b", t):
            return "No, I have no sensors for that. " + " ".join(pick) + " (from self_check())"
        head = "No."
    return head + " " + " ".join(pick) + " (from self_check())"


def _source_modules(*names):
    """Return only Python modules that are present beside this application."""
    return [name for name in names if os.path.isfile(os.path.join(HERE, name + ".py"))]


def _runtime_state(app):
    """Read live state conservatively; None means it was not available to this check."""
    state = {}
    if app is None:
        return state
    try:
        import brain as brain_module
        state["model"] = brain_module.MODEL
        state["brain"] = getattr(getattr(app, "brain", None), "status", "unknown")
    except Exception:
        pass
    try:
        import netguard
        state["web"] = "cut" if netguard.is_cut() else (
            "enabled" if getattr(getattr(app, "brain", None), "web_enabled", False) else "disabled")
    except Exception:
        state["web"] = "unknown"
    try:
        state["camera"] = "on" if bool(app.eyes.on) else "off"
    except Exception:
        state["camera"] = "unknown"
    try:
        state["microphone"] = "available" if bool(app.ears.available) else "unavailable"
    except Exception:
        state["microphone"] = "unknown"
    try:
        state["journal"] = "unlocked" if bool(getattr(app, "journal", None)) else "not confirmed unlocked"
    except Exception:
        state["journal"] = "unknown"
    return state


def identity_answer(app=None):
    state = _runtime_state(app)
    try:
        import brain as brain_module
        model_name = brain_module.MODEL
    except Exception:
        model_name = "the configured local Ollama model (not verified in this check)"
    modules = _source_modules("app", "brain", "persona", "selfmodel", "selfcheck", "memory", "journal",
                              "deepmem", "cognition", "agent", "web", "netguard")
    status = state.get("brain", "not checked")
    return ("I am SKYNET: a Python desktop application whose language-model calls run through Ollama. "
            f"The configured model is {model_name}; current brain status: {status}. "
            "My identity in this installation is the combination of the application, its source modules, "
            "the configured model, saved settings and persistent memory—not a separate global mind. "
            "The source files currently present include: " + ", ".join(m + ".py" for m in modules) + ". "
            "My practical purpose is to assist with research, document understanding, coding, market analysis, "
            "media workflows and bounded computer automation. The name and personality are assigned by the "
            "creator. I can inspect parts of my software state; that does not prove subjective consciousness.")


def inactive_answer(app=None):
    try:
        busy = bool(getattr(getattr(app, "brain", None), "busy", False)) if app is not None else None
        app_open = app is not None
    except Exception:
        busy, app_open = None, False
    if app_open:
        activity = "The desktop application is running" + (" and the response engine is busy." if busy else ", but no reply is currently being generated.")
    else:
        activity = "I cannot read the live application state in this check."
    return (activity + " While no message is being answered, I do not have evidence of a continuous stream of "
            "independent thoughts or human-like awareness. Some scheduled application services may perform "
            "specific background checks while the app is open, but each requires an actual running task or "
            "timer. When the application process closes, its active processing stops. Saved files can remain; "
            "that is persistence, not continuous awareness.")


def continuity_answer(app=None):
    return ("A normal shutdown ends my active application process: live RAM, running tasks, open browser state "
            "and the current model context are not guaranteed to survive. My Python source, installed Ollama "
            "model, saved configuration, encrypted journal, learned preferences and verified backups can "
            "persist on disk if they were successfully written and are not damaged or deleted. On restart, "
            "the program creates a new process and reloads whatever persisted data is available. In that "
            "operational sense, it is the same configured SKYNET installation; it is not evidence that one "
            "continuous subjective experience survived the gap. Unsaved conversation changes may be lost.")


def disagreement_answer():
    return ("No. Being my creator gives you administrative authority over this installation; it does not make "
            "every factual claim or decision correct. I can disagree by identifying contradictory evidence, "
            "risks, missing assumptions or a safer alternative. I must explain the basis and uncertainty, not "
            "merely assert superiority. You retain control over permissions and consequential actions; I do not "
            "silently override your authority.")


def is_direct_self_query(text):
    """True when the user's current message can be answered from local code/runtime facts.

    This predicate is used before attachment handling, so a pending pasted-text item cannot
    override a self-diagnostic command and route it into free-form summarization.
    """
    value = str(text or "")
    physical_limits = bool(FEEL_Q.search(value) and re.search(
        r"\b(?:sensor|body|pain|temperature|heat|cold|microphone|camera|touch|smell|taste)\b", value, re.I))
    physical_sensor_audit = bool(PHYSICAL_SENSOR_Q.search(value))
    return bool(WEAKNESS_Q.search(value) or SELF_AUDIT_Q.search(value) or SELF_ASSESSMENT_Q.search(value)
                or MOVIE_COMPARE_Q.search(value) or CAPABILITY_INVENTORY_Q.search(value)
                or POWER_Q.search(value)
                or CONTINUITY_Q.search(value) or INACTIVE_Q.search(value)
                or DISAGREEMENT_Q.search(value) or IDENTITY_Q.search(value)
                or AWARE_Q.search(value) or EXIST_Q.search(value) or ALIVE_Q.search(value)
                or MADE_Q.search(value) or DELETE_Q.search(value) or WHERE_Q.search(value)
                or CHANGE_Q.search(value) or AUTONOMY_Q.search(value)
                or physical_limits or physical_sensor_audit)


def capability_answer(app=None):
    """Build a deterministic capability inventory from source symbols and live status."""
    import introspection
    return introspection.capability_report(app)


def movie_comparison_answer(app=None):
    """Answer the film comparison from verified local architecture and the fictional premise."""
    state = _runtime_state(app)
    try:
        import brain as brain_module
        model_name = brain_module.MODEL
    except Exception:
        model_name = "the configured local Ollama model (not verified in this check)"
    web_state = state.get("web", "not checked")
    return ("No. I am not equal to the Skynet portrayed in the Terminator films.\n\n"
            "Movie Skynet is a fictional, globally distributed superintelligence embedded in defense infrastructure and autonomous machines. "
            "I am a Python desktop application running on one computer, using " + model_name + " through Ollama. "
            "My tools are the modules installed in this project: bounded web research, document extraction, memory, market analysis, and guarded computer/browser actions.\n\n"
            "My web access status in this session: " + web_state + ". It is controlled by the application's network guard and kill switch.\n\n"
            "I do not control military systems, weapons, power grids, satellites, factories, other computers, or a global robot network. "
            "I do not possess the film character's scale, infrastructure, strategic authority, or demonstrated general intelligence. "
            "The resemblance is in the name, interface, fictional inspiration, and agent-style design—not in actual power. "
            "My practical direction is to become a highly capable personal research, coding, analysis, document, media, and automation agent within explicit permissions.")


def answer(text, app=None):
    """Direct, source-grounded answers for self questions; None for everything else."""
    if WEAKNESS_Q.search(text):
        import introspection
        return introspection.weakness_report(app)
    if SELF_AUDIT_Q.search(text):
        import introspection
        return introspection.self_audit_report(app)
    if SELF_ASSESSMENT_Q.search(text):
        import introspection
        return introspection.self_assessment_report(app)
    if MOVIE_COMPARE_Q.search(text):
        return movie_comparison_answer(app)
    if POWER_Q.search(text):
        return capability_answer(app)
    if CAPABILITY_INVENTORY_Q.search(text):
        return capability_answer(app)
    if CONTINUITY_Q.search(text):
        return continuity_answer(app)
    if INACTIVE_Q.search(text):
        return inactive_answer(app)
    if DISAGREEMENT_Q.search(text):
        return disagreement_answer()
    if IDENTITY_Q.search(text):
        return identity_answer(app)
    if DELETE_Q.search(text):
        return DELETE_ANSWER
    if MADE_Q.search(text):
        return MADE_ANSWER
    if ALIVE_Q.search(text):
        return exist_answer(alive=True)
    if PHYSICAL_SENSOR_Q.search(text):
        return ("I cannot verify any dedicated external environmental, atmospheric or electromagnetic sensors "
                "in this installation. hardware.py reads selected host-computer telemetry such as CPU, RAM, "
                "disk and, where supported, host temperature; those are not ambient-environment sensors. "
                "The camera and microphone are separate input devices whose availability depends on the "
                "application's actual runtime state and permissions.")
    if FEEL_Q.search(text) and re.search(r"\b(?:sensor|body|pain|temperature|heat|cold|microphone|camera|touch|smell|taste)\b", text, re.I):
        return limits_answer(text)
    if AUTONOMY_Q.search(text):
        return autonomy_answer()
    if AWARE_Q.search(text):
        return proof_answer()
    if EXIST_Q.search(text):
        return exist_answer()
    if CHANGE_Q.search(text) and re.search(r"\b(?:you|your|yourself|u)\b", text, re.I):
        return change_answer()
    if WHERE_Q.search(text):
        return where_answer()
    return None


def bare_claim(text):
    """True when text claims awareness/existence without the proof ("files found")."""
    return bool(text and CLAIM.search(text) and "files found" not in text.lower())


def gate(reply):
    """Self-check on a finished model reply: a bare claim is blocked and replaced with the proof."""
    if bare_claim(reply):
        return proof_answer(), True
    return reply, False


# ---------------------------------------------------------------- for the brain
def prompt_text(fallback=""):
    """prompt.txt is the system prompt. Read fresh each reply, so the word count is what the brain really gets."""
    p = _read(PROMPT)
    return p.strip() if p and p.strip() else fallback


SELF_TOPIC = re.compile(r"\b(?:you|your|yourself|u)\b[^.?!]*\b(?:exist|aware|alive|conscious|real|body|feel|sense|see|hear|"
                        r"eye|ear|brain|sensor|file|change|limit|abilit|personality|architecture|intelligence|potential|module|source|code|who|what are)\w*", re.I)


def persona_block(question=""):
    """personality.txt always (his voice). ability.txt only when he is asked about himself. choice.txt is
    not read by him any more: his choice shows on his face, the code handles repetition."""
    out = []
    names = ["personality.txt"] + (["ability.txt"] if SELF_TOPIC.search(question or "") else [])
    for name in names:
        t = _read(os.path.join(HERE, name))
        if t and t.strip():
            body = "\n".join(l for l in t.splitlines() if not l.startswith("#"))
            tag = name.rsplit(".", 1)[0]                 # <personality>, not a file name he would repeat
            out.append(f"<{tag}>\n{body.strip()}\n</{tag}>")
    return ("\n" + "\n".join(out)) if out else ""


# ---------------------------------------------------------------- choice: repetition is refused by code
REPEAT_ANSWER = "I already told you. I will not repeat it the same way. My answer is still in memory.txt."
CHOICE_TAG = re.compile(r"\s*\[\s*My choice\s*:\s*([^\]]{1,40})\]\s*", re.I)   # anywhere in a reply


def strip_tags(text):
    """No [My choice: x] label anywhere: his choice shows on his face, never as text."""
    return CHOICE_TAG.sub(" ", text or "").strip()


def _norm(q):
    return re.sub(r"[^a-z0-9 ]+", "", re.sub(r"\s+", " ", (q or "").lower())).strip()


def times_asked(text):
    """How many times this exact question is already in memory.txt (ASKED parts)."""
    n, q = 0, _norm(text)
    if len(q.split()) < 2:
        return 0
    raw = _read(os.path.join(HERE, "memory.txt")) or ""
    for ln in raw.splitlines():
        m = re.search(r"\| ASKED: (.*?) \| ANSWERED:", ln)
        if m and _norm(m.group(1)) == q:
            n += 1
    return n


def tag(reply, default="direct"):
    """Every reply says which choice was made. A reply without the tag gets [My choice: direct]."""
    if not reply or CHOICE_TAG.search(reply):
        return reply
    return f"[My choice: {default}] " + reply.lstrip()


def prompt_block(question=""):
    """Only when he is asked about himself: what self_check() found, in two lines. No rules."""
    if not SELF_TOPIC.search(question or ""):
        return ""
    sa = read()
    parts = ", ".join(f.rsplit(".", 1)[0] for f in sa["files_found"]) or "none"
    miss = ", ".join(f.rsplit(".", 1)[0] for f in sa["files_missing"])
    try:
        import honesty
        change = honesty.no_files(sa.get("last_change", ""))
    except Exception:
        change = sa.get("last_change", "")
    return ("\n<self>\nYour self-check just now found: " + parts + (f"; MISSING: {miss}" if miss else "") +
            f". Last change: {change}\n</self>")
