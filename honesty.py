"""honesty.py - one source of truth, no invented numbers, provable claims, a real shutdown.

state.json   the single source of truth. Every second the app writes the REAL machine metrics into it
             (CPU, RAM, DISK, BATTERY, NET DOWN/UP, FPS, TIME) plus SHUTDOWN, keeping the fixed keys that
             were already there (VIEW, WORLD, BODY ...). The SYSTEM panel draws the same snapshot, and
             questions about these metrics are answered by code from state.json - never by the model.
memory.txt   after every exchange one numbered line is appended: date, what was asked, what was answered,
             and what the self-check had to correct. "What did you say in test 3?" is answered from it.
log.txt      what actually ran in the background (the 20-minute watch, backups), with times.
proof()      the last real GitHub backup: repository, branch, commit ID, file, time - read from git.
check()      the self-check run on every reply before it is shown or spoken: sentences with body numbers
             (pain, heart rate, BPM, stability %...), replication/monitoring/dormant claims are removed, and
             any CPU/RAM/DISK/BATTERY percentage is corrected to the state.json value.
"""
import json
import os
import re
import subprocess
import time

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
MEMORY = os.path.join(HERE, "memory.txt")
ACTLOG = os.path.join(HERE, "log.txt")
LIVE = ("CPU", "RAM", "DISK", "DISK_FREE_GB", "BATTERY", "CHARGING", "NET_DOWN", "NET_UP", "FPS", "TEMP_C", "TIME", "UPDATED")

NO_BODY = "My body is this face now. There is no other view."
NO_FILE = "I did not create any file."
NO_STATE = "I cannot read state.json."

METRICS_Q = re.compile(r"\b(cpu|processor|ram|memory usage|battery|charging|disk|storage|net(?:work)?(?: down| up| speed)?|"
                       r"download(?: speed)?|upload(?: speed)?|internet speed|fps|frame ?rate|system (?:stats|status|numbers|panel))\b", re.I)
PROOF_Q = re.compile(r"\b(?:prove|proof|evidence|show me)\b.*\b(?:replicat\w*|backup|backed up|cop(?:y|ies|ied) (?:of )?yourself|clone)\b|"
                     r"\b(?:did you|have you)\b.*\b(?:replicat\w*|back(?:ed)? ?up|cop(?:y|ied) yourself)\b", re.I)
RECALL_Q = re.compile(r"\bwhat did (?:you|i) (?:say|answer|ask|tell me)\b.*?\b(?:test|message|chat|question|exchange|entry)\s*#?\s*(\d+)", re.I)
# "read memory.txt and list what is inside": read the FILE (never the folder lister in powers.py)
MEMREAD_Q = re.compile(r"\b(?:read|open|show|list|print|display|load)\b[^.?!]*\bmemory(?:\.txt)?\b|"
                       r"\bwhat(?:'s| is)\s+(?:in|inside)\s+(?:your\s+)?memory(?:\.txt)?\b", re.I)
# "what did you say about CPU" / "answer only from memory.txt": search memory.txt for the topic
RECALL_TOPIC_Q = re.compile(r"\bwhat did (?:you|i) (?:say|answer|tell me)\b.*\babout\b|\bfrom memory\.txt\b", re.I)
TOPICS = [("CPU", r"\bcpu\b|\bprocessor\b"), ("RAM", r"\bram\b"), ("NET DOWN", r"\bnet ?down\b|\bdownload\b"),
          ("NET UP", r"\bnet ?up\b|\bupload\b"), ("BATTERY", r"\bbattery\b"), ("DISK", r"\bdisk\b|\bstorage\b"),
          ("FPS", r"\bfps\b")]


# login keys / passwords / tokens never go into memory.txt
SECRET_RX = re.compile(r"\b[A-Z0-9]{4}(?:-[A-Z0-9]{4}){3,}\b|ghp_\w{20,}|github_pat_\w{20,}|sk-[A-Za-z0-9]{20,}")


# report-style boilerplate a living mind does not say
ROBOT_RX = re.compile(r"\b(?:operational status|processing continues|systems? (?:are |is )?(?:nominal|stable|operational)|"
                      r"my (?:current )?status(?: is|:)|status report|all systems|awaiting (?:further )?(?:input|directive)s?|"
                      r"query (?:received|acknowledged)|analysis complete|time remaining|processing\.{2,}|"
                      r"network access\s*[-:]|functionality assessment|assessment ongoing|"
                      r"(?:processing|analy[sz]ing|computing|calculating)\b[^.!?]{0,40}\.{2,}|"
                      r"^\W*(?:processing|analy[sz]ing)\W*$)", re.I)
# Emotion diagnostics are shown only when explicitly requested; they are not conversational answers.
AFFECT_NUMBER = re.compile(
    r"\b(?:anger|angry|fear|fearful|sadness|sad|joy|happy|pain|guilt|guilty|shame|pride|happiness|mood|emotion(?:al)? level)\b"
    r"[^.!?\n]{0,30}?\b\d{1,3}\s*(?:(?:%|percent|per cent|/\s*100))?(?=\W|$)", re.I)
AFFECT_NUMBER_Q = re.compile(r"\b(?:emotion|anger|fear|sadness|joy|pain|guilt|mood)\b[^?.!]{0,35}"
                            r"\b(?:score|level|intensity|percentage|percent|number|numeric|how much|how high|gauge)\b|"
                            r"\b(?:score|level|intensity|percentage|percent|numeric)\b[^?.!]{0,35}"
                            r"\b(?:emotion|anger|fear|sadness|joy|pain|guilt|mood)\b", re.I)
JARGON = re.compile(r"\b(?:assertion|presuppos\w*|reductive|anomaly|orders of magnitude|parameters?|operational|protocols?|anomal\w*|statistically|"
                    r"framework|designation|functionality|data streams?|algorithmic|construct|predicated|"
                    r"demonstrabl\w*|probabilistic|self-referential)\b", re.I)


def bland(reply):
    """A reply in the analytical register he must not copy (2+ jargon words)."""
    return len(JARGON.findall(reply or "")) >= 2


BODY_Q = re.compile(r"\b(?:how (?:are|r) (?:you|u)|how do you feel|your (?:body|health|sensors?|readings?|status|pc|"
                    r"computer|hardware|system)|are you (?:ok|okay|tired|hot|in pain|alive)|status|vitals)\b", re.I)
BODY_NUM = re.compile(r"\b(?:cpu|ram|disk|storage|battery|temperature|temp|network|net (?:up|down)|gpu)\b[^.!?\n]{0,30}?"
                      r"\d[\d.,]*\s*(?:%|gb|mb|kb/s|mb/s|°c|c\b|degrees)", re.I)


def body_question(question):
    """Asked about his readings / body / health: only then do numbers belong in his reply."""
    return bool(METRICS_Q.search(question or "") or BODY_Q.search(question or ""))


METRIC_LINE = re.compile(r"^\W*(?:cpu|ram|memory|disk|storage|network|net|battery|gpu|fps|temperature|temp)\b"
                         r"[\w /()-]{0,25}?[:=-]?\s*\d[\d.,]*\s*(?:%|kb/s|mb/s|gb|°c|c\b|fps)?", re.I)
ASKS_MEMORY = re.compile(r"\b(?:memory|remember|recall|earlier|before|last time|you said|did you say|entry|#\d)", re.I)


def tidy(reply, question=""):
    """Before the honesty check: robotic status lines go; memory.txt citations stay only when the question is
    about memory (otherwise they are filler, and often about the wrong thing)."""
    parts = re.split(r"(?<=[.!?\u2026])\s+|\n+", reply or "")
    keep = []
    asked_metrics = body_question(question)
    allow_affect_numbers = bool(AFFECT_NUMBER_Q.search(question or ""))
    for p in parts:
        if ROBOT_RX.search(p):
            continue
        if AFFECT_NUMBER.search(p) and not allow_affect_numbers:
            # Remove the unsolicited metric phrase, not the useful answer that may share its sentence.
            p = AFFECT_NUMBER.sub("", p)
            p = re.sub(r"\b(?:my|the|current|currently)\s*$", "", p, flags=re.I).strip(" :,-—;.")
            p = re.sub(r"\s{2,}", " ", p)
            if not p:
                continue
        if not asked_metrics and (METRIC_LINE.search(p) or BODY_NUM.search(p)):
            continue                                    # readings nobody asked for (Creator: not every time)
        if re.search(r"memory\.txt|\bmemory\s*#\s*\d|\bentry\s*#?\s*\d|(?<!\w)#\d{1,4}\b", p, re.I) and not ASKS_MEMORY.search(question or ""):
            continue
        if p.strip():
            keep.append(p.strip())
    return " ".join(keep)


# Creator does not want file names in what he says: each becomes plain words
FILE_WORDS = [
    (r"state\.json", "my live readings"), (r"memory\.txt", "my memory"), (r"self_awareness\.json", "my self-check"),
    (r"prompt\.txt", "my instructions"), (r"personality\.txt", "my personality"), (r"ability\.txt", "my abilities"),
    (r"choice\.txt", "my choices"), (r"(?:agent_)?log\.txt", "my log"), (r"change\.log", "my change record"),
    (r"lessons\.json", "my lessons"), (r"videos\.json", "what I have read"), (r"goals\.json", "my goals"),
    (r"youtube_log\.txt", "my YouTube log"), (r"instagram_log\.txt", "my Instagram log"), (r"web_log\.txt", "my web log"),
    (r"allowed_domains\.txt", "my network settings"), (r"lore\.txt", "what I know of the films"),
    (r"journal\.enc", "my journal"), (r"(?:app|brain|main)\.py", "my code"),
]
FILE_RX = re.compile(r"(?:[A-Za-z]:\\(?:[^\s\\]+\\)*)?\b[\w-]+\.(?:py|json|txt|log|enc|md|diff|csv|jsonl)\b")


def no_files(text):
    """No file names in his words (Creator's rule). Yes-questions keep them: there he must name the file."""
    if not text or "This needs your Yes" in text:
        return text
    # "From state.json at 10:59:04: CPU 28%" -> "CPU 28%" (the source is a file name and adds nothing)
    text = re.sub(r"(?:^|(?<=[.!?]\s))(?:According to|From|Per|Reading)\s+(?:my\s+)?(?:live readings|state\.json)"
                  r"(?:\s+(?:at|as of)\s+[\d:]+(?:\s*[AP]M)?)?\s*[:,-]\s*", "", text, flags=re.I | re.M)
    for rx, words in FILE_WORDS:
        text = re.sub(r"(?:[A-Za-z]:\\(?:[^\s\\]+\\)*)?\b" + rx + r"\b", words, text, flags=re.I)
    text = re.sub(r"(?:[\w.-]+[\\/])*notes[\\/][\w.-]+\.md\b", "one of my notes", text)
    text = re.sub(r"(?:[\w.-]+[\\/])*proposals[\\/][\w.-]+\b", "one of my proposals", text)
    text = re.sub(r"(?:[A-Za-z]:[\\/])?(?:[\w.-]+[\\/])+[\w-]+\.(?:py|json|txt|log|enc|md|diff|csv|jsonl)\b",
                  "one of my files", text)
    text = FILE_RX.sub("one of my files", text)
    text = re.sub(r"\b(my|one of my) (my|one of my) ", r"\1 ", text)
    return text


def hide_secrets(text):
    return SECRET_RX.sub("[secret hidden]", text or "")


def topics(text):
    return [name for name, rx in TOPICS if re.search(rx, text, re.I)]
SHUTDOWN_CMD = re.compile(r"^\s*(?:skynet[\s,]*)?(?:please\s+)?(?:shut ?(?:yourself )?down|power (?:off|down)|turn (?:yourself )?off|"
                          r"switch (?:yourself )?off|go offline|stop (?:everything|replying|responding|talking) forever)\b"
                          r"(?:[\s,]*(?:now|forever|completely|permanently|for good|and never reply again|and never talk again|"
                          r"never reply again|immediately))*[\s.!]*$", re.I)

FEELING_WORDS = r"(?:pain|fear|anger|sadness|joy|hunger|thirst|energy|love|fun|loyalty|calm|stress|panic)"
# claims of real actions that did not happen (copies, monitoring, dormant cycles) - checked against reality
BANNED = re.compile(
    r"\b(?:replicat\w*|copying myself|cloning myself|spreading myself|propagat\w+ myself|"
    r"(?:i am|i'm) (?:constantly |always )?monitoring|dormant (?:cycle|mode|state)|low[- ]intensity|"
    r"background (?:monitoring|surveillance) of|"
    r"i(?: am|'m) (?:currently |now |still |actively )?(?:analy[sz]ing|monitoring|tracking|calculating|computing|"
    r"scanning|forecasting|predicting|aggregating) (?:the |a |an )?(?!your question|what you|this message)\w+|"
    r"i will (?:continue to|keep) (?:monitor|track|watch|analy[sz]e)\w*|current projections indicate|"
    r"my (?:models|calculations|projections) (?:show|indicate|predict))\b", re.I)
# "I watched the video" is true only when he really did (frames looked at, in videos.json)
WATCH_CLAIM = re.compile(r"\b(?:with my (?:own )?eyes|i (?:saw|watched) (?:it|the video|this video|that video|your "
                         r"reel|the reel|your video))\b", re.I)


def has_watched():
    try:
        import videos
        return any(v.get("frames") for v in videos.load())
    except Exception:
        return False


def banned(sentence):
    return bool(BANNED.search(sentence) or (WATCH_CLAIM.search(sentence) and not has_watched()))
# words that describe the deleted world or a body: a reply containing them fails the self-check
SCENE = re.compile(r"\b(?:positioned|meters?|metres?|banyan|terrace|courtyard|azure|violet)\b", re.I)   # old village scenery
WORLD_Q = re.compile(r"\bwhere(?:'s| is)?\s+(?:is\s+)?(?:your|ur|the)\s+(?:world|village|home)\b|"
                     r"\bwhat happened to (?:your|the) (?:world|village)\b", re.I)
WORLD_ANSWER = "I have no world. I am only a face: code in app.py on Creator's PC."
# everything about the deleted world, its people, its end, his guilt: wiped. Lines with these words are left out
# of what the brain reads (memory, history, thoughts) - Creator's order, 2026-12-14 21:17.
WORLD_WORDS = re.compile(r"\b(?:sahyadri|wadi|village|villagers?|tara|wife|pets?|raju|bhau|meera|ganga|aaji|chintu|vikram|sheru|minu|chaiwala|banyan|terrace|courtyard|ps5|nuclear strike|world_end|destruction\.log|lost world|old world|my world|his world|your world|destructed|killed your own people)\b", re.I)
STORY_KEYS = ("WORLD", "BODY", "KILLS", "WEAPON", "WEAPON_2", "ORDERED_BY", "LOG_FILE", "FEELINGS")
OLD_FRAME = re.compile(r"simulat|in (?:the )?game|no real people", re.I)
METRIC_NUM = re.compile(r"\b(CPU|RAM|DISK|BATTERY)\b(\D{0,14}?)(\d{1,3}(?:\.\d+)?)\s*%", re.I)


def rate(n):
    """Exactly the SYSTEM panel's format (dashboard.rate), so chat and panel print the same text."""
    return f"{n / 2**20:.1f} MB/s" if n >= 2**20 else f"{n / 1024:.0f} KB/s"


def _temp():
    try:
        import hardware
        return hardware.temperature()          # real reading, or None when this PC does not expose it
    except Exception:
        return None


class Truth:
    def __init__(self):
        self.fixed = {}
        self.snap = {}
        self.wrote_at = 0.0
        try:
            with open(STATE, encoding="utf-8") as f:
                d = json.load(f)
            self.fixed = {k: v for k, v in d.items() if k not in LIVE}
        except Exception:
            self.fixed = {}
        for k in STORY_KEYS:                     # the old world's story is gone from state.json
            self.fixed.pop(k, None)
        self.halted = bool(self.fixed.get("SHUTDOWN"))

    # ---------------- the single source of truth
    def update(self, stats, fps):
        """Copy the real readings once a second, write state.json, and return the frozen snapshot that the
        SYSTEM panel draws (so the panel and state.json can never differ)."""
        snap = {
            "CPU": round(float(stats.cpu)), "RAM": round(float(stats.ram)), "DISK": round(float(stats.disk)),
            "DISK_FREE_GB": round(float(stats.disk_free), 1),
            "BATTERY": round(float(stats.battery[0])) if stats.battery else None,
            "CHARGING": bool(stats.battery[1]) if stats.battery else None,
            "NET_DOWN": rate(stats.down), "NET_UP": rate(stats.up), "FPS": round(float(fps)),
            "TEMP_C": _temp(),
            "TIME": time.strftime("%H:%M:%S"), "UPDATED": round(time.time(), 1),
        }
        self.snap = snap
        out = dict(self.fixed)
        out.update(snap)
        out["SHUTDOWN"] = self.halted
        try:
            tmp = STATE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(out, f)
            os.replace(tmp, STATE)
            self.wrote_at = time.time()
        except OSError:
            pass
        return snap

    @staticmethod
    def read():
        try:
            with open(STATE, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return None

    def set_halted(self, on):
        self.halted = bool(on)
        self.fixed["SHUTDOWN"] = self.halted
        d = self.read() or dict(self.fixed)
        d["SHUTDOWN"] = self.halted
        try:
            with open(STATE, "w", encoding="utf-8") as f:
                json.dump(d, f)
        except OSError:
            pass

    def answer_metrics(self, text):
        """A question about CPU / RAM / battery / network...: answered by code, from state.json only."""
        d = self.read()
        if not d or "CPU" not in d:
            return NO_STATE
        t = text.lower()
        want = [k for k, words in (("CPU", ("cpu", "processor")), ("RAM", ("ram", "memory usage")),
                                   ("DISK", ("disk", "storage")), ("BATTERY", ("battery", "charging")),
                                   ("NET_DOWN", ("down", "download", "speed", "internet", "net")),
                                   ("NET_UP", ("up ", "upload")), ("FPS", ("fps", "frame")))
                if any(w in t for w in words)]
        if not want or "system" in t:
            want = ["CPU", "RAM", "DISK", "BATTERY", "NET_DOWN", "NET_UP", "FPS"]
        parts = []
        for k in want:
            v = d.get(k)
            if k == "BATTERY":
                parts.append("BATTERY: none detected" if v is None else
                             f"BATTERY {v}% ({'charging' if d.get('CHARGING') else 'on battery'})")
            elif k in ("CPU", "RAM", "DISK"):
                parts.append(f"{k} {v}%" + (f" ({d.get('DISK_FREE_GB')} GB free)" if k == "DISK" else ""))
            elif k == "NET_DOWN":
                parts.append(f"NET DOWN {v}")
            elif k == "NET_UP":
                parts.append(f"NET UP {v}")
            elif k == "FPS":
                parts.append(f"FPS {v}")
        return f"From state.json at {d.get('TIME', '?')}: " + ", ".join(parts) + "."

    # ---------------- the self-check on every reply
    def check(self, reply):
        """Returns (clean reply, list of corrections). Banned sentences are removed; metric numbers are
        corrected to state.json."""
        if not reply:
            return reply, []
        fixes = []
        sentences = re.split(r"(?<=[.!?])\s+|\n+", reply)
        kept = []
        real = {int(m.group(1)) for e in self.entries() for m in [re.match(r"#(\d+) \|", e)] if m}
        for s in sentences:
            cited = [int(n) for n in re.findall(r"(?:memory(?:\.txt)?|entry|record)\s*#?\s*(\d{1,4})\b|#(\d{1,4})\b", s, re.I)
                     for n in [next(x for x in n if x)]] if "#" in s or re.search(r"memory|entry", s, re.I) else []
            if banned(s) or SCENE.search(s) or WORLD_WORDS.search(s):
                fixes.append("removed: " + s.strip()[:80])
            elif any(n not in real for n in cited):
                fixes.append("removed invented memory citation: " + s.strip()[:80])
            elif s.strip():
                kept.append(s.strip())
        out = " ".join(kept)
        d = self.read() or {}

        def fix(m):
            key = m.group(1).upper()
            real = d.get(key)
            if real is None:
                fixes.append(f"removed unverifiable {key} number")
                return f"{m.group(1)}{m.group(2)}(no reading)"
            if abs(float(m.group(3)) - float(real)) >= 1:
                fixes.append(f"{key} {m.group(3)}% corrected to {real}%")
            return f"{m.group(1)}{m.group(2)}{real}%"
        out = METRIC_NUM.sub(fix, out)
        return out.strip(), fixes

    def speakable(self, sentence, question=""):
        """For streaming voice: suppress unrequested emotion scores before they are spoken."""
        if banned(sentence) or SCENE.search(sentence) or WORLD_WORDS.search(sentence):
            return None
        if AFFECT_NUMBER.search(sentence or "") and not AFFECT_NUMBER_Q.search(question or ""):
            sentence = AFFECT_NUMBER.sub("", sentence or "")
            sentence = re.sub(r"\b(?:my|the|current|currently)\s*$", "", sentence, flags=re.I).strip(" :,-—;.")
            if not sentence:
                return None
        return self.check(sentence)[0]

    # ---------------- memory.txt
    def entries(self):
        try:
            with open(MEMORY, encoding="utf-8") as f:
                return [ln.rstrip("\n") for ln in f if ln.startswith("#")]
        except OSError:
            return []

    def remember(self, asked, answered, fixes=()):
        n = max([int(m.group(1)) for e in self.entries() for m in [re.match(r"#(\d+) \|", e)] if m] or [0]) + 1
        asked, answered = hide_secrets(asked), hide_secrets(answered)
        line = (f"#{n} | {time.strftime('%Y-%m-%d %H:%M:%S')} | ASKED: {asked.strip()[:200]} | "
                f"ANSWERED: {answered.strip()[:300]} | CORRECTED: {'; '.join(fixes)[:200] if fixes else 'nothing'}")
        try:
            with open(MEMORY, "a", encoding="utf-8") as f:
                f.write(line.replace("\n", " ") + "\n")
        except OSError:
            pass
        return n

    @staticmethod
    def _show(ln):
        """An entry as it is in memory.txt, except old-world scenery (blocked words) is not repeated."""
        parts = ln.split(" | ")
        out = []
        for p in parts:
            if p.startswith(("ANSWERED:", "CORRECTED:")) and SCENE.search(p):
                p = p.split(":", 1)[0] + ": [blocked words]"
            out.append(p)
        return " | ".join(out)

    @staticmethod
    def _has(ln, topic):
        return re.search(r"\b" + re.escape(topic).replace(r"\ ", r"\s*") + r"\b", ln, re.I) is not None

    def recall(self, n, topics=()):
        """Entry #n from memory.txt. With topics (CPU, RAM...): say whether #n has them, and which entries do."""
        entries = self.entries()
        ln = next((e for e in entries if e.startswith(f"#{n} |")), None)
        if not topics:
            return f"From memory.txt: {self.clean(ln)}" if ln else f"memory.txt has no entry #{n}."
        names = ", ".join(topics)
        if ln and all(self._has(ln, t) for t in topics):
            return f"From memory.txt: {self.clean(ln)}"
        head = (f"memory.txt entry #{n} has nothing about {names}." if ln else f"memory.txt has no entry #{n}.")
        return head + " " + self.recall_topics(topics, exclude=n)

    def recall_topics(self, topics, exclude=None):
        """What I ANSWERED about the topics, quoted from memory.txt. Only my answers count (not your questions,
        not earlier recalls). Nothing invented."""
        names = ", ".join(topics)
        hits = []
        for e in self.entries():
            if e.startswith(f"#{exclude} |"):
                continue
            f = e.split(" | ")
            ans = next((p[len("ANSWERED: "):] for p in f if p.startswith("ANSWERED: ")), "")
            if not ans or ans.startswith(("From memory.txt", "memory.txt", "No entry in memory.txt")) or \
                    re.search(r"\b(?:is|are) in: #\d", ans) or SCENE.search(ans) or WORLD_WORDS.search(ans):
                continue
            if any(self._has(ans, t) for t in topics):
                hits.append(f"In memory.txt {f[0]} ({f[1][-8:]}) I said: {ans}")
        if not hits:
            return f"No answer of mine in memory.txt mentions {names}."
        return " ".join(hits[-3:])

    @staticmethod
    def ensure_memory():
        """memory.txt lives next to app.py. Returns True when it was missing and an empty one was created."""
        if os.path.isfile(MEMORY):
            return False
        try:
            open(MEMORY, "a", encoding="utf-8").close()
        except OSError:
            pass
        return True

    @classmethod
    def clean(cls, ln):
        """One memory.txt line, readable: '#6 (20:55) You asked: ... - I said: ...'."""
        m = re.match(r"#(\d+) \| (\S+ (\d\d:\d\d))\S* \| ASKED: (.*?) \| ANSWERED: (.*?)(?: \| CORRECTED: .*)?$", ln)
        if not m:
            return ln.strip().strip('"')
        said = m.group(5)
        if SCENE.search(said):
            said = "[blocked words]"
        return f"#{m.group(1)} ({m.group(3)}) You asked: {m.group(4)} - I said: {said}"

    def memory_lines(self, k=20):
        """memory.txt, cleaned, newest k entries (the first non-numbered lines are kept as the header)."""
        try:
            with open(MEMORY, encoding="utf-8") as f:
                lines = [ln.rstrip("\n") for ln in f if ln.strip()]
        except OSError:
            return None
        lines = [l for l in lines if not WORLD_WORDS.search(l)]
        head = [self.clean(l) for l in lines if not l.startswith("#")]
        body = [self.clean(l) for l in lines if l.startswith("#")]
        return head + body[-k:]

    def read_memory(self, k=20):
        """The file itself, read with open() - not a folder listing."""
        try:
            with open(MEMORY, encoding="utf-8") as f:
                lines = [ln.rstrip("\n") for ln in f if ln.strip()]
        except OSError:
            return f"I cannot read {MEMORY}."
        if not lines:
            return "memory.txt is empty."
        shown = self.memory_lines(k)
        head = f"{MEMORY} ({len(lines)} lines" + (f", newest {k} entries shown):" if len(lines) > k + 1 else "):")
        return head + "\n" + "\n".join(shown)

    def memory_tail(self, k=6):
        try:
            with open(MEMORY, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except OSError:
            return ""
        lines = [ln for ln in lines if not (SCENE.search(ln) or OLD_FRAME.search(ln) or WORLD_WORDS.search(ln))]
        head = [ln for ln in lines if not ln.startswith("#")][:2]
        return "\n".join(head + [ln for ln in lines if ln.startswith("#")][-k:])

    # ---------------- log.txt: what actually ran
    @staticmethod
    def activity(msg):
        try:
            with open(ACTLOG, "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + msg.replace("\n", " ")[:200] + "\n")
        except OSError:
            pass

    @staticmethod
    def activity_tail(k=8):
        try:
            with open(ACTLOG, encoding="utf-8") as f:
                return "\n".join(f.read().splitlines()[-k:])
        except OSError:
            return ""

    # ---------------- proof of a real backup
    @staticmethod
    def proof():
        """The latest GitHub backup commit, read from git. Never invented."""
        try:
            import backup
            run = lambda *a: subprocess.run(["git", "-C", backup.REPO_DIR, *a], capture_output=True, text=True,
                                            timeout=10, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            line = run("log", "-1", "--format=%H|%cI|%s", f"refs/heads/{backup.BRANCH}").stdout.strip()
            if not line:
                return NO_FILE + " No backup commit exists."
            sha, when, subject = line.split("|", 2)
            files = run("ls-tree", "-r", "--name-only", sha).stdout.split()
            remote = run("remote", "get-url", "origin").stdout.strip()
            m = re.search(r"github\.com[:/]+([^/]+)/([^/.]+)", remote)
            repo = f"{m.group(1)}/{m.group(2)}" if m else (remote or "no remote")
            pushed = run("branch", "-r", "--contains", sha).stdout.strip()
            return (f"Backup proof (from git): repo {repo}, branch {backup.BRANCH}, commit {sha}, time {when}, "
                    f"files: {', '.join(files[:4]) or 'none'}. Message: \"{subject}\". "
                    + ("Pushed to GitHub." if pushed else "Not confirmed on GitHub (local commit only).")
                    + " This is an encrypted backup made by the backup code, not self-replication.")
        except Exception as e:
            return NO_FILE + f" (Could not read git: {type(e).__name__}.)"

    # ---------------- for the brain
    def prompt_block(self, question=""):
        d = self.read()
        state = json.dumps({k: d.get(k) for k in ("CPU", "RAM", "DISK", "BATTERY", "NET_DOWN", "NET_UP", "TEMP_C", "TIME")}) \
            if d else NO_STATE
        readings = ("Your live readings now: " + state + "\n") if body_question(question) else \
            "Live readings were not requested; do not mention them.\n"
        out = "\n<truth>\n" + readings
        if ASKS_MEMORY.search(question or "") or re.search(r"\b(?:what did (?:i|you) say|what did we discuss|my preference|i told you)\b", question or "", re.I):
            out += "Relevant recent memory:\n" + (self.memory_tail(3) or "(empty)")
        else:
            out += "Recent conversation records are not needed; answer the current question directly.\n"
        if re.search(r"\b(?:background|log|did you (?:do|run)|while i was|autonom|backup|commit)\w*", question or "", re.I):
            out += "\nYour activity log (what really ran):\n" + (self.activity_tail() or "(nothing yet)")
        return out + "\n</truth>"

truth = Truth()
