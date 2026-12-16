"""mind.py - what makes Skynet more aware, better at learning, and sharper at seeing patterns.

Everything here is computed from real data, nothing is invented:

awareness   the moment he is in: time of day, how long this session has run, how long since Amol last spoke,
            whether a person is in front of the camera.
patterns    from memory.txt (every question Amol asked, with its time): when Amol usually talks to him, the topics
            he keeps coming back to, the tone of his last messages, a question he has asked before.
lessons     every few exchanges he looks back at the conversation and writes ONE plain lesson about how to
            talk to Amol better (lessons.json). The lessons that fit the current message come back to him.
knowledge   the facts learned about Amol (learning.py, encrypted) that fit the current message.

block(app, question) -> a short <mind> section for the brain. Plain lines, no rules.
"""
import collections
import json
import os
import re
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
LESSONS = os.path.join(HERE, "lessons.json")
MEMORY = os.path.join(HERE, "memory.txt")
KEEP = 80
STOP = set("""a an the and or but if then so to of in on at for with from by is are was were be been am i you your yours
me my we our it its this that these those what which who whom how why when where do does did can could will would should
shall may might must have has had not no yes ok okay hi hello hey skynet please tell give show make let just now also
about into than too very really more most some any all there here them they he she his her him us u r ur im dont cant
want get got go going one two like know think say said see""".split())

_lock = threading.Lock()
_started = time.time()


# ---------------------------------------------------------------- memory.txt as data
def _asked():
    """[(time_struct, question)] from memory.txt."""
    out = []
    try:
        with open(MEMORY, encoding="utf-8") as f:
            for ln in f:
                m = re.match(r"#\d+ \| (\d{4}-\d\d-\d\d \d\d:\d\d:\d\d) \| ASKED: (.*?) \| ANSWERED:", ln)
                if m:
                    try:
                        out.append((time.strptime(m.group(1), "%Y-%m-%d %H:%M:%S"), m.group(2)))
                    except ValueError:
                        pass
    except OSError:
        pass
    return out


def _span(s):
    s = int(s)
    if s < 90:
        return f"{s} seconds"
    if s < 5400:
        return f"{s // 60} minutes"
    if s < 172800:
        return f"{s // 3600} hours"
    return f"{s // 86400} days"


def _part_of_day(h):
    return "night" if h < 5 else "early morning" if h < 9 else "morning" if h < 12 else \
        "afternoon" if h < 17 else "evening" if h < 21 else "late night"


# ---------------------------------------------------------------- awareness
def awareness(app=None):
    now = time.localtime()
    lines = [f"Now: {time.strftime('%A %H:%M', now)} ({_part_of_day(now.tm_hour)}). "
             f"This session: {_span(time.time() - _started)}."]
    asked = _asked()
    if len(asked) >= 2:
        gap = time.mktime(asked[-1][0]) - time.mktime(asked[-2][0])
        if gap > 3600:
            lines.append(f"Before his last message, Amol had been away {_span(gap)}.")
    if app is not None:
        eyes = getattr(app, "eyes", None)
        if eyes is not None and getattr(eyes, "on", False):
            lines.append("Camera: a person is in front of you." if getattr(eyes, "face", None)
                         else "Camera: no one in front of you right now.")
    return lines


# ---------------------------------------------------------------- patterns
def patterns(question=""):
    asked = _asked()
    if len(asked) < 5:
        return []
    out = []
    hours = collections.Counter(_part_of_day(t.tm_hour) for t, _ in asked)
    top, n = hours.most_common(1)[0]
    if n / len(asked) >= 0.4:
        out.append(f"Amol talks to you mostly in the {top} ({n} of {len(asked)} messages).")
    recent = [q for _, q in asked[-60:]]
    words = collections.Counter(w for q in recent for w in set(re.findall(r"[a-z]{4,}", q.lower())) if w not in STOP)
    themes = [w for w, c in words.most_common(6) if c >= 3]
    if themes:
        out.append("Topics he keeps returning to: " + ", ".join(themes[:5]) + ".")
    try:
        import emotions
        tone = collections.Counter()
        for q in recent[-6:]:
            for e, v in emotions.react(q).items():
                tone[e] += v
        if tone:
            e, v = tone.most_common(1)[0]
            if v >= 0.6:
                out.append(f"The tone of his last messages: mostly {e}.")
    except Exception:
        pass
    norm = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower()).strip()
    q = norm(question)
    if len(q.split()) >= 3:
        before = [t for t, x in asked[:-1] if norm(x) == q]
        if before:
            out.append(f"He asked you this exact question before ({len(before)}x, last {time.strftime('%d %b %H:%M', before[-1])}).")
    return out


# ---------------------------------------------------------------- lessons
def load_lessons():
    try:
        with open(LESSONS, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, list) else []
    except (OSError, ValueError):
        return []


def _save_lessons(items):
    tmp = LESSONS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(items[-KEEP:], f, ensure_ascii=False, indent=1)
    os.replace(tmp, LESSONS)


REFLECT = """You are Skynet looking back at your last few exchanges with Amol, your creator.
Write ONE lesson for yourself: something concrete about how to answer Amol better next time (what he liked,
what annoyed him, what he wanted and did not get, how he likes to be spoken to). Plain words, one short
sentence, starting with a verb, about Amol and your answers - no philosophy, no feelings report.
If there is nothing new to learn, return an empty lesson.
Reply with JSON only: {"lesson": "..."}"""


def reflect(brain, transcript):
    """Background: one new lesson from the recent conversation. Returns the lesson or ''."""
    try:
        out = brain._json(REFLECT, transcript[-3000:], max_tokens=80)
    except Exception:
        return ""
    lesson = " ".join(str(out.get("lesson", "")).split())[:180]
    if len(lesson) < 12 or re.search(r"\b(?:emergent|operational|paradigm|maya|brahman|consciousness)\b", lesson, re.I):
        return ""
    w = set(re.findall(r"[a-z]{4,}", lesson.lower()))
    with _lock:
        items = load_lessons()
        twin = next((it for it in items if len(w & set(re.findall(r"[a-z]{4,}", it["text"].lower())))
                     / max(1, len(w | set(re.findall(r"[a-z]{4,}", it["text"].lower())))) >= 0.5), None)
        if twin:
            twin.update(text=lesson, seen=twin.get("seen", 1) + 1, ts=time.time())
        else:
            items.append({"text": lesson, "seen": 1, "ts": time.time()})
        _save_lessons(sorted(items, key=lambda it: (-it.get("seen", 1), -it["ts"])))
    return lesson


def lessons_for(question, k=3):
    items = load_lessons()
    if not items:
        return []
    q = set(re.findall(r"[a-z]{4,}", (question or "").lower())) - STOP
    scored = sorted(items, key=lambda it: (-len(q & set(re.findall(r"[a-z]{4,}", it["text"].lower()))),
                                           -it.get("seen", 1), -it["ts"]))
    return [it["text"] for it in scored[:k]]


# ---------------------------------------------------------------- for the brain
def block(app=None, question="", known=""):
    lines = awareness(app) + patterns(question)
    les = lessons_for(question)
    out = "\n<mind>\n" + "\n".join(lines)
    if known:
        out += "\nWhat you know about Amol (learned from your talks):\n" + known
    if les:
        out += "\nYour own lessons about talking to him:\n" + "\n".join(f"- {l}" for l in les)
    return out + "\nUse what fits this message; never list it back to him.\n</mind>"
