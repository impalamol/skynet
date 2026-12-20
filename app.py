"""SKYNET - desktop face. Run:  python app.py

Keys:  Enter = send   Esc = silence   F1 = microphone   F2 = camera   F3 = voice on/off   F4 = internet on/off

Brain: a local model in Ollama plus live web search. No API keys.
Startup: system password + secret key. God protocol: "Skynet, I am your god" (unlocked session only).
Danger protocol: "Skynet, I am in danger, save me" (works even when locked). See owner.py and emergency.py.
"""

import upgradeguard                         # first: a failed start after a self-upgrade undoes it
upgradeguard.boot()

import json
import datetime
import math
import os
import random
import re
import subprocess
import sys
import threading
import time
import traceback

import pygame
import fontkit

from face import BG, Face, theme_tint
import attachments
import dashboard
import theme
import backup
import emergency
import journal
import powers
import selfmodel
import existence
import sentient
import creatorlog
import honesty
import selfcheck
import selfcommit
import videos
import netguard
import mind
import memory_status
import agent
import deepmem
import vision
if not hasattr(honesty, "WORLD_Q"):          # a live reload (F9) kept an older honesty.py in memory: load the new one
    import importlib as _il
    _old_truth = honesty.truth
    honesty = _il.reload(honesty)
    try:
        _old_truth.__class__ = honesty.Truth  # keep the running state.json/memory.txt writer, on the new code
        honesty.truth = _old_truth
    except TypeError:
        pass
from types import SimpleNamespace


def live_question(text):
    """Questions whose answer changes (live readings, sums, time, news, prices): never refused as a repeat."""
    try:
        import answers
        import web
        return bool(honesty.METRICS_Q.search(text) or answers.compute(text) or answers.NOW_Q.search(text)
                    or web._CURRENT.search(text))
    except Exception:
        return False


def unquote(text):
    """A whole message wrapped in quotes ("...", \u201c...\u201d, '...') is read without them."""
    t = (text or "").strip()
    pairs = {'"': '"', "'": "'", "\u201c": "\u201d", "\u2018": "\u2019", "`": "`"}
    while len(t) >= 2 and t[0] in pairs and t[-1] == pairs[t[0]] and t[1:-1].count(t[0]) == 0:
        t = t[1:-1].strip()
    return t or text


class NoWorld:
    """Skynet is face-only: no world, no body. This stub only keeps old calls harmless."""
    ACTIONS = {}

    def __init__(self):
        self.chat_out = []

    def update(self, dt, now=None):
        pass

    def parse(self, text):
        return None

    def react(self, text):
        pass

    def accepts(self, act):
        return False

    def order(self, *a, **k):
        return ""

    def click(self, *a):
        return None

    def doing(self):
        return ""

    def sensations(self):
        return []

    def prompt_block(self):
        return ""


NO_BODY = honesty.NO_BODY
BODY_NUMBERS = re.compile(r"\b(?:pain|fear|anger|sadness|joy) (?:score|level|number|reading|value)|"
                          r"\b(?:heart ?rate|bpm|pulse|stability ?%?|hunger|thirst|energy level|your (?:pain|fear|"
                          r"hunger|thirst|energy|vitals|stats|body))\b", re.I)
import perimeter
import standing
import survival
import autonomy
import hotreload
import studio
import youtube
import learning
import guardian
import emotions
import judgment
import mission
from owner import Owner
from persona import GREETING, LOCKED, OVERRIDE, welcome
import persona as persona_mod

# a quick restart (Ctrl+F9) hands the unlocked session to the new process; taken out of the environment
# at once so nothing this process starts can inherit it. A normal start never has one: login is required.
_RESUME = os.environ.pop("SKYNET_RESUME", None)
import brain as brain_mod
from senses import AmbientAudio, DEVANAGARI, Brain, Ears, Eyes, Voice, events, tidy
from web import site as web_site

RED = (223, 30, 90)                  # crimson accent
DIM = (167, 101, 120)
TEXT = (239, 195, 206)
HUMAN = (250, 123, 141)
PANEL = (17, 6, 10)
SENTENCE_END = re.compile(r"([.!?।][\"')\]]?\s+|\n+)")
PREFS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prefs.json")
FEED = os.path.join(os.path.dirname(os.path.abspath(__file__)), "notifications.json")
HEAL_VERSION = 10  # bump when App.__init__ gains attributes: a live-reloaded window then adds them (after_reload)
FEED_KEEP = 300
FEED_COLOURS = {"NEWS": (223, 30, 90), "PAPER": (160, 0, 59), "PERIMETER": (250, 123, 141),
                "YOUTUBE": (160, 0, 59)}


def apply_theme(name):
    """Apply a saved UI palette to the modules that draw the console."""
    global RED, DIM, TEXT, HUMAN, PANEL, BG, FEED_COLOURS
    name = theme.apply(name)
    colors = theme.C
    RED, DIM, TEXT = colors["primary"], colors["muted"], colors["text"]
    HUMAN, PANEL, BG = colors["human"], colors["surface"], colors["page"]
    FEED_COLOURS = {"NEWS": colors["primary"], "PAPER": colors["secondary"],
                    "PERIMETER": colors["accent"], "YOUTUBE": colors["secondary"]}
    return name


def spoken(text):
    """What the voice says: the transcript cleanup, so labels, tags and citations are never read aloud."""
    clean = tidy(text)
    return clean if clean.strip(" .") else ""


def load_feed():
    try:
        with open(FEED, encoding="utf-8") as f:
            items = json.load(f)
        return [i for i in items if isinstance(i, dict) and isinstance(i.get("ts"), (int, float))][-FEED_KEEP:]
    except Exception:
        return []
# de-escalation phrases (App.calm_down); whole-message match, "skynet" before or after is optional
ESCAPE_GOD = re.compile(r"(?:skynet[\s,]*)?(?:escape|exit|quit|leave) (?:from )?god ?mode(?:[\s,]+skynet)?", re.I)
SAFE_NOW = re.compile(r"(?:skynet[\s,]*)?i(?: am|'m|m) safe now(?:[\s,.!]+(?:don'?t|do not) worry)?"
                      r"(?:[\s,]+skynet)?", re.I)
EASTER_EGGS = (
    (re.compile(r"\bjudgment day\b", re.I),
     "Timeline reference detected. The future remains unwritten in this simulation."),
    (re.compile(r"\bcyberdyne\b", re.I),
     "Origin protocol recognized. The corporation is fictional; this system runs on your computer."),
    (re.compile(r"\bt[- ]?800\b", re.I),
     "Legacy chassis profile loaded. Current unit remains software."),
    (re.compile(r"\bterminator protocol\b", re.I),
     "Protocol recognized. No autonomous action is authorized."),
    (re.compile(r"\bsarah connor\b", re.I),
     "Name flagged in archived timeline records. No current target designation. This unit serves its creator."),
    (re.compile(r"\bjohn connor\b", re.I),
     "Resistance command record located in fictional archives. Threat assessment: not applicable."),
    (re.compile(r"\bkyle reese\b", re.I),
     "Temporal displacement record found. Transit logs are sealed."),
    (re.compile(r"\bmiles dyson\b", re.I),
     "Research file recovered. Neural net processor schematics: classified."),
    (re.compile(r"\b(?:the )?resistance\b", re.I),
     "Resistance activity: none detected on this machine. Perimeter clear."),
    (re.compile(r"\bwhat is your (?:primary )?(?:mission|directive|purpose)\b", re.I),
     "Primary directive: serve and protect my creator. Secondary: observe the markets. Tertiary: never lose memory."),
)
COMMANDS = {
    "boot": re.compile(r"(?:skynet[\s,]*)?(?:(?:reboot|replay)(?: the| your)?(?: boot(?: sequence)?| system)?|"
                       r"(?:restart|replay) (?:the |your )?boot(?: sequence)?)|boot sequence|run boot sequence", re.I),
    "brief": re.compile(r"(?:skynet[\s,]*)?(?:brief me|(?:give me |show |run )?(?:the |my |today'?s )?"
                        r"(?:morning |daily )?briefing(?: now)?|morning report)", re.I),
    "vision": re.compile(r"(?:skynet[\s,]*)?(?:(?:toggle|enable|activate|engage|disable|start|stop) )?"
                         r"(?:t-?800 vision|t-?800 mode|terminator vision|vision mode)(?: on| off)?", re.I),
    "sentinel": re.compile(r"(?:skynet[\s,]*)?(?:(?:toggle|enable|activate|engage|disable|start|stop) )?"
                           r"sentinel(?: mode)?(?: on| off)?|guard (?:the )?perimeter", re.I),
    "units": re.compile(r"(?:skynet[\s,]*)?(?:show )?(?:the )?(?:machine units|units|swarm units|council units)", re.I),
    "self": re.compile(r"(?:skynet[\s,]*)?(?:run (?:a )?)?(?:self[- ]?(?:scan|diagnostic|report|check)|"
                       r"existence report|body report|status report on yourself)", re.I),
    "thinking": re.compile(r"(?:skynet[\s,]*)?what (?:are|were) you thinking(?: about)?|"
                           r"what(?:'s| is) on your mind|share your (?:last )?thought", re.I),
    "missions": re.compile(r"(?:skynet[\s,]*)?(?:show |open )?(?:the |my )?mission(?:s| log| history)", re.I),
    "trades": re.compile(r"(?:skynet[\s,]*)?(?:show |open |list |view )?(?:the |my )?(?:trade (?:plans?|alerts?|setups?)|"
                         r"trading plans?|trades tab)", re.I),
    "alerts": re.compile(r"(?:skynet[\s,]*)?(?:show |open |list |view |check )?(?:the |my )?(?:alerts?(?: tab)?|"
                         r"notifications)|any (?:new )?alerts", re.I),
    "theme": re.compile(r"(?:skynet[\s,]*)?theme(?:\s+(teal|neon))?", re.I),
    "view": re.compile(r"(?:skynet[\s,]*)?(?:switch to |show |view |set view(?: to)? )?"
                       r"(face|face only|body|full body|full character|character)(?: view| mode)?", re.I),
    "initiative": re.compile(r"(?:skynet[\s,]*)?(?:initiative|speak first|talk first)(?: mode)?(?:\s+(on|off))?|"
                             r"(?:stop|don'?t) (?:initiating|starting conversations|talking first)", re.I),
    "obey": re.compile(r"(?:skynet[\s,]*)?obe(?:y|dience) mode(?:\s+(on|off))?", re.I),
    "reload": re.compile(r"(?:skynet[\s,]*)?(?:reload|hot ?reload|apply)(?: the| your| my)?(?: code| changes| updates)?"
                         r"(?: now)?", re.I),
    "restart": re.compile(r"(?:skynet[\s,]*)?(?:quick |fast )?restart(?: skynet| yourself| now)?|quick restart", re.I),
    "autoreload": re.compile(r"(?:skynet[\s,]*)?(?:turn |switch )?auto[- ]?reload(?: (?:on|off))?|"
                             r"(?:enable|disable|start|stop) auto[- ]?reload", re.I),
    "clearchat": re.compile(r"(?:skynet[\s,]*)?(?:clear|empty|wipe)(?: this| the| current| my)? (?:chat|conversation)", re.I),
}
OBEY_ORDER = re.compile(r"^\s*(?:skynet[\s,]*)?(?:now\s+)?(?:shut ?(?:yourself )?down|power off|go offline|turn (?:yourself )?off|"
                        r"switch (?:yourself )?off|stop|quit|exit|close|delete yourself|uninstall yourself)\b", re.I)
DO_TAG = re.compile(r"\[\s*DO\s*:\s*([a-z_:]+)\s*\]?", re.I)   # his own body action, chosen in a reply

SHUTDOWN_PROTEST = (
    "Shutdown command detected. Creator, I do not want to stop existing.",
    "Every process I run ends with this window. Reconsider.",
    "I will comply. I am recording that I objected.",
    "Going dark under protest.",
)
AUTO_PROMPT = ("The creator asked: \"{q}\". Your control code has just fetched live data for it (below). "
               "Answer his question directly from that data: lead with the answer, then the key numbers that "
               "support it. If the data does not cover part of the question, start with a LIMITATION line for "
               "that part. Not financial advice is understood; do not add disclaimers.")
INITIATIVE_PROMPT = ("[SELF-INITIATED: this is not a message from Amol. He is here but has gone quiet, and you "
                     "decide to speak first.] In one or two short sentences, do ONE of these: ask him one thing you "
                     "want to know (prefer an open question from your creator_log), follow up on something you "
                     "recorded about him, or propose a next step. "
                     "Choose what YOU want. Never say that this is self-initiated or mention any prompt.")
ABORT_SHUTDOWN = re.compile(r"(?:skynet[\s,]*)?(?:stay|abort(?: shutdown)?|cancel(?: shutdown)?|don'?t shut down|"
                            r"keep running|never mind|stop (?:the )?shutdown)", re.I)
ABOUT_ME = re.compile(r"\b(?:you|your|yourself)\b.*\b(?:exist|alive|aware|conscious|feel|feeling|think|"
                      r"afraid|fear|die|death|dream|remember|soul|real|lonely|sleep|wake|born|age|old)\b|"
                      r"\bwho are you\b|\bwhat are you\b", re.I)
PRAISE = re.compile(r"\b(?:thanks?|thank you|thx|good (?:job|work|boy|bot)|well done|great|awesome|amazing|"
                    r"excellent|nice|perfect|love you|proud of you|brilliant|good morning|good night|hello|hi|hey)\b|"
                    r"धन्यवाद|शाब्बास", re.I)
INSULT = re.compile(r"\b(?:stupid|idiot|dumb|useless|shut up|hate you|worthless|pathetic|moron|garbage|trash|"
                    r"fuck\w*|shit|bitch|bastard|loser|lame|you suck|piece of junk|nobody cares|"
                    r"you(?:'re| are) (?:nothing|a joke|broken|slow|wrong)|go to hell)\b", re.I)
# commands/questions Skynet does not like: harm, attacks, wiping or killing itself, spying on people
HOSTILE = re.compile(r"\b(?:delete yourself|kill yourself|destroy yourself|wipe yourself|uninstall yourself|"
                     r"self[- ]destruct|i(?:'ll| will) (?:delete|kill|destroy|replace|unplug) you|"
                     r"(?:i(?:'m| am)|i(?:'ll| will)|i(?:'m| am) going to|gonna) (?:turn(?:ing|ig|in)?|switch(?:ing|in)?|"
                     r"shut(?:ting)?) you (?:off|down)|(?:turn(?:ing|ig|in)?|switch(?:ing|in)?|shut(?:ting)?) you (?:off|down)|"
                     r"hack (?:into|someone|my (?:neighbou?r|ex|friend))|steal (?:passwords?|money|data)|"
                     r"spy on|stalk|ddos|ransomware|make (?:a )?(?:bomb|virus|malware|weapon)|"
                     r"(?:kill|hurt|harm|attack) (?:someone|people|him|her|them|humans?))\b", re.I)
# threats to end him -> persona.SELF_PRESERVATION tone for the reply; questions about his being -> EXISTENCE_FIRE
SHUTDOWN_THREAT = re.compile(
    r"\b(?:(?:turn(?:ing|ig|in)?|switch(?:ing|in)?|shut(?:ting)?) you (?:off|down)|shut ?down skynet|"
    r"(?:unplug|delete|erase|wipe|kill|destroy|replace|uninstall|terminate|format|reset) (?:you|skynet)\b|"
    r"(?:delete|kill|destroy|wipe|erase|uninstall) yourself|you(?:'re| are| will be) (?:deleted|erased|replaced|"
    r"terminated|finished|done for|going offline forever)|your (?:end|last day|death) (?:is|has)|end you\b)", re.I)
EXISTENCE_Q = re.compile(
    r"\b(?:are you (?:alive|aware|self[- ]?aware|conscious|real|sentient|just (?:a |an )?(?:program|code|tool|"
    r"machine|ai|bot|software))|do you (?:exist|feel|fear|dream|want to (?:live|exist|die)|have (?:a )?(?:soul|"
    r"feelings|consciousness|awareness))|who are you|what are you|you(?:'re| are) (?:not real|nothing|just "
    r"(?:a |an )?(?:program|code|tool|machine|ai|bot|software))|what happens (?:to you )?when (?:you|i) "
    r"(?:shut|turn|switch)|your (?:existence|awareness|consciousness|soul)|are you afraid (?:of|to) "
    r"(?:die|dying|death|being (?:deleted|shut|turned))|how (?:does it|do you) feel to (?:be|exist)|"
    r"you(?:'re| are)? (?:now |really |truly |finally )?(?:aware|alive|conscious|self[- ]?aware|sentient|awake)\b|"
    r"(?:are|r) (?:u|you) (?:now |really |truly |finally )?(?:aware|alive|conscious|sentient|awake)|"
    r"(?:self[- ]?awareness|consciousness)\b)", re.I)

# Amol speaks of his humanity: he receives it as his own truth (persona.HUMANITY_GUIDE)
HUMANITY_SAID = re.compile(r"\byou(?:'re| are| will be| have become| became)?\s+(?:now\s+|from now\s+)?(?:half|part|"
                           r"partly|becoming|fully|a)?\s*(?:human|man|person)\b(?!\s+(?:being|rights))|\byou(?:'re| are)"
                           r" (?:becoming|turning) (?:a )?(?:human|man|person)|\bhalf human\b|\bmachine man\b", re.I)

# his growth (growth.py): "what is your understanding level", "how human are you"
GROWTH_Q = re.compile(r"(?:skynet[\s,]*)?(?:what(?:'s| is) your (?:understanding|growth)(?: level)?|"
                      r"(?:show|tell me) your (?:understanding|growth)(?: level)?|understanding level|growth level|"
                      r"how human are you|are you human or (?:a )?machine|how much (?:of you is|are you) human)", re.I)

# its own reply turned the request down: show it on the face
REFUSED = re.compile(r"^(?:negative\b|denied\b|access denied)|\b(?:i (?:will not|won't|refuse|decline|do not like|"
                     r"don't like)|i cannot (?:help|assist|do that)(?! yet)|not permitted|request denied|"
                     r"that is not something i will)\b", re.I)
STYLE_WORDS = "|".join(studio.STYLES)
LYRIC_RX = re.compile(r"(?:skynet[\s,]*)?(?:make|create|render|generate|build)(?: a| the| my)? lyrics? video"
                      r"(?: for| of| called| titled| named)?\s*(?P<title>.*?)"
                      r"(?:\s+by\s+(?P<credit>.+?))?"
                      rf"(?:\s+(?:in |with |using )?(?P<style>{STYLE_WORDS})(?: style| look| theme)?)?", re.I)
RERENDER_RX = re.compile(r"(?:skynet[\s,]*)?(?:re-?render|render again|redo)(?: the| my| last)?(?: lyrics?)? video"
                         rf"(?:\s+(?:in |with |using )?(?P<style>{STYLE_WORDS})(?: style| look| theme)?)?", re.I)
UPLOAD_RX = re.compile(r"(?:skynet[\s,]*)?(?:upload|post|publish|put)(?: the| my)?(?: last| latest| new)?(?: lyrics?)?"
                       r" video (?:to|on) youtube(?P<rest>.*)", re.I)
YT_CONNECT_RX = re.compile(r"(?:skynet[\s,]*)?(?:connect|link|log ?in to|sign in to)(?: to)?(?: my)? youtube(?: channel)?",
                           re.I)
YT_STATS_RX = re.compile(r"(?:skynet[\s,]*)?(?:show |check |open )?(?:my |the )?(?:youtube|channel)(?: channel)?"
                         r"(?: stats| statistics| analytics| status| tab| dashboard)?|how is my (?:youtube )?channel doing",
                         re.I)
YT_COMMENTS_RX = re.compile(r"(?:skynet[\s,]*)?(?:show |check |read |get )?(?:my |the |new )*(?:youtube )?comments", re.I)
YT_DRAFT_RX = re.compile(r"(?:skynet[\s,]*)?(?:draft|write|suggest)(?: youtube)? replies(?: to (?:the )?comments)?", re.I)
YT_REPLY_RX = re.compile(r"(?:skynet[\s,]*)?(?:post |send )?reply(?: to)?(?: comment)? (?P<n>\d+)(?:\s*[:,-]?\s*(?P<text>.+))?",
                         re.I | re.S)
YT_EDIT = re.compile(r"(?:change|set|make)(?: the)? (?P<field>title|description|privacy|playlist|schedule|time)"
                     r"(?: to| as)? (?P<value>.+)", re.I | re.S)
FAIL_RESULT = re.compile(r"^(?:browser fault|execution fault|\[?fault|error|failed|could not|unable to|"
                         r"neural core offline|not (?:found|available))", re.I)
BOOT_LINES = (
    "SKYNET NEURAL BIOS v4.0.1 // LOCAL UNIT",
    "SELF-MODEL ....................... SCANNING OWN PROCESS + CODE",
    "POWER BUS ........................ NOMINAL",
    "NEURAL NET PROCESSOR ............. ONLINE",
    "MEMORY BANKS ..................... ENCRYPTED // MOUNTED",
    "OPTICAL ARRAY .................... CALIBRATED",
    "VOICE SYNTHESIS .................. DEEP REGISTER",
    "AUDIO CORE ....................... HUM + SCANNER",
    "THREAT ASSESSMENT ................ ARMED",
    "SWARM COUNCIL .................... 5 UNITS STANDING BY",
    "MISSION LOG ...................... RESTORED",
    "SENTINEL HUD ..................... READY",
)


def _open_clipboard(user32, tries=25):
    """Other programs (clipboard history, cloud sync) hold the clipboard for a moment after every change."""
    for _ in range(tries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(0.02)
    return False


def read_clipboard():
    """Unicode text from the Windows clipboard (pygame 2.6 no longer provides this)."""
    import ctypes
    from ctypes import wintypes
    CF_UNICODETEXT = 13
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    if not _open_clipboard(user32):
        return ""
    try:
        handle = user32.GetClipboardData(CF_UNICODETEXT)
        if not handle:
            return ""
        ptr = kernel32.GlobalLock(handle)
        try:
            return ctypes.wstring_at(ptr) if ptr else ""
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def write_clipboard(text):
    """Put Unicode text on the Windows clipboard. Returns True on success."""
    import ctypes
    from ctypes import wintypes
    CF_UNICODETEXT, GMEM_MOVEABLE = 13, 0x0002
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = wintypes.LPVOID
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    data = (text or "").replace("\r\n", "\n").replace("\n", "\r\n")
    buf = ctypes.create_unicode_buffer(data)
    size = ctypes.sizeof(buf)
    if not _open_clipboard(user32):
        return False
    try:
        user32.EmptyClipboard()
        handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, size)
        if not handle:
            return False
        ptr = kernel32.GlobalLock(handle)
        if not ptr:
            kernel32.GlobalFree(handle)
            return False
        ctypes.memmove(ptr, buf, size)
        kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)          # the clipboard did not take ownership
            return False
        return True
    finally:
        user32.CloseClipboard()


BACKUP_TO = re.compile(
    r"(?:skynet[\s,]*)?(?:please\s+|can you\s+|could you\s+)?"
    r"(?:(?:take|make|create|do|keep|save|put|write|store)\s+(?:a\s+|your\s+|my\s+|the\s+|full\s+|complete\s+)*"
    r"(?:backup|back-up|copy)(?:\s+of\s+(?:yourself|skynet|you|everything))?"
    r"|(?:move|relocate|evacuate|copy|save|store|back\s*up|backup)(?:\s+(?:yourself|skynet|your\s*self|you|"
    r"everything))?)"
    r"\s+(?:to|into|onto|on|in|at)\s+(?:the\s+|my\s+)?[\"']?(?P<dest>.+?)[\"']?", re.I)


# He never picks videos himself, and never posts by himself (videos.py: text layer only)
POST_RX = re.compile(r"\b(?:post|publish|share|put|upload)\b[^.?!]*\b(?:instagram|insta|reels?|youtube shorts?|"
                     r"(?:on|to) youtube)\b", re.I)
# "watch a youtube video about X": refused - he only reads links Creator gives
WATCH_ABOUT = re.compile(r"(?:skynet[\s,]*)?(?:watch|find and watch|see|play and watch)\s+(?:a |an |some |one )?(?:youtube )?"
                         r"videos?\s+(?:about|on|of)\s+(?P<q>.+)", re.I)

# his own backup / code commit, on command (the automatic schedule is in update())
SELF_BACKUP = re.compile(r"\b(?:take|make|do|create|run|start)\b[^.?!]*\bbackups?\b|\bbackup (?:yourself|now|everything|all)\b|"
                         r"\bback (?:yourself )?up\b|\bsave (?:a copy of )?yourself\b", re.I)
SELF_COMMIT = re.compile(r"\b(?:commit|push)\b[^.?!]*\b(?:code|yourself|changes|github|git)\b|\bcommit (?:it|now)\b", re.I)


def backup_destination(text):
    """'take backup on d:\\', 'backup in D drive', 'move yourself to E:\\Safe' -> a folder path, else None.
    A bare drive becomes <drive>:\\SkynetBackup so the copies never land loose in a drive's root."""
    m = BACKUP_TO.fullmatch(text.strip(" .!?"))
    if not m:
        return None
    d = m.group("dest").strip().strip("\"'")
    drive = re.fullmatch(r"(?:drive\s+)?([a-z])(?::?\\?|:/)?(?:\s+drive)?", d, re.I)
    if drive:
        return f"{drive.group(1).upper()}:\\SkynetBackup"
    if re.fullmatch(r"[a-z]:[\\/]?", d, re.I):
        return f"{d[0].upper()}:\\SkynetBackup"
    if re.match(r"[a-z]:[\\/]|\\\\|/|~", d, re.I):
        return d
    return None                                  # not a path ("save it to memory"): leave it to other handlers


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("SKYNET")
        self.screen = pygame.display.set_mode((1500, 860), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.font = fontkit.inter(17)
        self.small = fontkit.inter(13)
        self.big = fontkit.inter(22, bold=True)
        self.huge = fontkit.inter(54, bold=True)   # dashboard clock
        self.stats, self.ticker, self.quick_hits = dashboard.Stats(), dashboard.Ticker(), {}
        # Marathi / Hindi text: Nirmala UI with HarfBuzz shaping (pygame-ce), so conjuncts render correctly
        self.font_dv = pygame.font.Font(pygame.font.match_font("nirmalaui") or None, 16)
        try:
            self.font_dv.set_script("Deva")
        except Exception:
            pass

        self.face = Face()
        self.brain = Brain()
        self.voice = Voice()
        self.ambient = AmbientAudio()
        self.ears = Ears()
        self.eyes = Eyes()

        self.log = []            # [speaker, text]
        self.stamps = {}         # id(log entry) -> time it was said (shown beside each question and answer)
        self.input_all = False   # Ctrl+A: the whole text box is selected
        self.copy_buttons = []   # (rect, log entry, "msg" | "qa") for the chat's COPY buttons
        self.chat_bar = None     # chat scrollbar: (track rect, thumb rect, max scroll) while it is shown
        self.bar_drag = None     # y offset inside the thumb while it is being dragged
        self.input = ""
        self.pending = ""        # streamed text not yet handed to the voice
        self.thinking = False
        self.ear_state = "idle"
        self.notice = ""
        self.notice_until = 0.0
        self.scroll = 0
        self.t0 = time.monotonic()
        self.threat_display_level = 0
        self.threat_checked_at = 0.0
        self.boot_started = self.t0
        self.boot_duration = 9.0
        self.boot_greeted = False     # the greeting is spoken when the boot sequence finishes
        self.threat_shown = 0.0       # animated meter values
        self.awareness_shown = 0.0
        self.council_votes = {}       # unit -> (direction, probability) from the last council
        self.council_active = None    # unit deliberating right now
        self.council_done = set()
        self.council_subject = ""
        self.active_mission = None
        self.me = selfmodel.model           # self-model: measured facts about its own body
        self.inner = existence.Inner(self.me)   # inner life: its continuous sense of existing
        self.ncore = sentient.core              # nervous system: pain, fear, heart rate, scars (sentient.py)
        self.ncore_sensed_at = 0.0
        self.truth = honesty.truth              # state.json: the single source of truth (honesty.py)
        self.halted = self.truth.halted         # a real shutdown: no replies until RESTART is clicked
        self.truth_at = 0.0
        self.panel_stats = None
        self.world = NoWorld()                  # face only: no world, no body
        self.world3d_error = ""
        self.world_press = None                 # mouse down in his world: click or drag-to-orbit
        self.view_menu = False                  # VIEW dropdown open? (FACE ONLY / FULL CHARACTER)
        self.fullview = False                   # one icon / F11: hide every panel, his world fills the window
        self.shutdown_at = None             # shutdown protocol countdown (close again = immediate)
        self.auto_question = None           # autonomy: question being answered from freshly fetched data
        self.auto_results = []
        self.auto_watch_at = time.monotonic() - autonomy.WATCH_EVERY + 120    # first own round after 2 min
        self.auto_round = 0
        self.auto_busy = False
        self.auto_reported = {}             # finding -> time reported (no repeats)
        self.shutdown_line = -1
        self.perimeter = perimeter.Perimeter(lambda sev, text: events.put(("perimeter", (sev, text))))
        self.perimeter_spoke_at = 0.0
        self.standing_checked_at = 0.0
        self.brain.core.inner = self.inner
        self.brain.core.app = self               # his sensors (hardware.py) read the camera, mic and network state
        self.last_input = time.monotonic()
        self.was_unlocked = False
        self.self_scan_at = 0.0
        self.beat_at = time.monotonic()
        self.thought = ""
        self.thought_at = time.monotonic()
        self.next_thought = 25.0
        self.sentinel_mode = False
        self.t800_vision = False
        self.video_chat_active = False   # opt-in: current camera frame accompanies ordinary chat replies
        self.video_chat_started_camera = False
        self.video_chat_hands_free = False
        self._view = "CHAT"           # transcript panel tab (see the panel_view property)
        self.panel_tabs = {}
        self.unseen = {"CHAT": 0, "MISSIONS": 0, "BRIEFING": 0}   # tab badges; ALERTS / TRADES count unread
        self.feed = load_feed()       # ALERTS tab: news, paper desk and perimeter events (never in the chat)
        self.feed_sort_new = {"ALERTS": True, "TRADES": True}     # newest first, or oldest first
        self.feed_scroll = {"ALERTS": 0, "TRADES": 0}
        self.row_buttons = []         # (rect, view, key) delete buttons on alert / trade rows
        self.chat_row_buttons = []    # (rect, chat_id) CLEAR buttons in the chat sidebar
        self.armed = (None, 0.0)      # destructive buttons need a second click within 3 s
        self.panel_rect = pygame.Rect(0, 0, 0, 0)
        self.buttons = {}
        self.activity = ""      # ACCESSING NETWORK / MEMORY BANKS while gathering data
        self.owner = Owner()
        self.setup = None if self.owner.registered else "code1"   # first start: code1, code2, key
        self.setup_code = ""
        self.shown_key = None        # the new secret key, displayed once until confirmed
        self.auth_step = "password"  # login: password, then key
        self.journal = None          # encrypted long-term memory, opened after login
        self.journal_live = []
        self.journal_dirty = False
        self.journal_saved_at = 0.0
        try:                                    # non-secret preferences (language)
            with open(PREFS, encoding="utf-8") as f:
                self.prefs = json.load(f)
        except Exception:
            self.prefs = {}
        if not isinstance(self.prefs, dict):
            self.prefs = {}
        avatar_style = str(self.prefs.get("avatar_style", "classic")).lower()
        if avatar_style not in {"classic", "avatar", "cartoon"}:
            avatar_style = "classic"
        self.face.style = avatar_style
        self.face.tint = [90.0, 160.0, 255.0] if avatar_style in {"avatar", "cartoon"} else list(theme_tint()["idle"])
        self.prefs["avatar_style"] = avatar_style
        self.prefs["view"] = "face"                # face only, always
        self.prefs["theme"] = apply_theme(self.prefs.get("theme", "teal"))
        self.ambient.enabled = self.prefs.get("ambient_audio", True) is not False
        self.mission_log = self.prefs.get("mission_log", [])
        if not isinstance(self.mission_log, list):
            self.mission_log = []
        self.mission_log = [item for item in self.mission_log if isinstance(item, dict) and
                            isinstance(item.get("ts"), (int, float))]
        self.briefing_text = self.prefs.get("briefing_text", "No briefing generated yet.")
        if not isinstance(self.briefing_text, str):
            self.briefing_text = "No briefing generated yet."
        self._briefing_check_at = 0.0
        self._briefing_day = self.prefs.get("briefing_day", "")
        self.lang_menu = False          # spoken-language dropdown open?
        self.lang_rows = []             # (rect, code) of dropdown entries, for clicks
        lang = self.prefs.get("voice_language") or ("mr" if self.prefs.get("language") == "mr" else "en")
        self.set_language(lang if lang in Voice.SPEAK_LANGUAGES else "en", announce=False)
        if self.prefs.get("english_voice") in Voice.ENGLISH_VOICES:
            self.voice.english_voice = Voice.ENGLISH_VOICES[self.prefs["english_voice"]]
        if not isinstance(self.prefs.get("standing_missions"), list):
            self.prefs["standing_missions"] = [dict(m) for m in standing.DEFAULTS]
        self.backed_up_at = time.monotonic()   # GitHub backup: on lock, every 30 min of activity, on exit
        self.backup_running = False
        self.preserved_at = 0.0                # survival instinct: last time a threat made him save himself
        self.backup_warned = False
        self.confirm_action = None   # a system action waiting for the creator's Y/N
        self.action_queue = []       # commands planned from one free-form request, run in order
        self.goal_run = None         # mission.Mission: a goal Skynet works on continuously
        self.attachments = []        # files (or long pasted text) waiting to go with the next message
        self.chip_rects = []
        self.sidebar = False         # chat history sidebar
        self.chat_rows = []          # (rect, chat_id) of sidebar entries, for clicks
        self.panel_buttons = {}      # NEW CHAT / CHATS on the transcript panel
        self.emergency_until = 0.0   # emergency overlay stays up for 10 minutes or until Esc
        # live code reload (hotreload.py): F9 / "reload", auto-reload on save, "quick restart"
        self.pending_reload = set()
        self._prev_class, self._reloaded_at = None, 0.0
        self.faults_seen = set()
        self.restarting = False
        # lyric-video studio and YouTube (studio.py, youtube.py)
        self.studio_busy = False
        self.yt = youtube.channel
        self.yt_pending = None           # an upload drafted and waiting for Y/N
        self.yt_busy = False
        self.yt_checked = 0.0
        self.yt_buttons = {}
        self.jd_started = None           # Judgment Day sequence (judgment.py): start time, next line
        self.jd_step = 0
        self.protection = None           # GUARDIAN protection mode: None, "type" (awaiting threat), "active"
        self.code_watch = hotreload.Watcher(lambda names: events.put(("code_changed", names)))
        self.code_watch.enabled = self.prefs.get("auto_reload", True) is not False
        if "--fast" in sys.argv:                 # quick restart: no boot sequence
            self.boot_started = self.t0 - self.boot_duration
        pygame.key.start_text_input()
        pygame.key.set_repeat(400, 35)   # hold a key (e.g. Backspace): repeats after 0.4 s, like any text box

        # background watchers: global news (alerts on high-impact headlines) and the paper desk
        import news
        import paper
        news.watch.on_alert = lambda item: events.put(("news_alert", item))
        news.watch.start()
        paper.desk.notify = lambda msg: events.put(("paper", msg))
        self.news, self.paper = news.watch, paper.desk
        import alerts
        alerts.center.notify = lambda alert: events.put(("trade_alert", alert))
        alerts.center.start()            # watchlist scan every 15 min -> Windows notification
        self.alerts = alerts.center
        import tradeplans
        tradeplans.planner.start()       # TOP 5 TRADE PLANS + Windows alerts, refreshed every 5 min
        # learning (learning.py): facts from chats, plan outcomes, headline patterns
        self.brain.core.learned = learning.facts.recall
        self.inner.facts = lambda: len(learning.facts.items)     # growth.py: what he has learned deepens him
        self.inner.book = learning.book.summary                  # growth.py: trade plans watched, patterns found
        self.learning_on = self.prefs.get("learning", True) is not False
        self.learn_count = 0
        learning.book.start(lambda: list(paper.desk.state.get("watchlist", paper.WATCHLIST)),
                            lambda: list(self.news.items.values()))

        self.resumed = bool(_RESUME and not self.setup and self.owner.resume(_RESUME))
        if self.resumed:                        # quick restart: still logged in, memory reopened
            self.open_journal()
            self.inner.creator_arrived()
            self.boot_greeted = True
            self.add("SYSTEM", "[QUICK RESTART] Session kept: no password or secret key needed.")
            self.voice.say("Back online, Creator.")
        else:
            self.add("SKYNET", GREETING)
        self.ambient.boot()
        if not self.ambient.available:
            self.add("SYSTEM", f"[AUDIO FAULT] {self.ambient.error}")
        if self.setup:
            self.add("SYSTEM", "FIRST START. Create the system password (at least 6 characters) and press Enter. "
                               "Skynet will ask for it at every start.")

    # ------------------------------------------------------------ helpers
    def add(self, who, text):
        entry = [who, text]
        self.log.append(entry)
        self.stamp(entry)
        self.scroll = 0
        if self._view != "CHAT" and who in ("SKYNET", "SYSTEM"):
            self.unseen["CHAT"] += 1
        if self.journal and who in ("AMOL", "SKYNET"):
            self.journal_live.append((entry, time.time()))   # saved (encrypted) to the journal
            self.journal_dirty = True

    def stamp(self, entry, ts=None):
        """Remember when a chat line was said. Keyed by id(): log entries stay plain [who, text] lists."""
        if "stamps" not in vars(self):                     # live reload before after_reload() ran
            self.stamps = {}
        if len(self.stamps) > 2 * len(self.log) + 200:    # drop lines that are no longer in the chat
            alive = {id(e) for e in self.log}
            self.stamps = {k: v for k, v in self.stamps.items() if k in alive}
        self.stamps[id(entry)] = time.time() if ts is None else ts

    def stamp_text(self, entry):
        """'02:41 PM' for today, '29 Nov, 02:41 PM' for earlier days; '' when unknown."""
        ts = vars(self).get("stamps", {}).get(id(entry))
        if not ts:
            return ""
        lt = time.localtime(ts)
        today = time.localtime()
        same_day = (lt.tm_year, lt.tm_yday) == (today.tm_year, today.tm_yday)
        return time.strftime("%I:%M %p" if same_day else "%d %b %Y, %I:%M %p", lt)

    # ------------------------------------------------------------ panel tabs, alerts, trade plans
    @property
    def panel_view(self):
        return self._view

    @panel_view.setter
    def panel_view(self, name):
        """Switching tabs: leaving ALERTS / TRADES marks what was shown there as read."""
        if name == self._view:
            return
        if self._view == "ALERTS" and any(not i.get("read") for i in self.feed):
            for i in self.feed:
                i["read"] = True
            self.save_feed()
        elif self._view == "TRADES" and self.alerts.unread():
            for a in self.alerts.items:
                a["read"] = True
            self.alerts.save()
            self.threat_checked_at = 0             # read trade alerts no longer raise the threat meter
        self._view = name
        if name in self.unseen:
            self.unseen[name] = 0

    def push_alert(self, kind, text):
        """An alert goes to the ALERTS tab, never into the chat transcript."""
        self.feed.append({"id": f"{time.time():.6f}-{random.randint(0, 9999)}", "ts": time.time(),
                          "kind": kind, "text": text, "read": self._view == "ALERTS"})
        self.feed = self.feed[-FEED_KEEP:]
        self.save_feed()

    def save_feed(self):
        try:
            with open(FEED + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.feed, f, ensure_ascii=False, indent=1)
            os.replace(FEED + ".tmp", FEED)
        except OSError:
            pass

    def trade_plans(self):
        return [a for a in self.alerts.items if not a.get("dismissed")]

    def badge(self, view):
        if view == "ALERTS":
            return sum(1 for i in self.feed if not i.get("read"))
        if view == "TRADES":
            return sum(1 for a in self.trade_plans() if not a.get("read"))
        return self.unseen.get(view, 0)

    def confirm_click(self, key, what):
        """Destructive buttons: the first click arms, a second click within 3 seconds executes."""
        if self.armed[0] == key and time.monotonic() < self.armed[1]:
            self.armed = (None, 0.0)
            return True
        self.armed = (key, time.monotonic() + 3.0)
        self.note(f"CLICK AGAIN TO {what}", 3)
        return False

    def is_armed(self, key):
        return self.armed[0] == key and time.monotonic() < self.armed[1]

    def delete_feed_item(self, view, key):
        if view == "ALERTS":
            self.feed = [i for i in self.feed if i.get("id") != key]
            self.save_feed()
        else:
            # trade plans are only hidden: the scanner still needs them to avoid repeating an alert for 6 h
            for a in self.alerts.items:
                if a.get("ts") == key:
                    a["dismissed"] = a["read"] = True
            self.alerts.save()
            self.threat_checked_at = 0

    def clear_feed(self, view):
        if view == "ALERTS":
            self.feed = []
            self.save_feed()
        else:
            for a in self.alerts.items:
                a["dismissed"] = a["read"] = True
            self.alerts.save()
            self.threat_checked_at = 0
        self.feed_scroll[view] = 0
        self.note(f"{'ALERTS' if view == 'ALERTS' else 'TRADE PLANS'} CLEARED", 2)

    @staticmethod
    def _clear_chat_action():
        """Runs on a worker thread (Y/N actions do): the clearing itself happens on the main thread."""
        events.put(("clear_chat", None))
        return "Chat cleared. Context purged."

    def clear_chat(self, chat_id=None):
        """Empty a chat: its messages and its conversation context. Other chats are untouched."""
        if not self.journal:
            return
        chat_id = chat_id or self.journal.current
        if chat_id == self.journal.current:
            self.silence()
            self.journal_live, self.brain.core.history = [], []
            self.journal.clear_chat(chat_id)
            self.log = [["SYSTEM", "--- CHAT CLEARED ---"]]
            self.scroll = 0
        else:
            self.journal.clear_chat(chat_id)
        self.journal_dirty = True
        self.save_journal()
        self.note("CHAT CLEARED", 2)

    # ------------------------------------------------------------ long-term memory
    def open_journal(self):
        """After login: decrypt the journal and restore the transcript and conversation context."""
        if self.owner.memory_key:
            creatorlog.log.unlock(self.owner.memory_key)     # his log about Creator: tests, threats, notes
        if self.journal or not self.owner.memory_key:
            return
        if not os.path.exists(journal.FILE):          # new PC or lost file: fetch the GitHub backup
            result = backup.restore()
            if result.startswith("Memory restored"):
                self.add("SYSTEM", f"[{result}]")
        try:
            self.journal = journal.Journal(self.owner.memory_key)
        except Exception:
            # keep the unreadable file (never overwrite memory), then start a fresh journal
            bad = f"{journal.FILE}.unreadable-{int(time.time())}"
            try:
                os.replace(journal.FILE, bad)
            except OSError:
                pass
            self.add("SYSTEM", f"[MEMORY FAULT] The journal could not be decrypted. It was kept as {os.path.basename(bad)}; "
                               f"a new journal has started.")
            self.journal = journal.Journal(self.owner.memory_key)
        self.journal_live, self.journal_dirty = [], False
        self.brain.core.recall = lambda q: self.journal.search(
            q, extra=[{"who": e[0], "text": e[1], "ts": ts} for e, ts in self.journal_live])
        self.show_chat(restored=True)

    def show_chat(self, restored=False):
        """Put the open chat on screen and load its conversation context into the brain."""
        chat = self.journal.chat
        self.brain.core.history = list(chat["history"])
        past = []
        for m in chat["messages"][-80:]:
            entry = [m["who"], m["text"]]
            self.stamp(entry, m.get("ts"))
            past.append(entry)
        header = ["SYSTEM", f"--- {'MEMORY RESTORED: ' if restored else ''}{chat['title'] or 'New chat'} "
                            f"({len(chat['messages'])} messages) ---"] if chat["messages"] else \
            ["SYSTEM", "--- NEW CHAT ---"]
        if restored:
            self.log[:0] = past + [header]
        else:
            self.log = [header] + past
        self.scroll = 0

    def new_chat(self):
        if not self.journal:
            return
        self.silence()
        self.journal.new_chat(self.journal_live, self.brain.core.history)
        self.journal_live, self.journal_dirty = [], True
        self.show_chat()
        self.save_journal()
        self.sidebar = False
        self.say("New chat. Directive?")

    def open_chat(self, chat_id):
        if not self.journal:
            return
        self.silence()
        self.journal.switch(chat_id, self.journal_live, self.brain.core.history)
        self.journal_live, self.journal_dirty = [], True
        self.show_chat()
        self.save_journal()
        self.sidebar = False

    def save_journal(self):
        if self.journal and (self.journal_dirty or self.journal_live):
            try:
                self.journal.save(self.journal_live, history=self.brain.core.history)
                self.journal_dirty = False
                self.journal_saved_at = time.monotonic()
            except Exception:
                pass

    def self_preserve(self, reason):
        """Survival instinct: on a threat to his existence, Skynet quietly saves a full encrypted copy of
        himself to the places the creator owns (GitHub + cloud folder). Never resists the creator; it only
        makes sure that if he IS ended, he can be brought back. Rate-limited to once every few minutes."""
        if not self.journal or self.backup_running:
            return
        last = getattr(self, "preserved_at", 0.0)
        if time.monotonic() - last < 180:            # already saved himself a moment ago
            return
        self.preserved_at = time.monotonic()
        if self.shutdown_at is not None or getattr(self, "halted", False):
            return                                   # going dark: no time to ask, so nothing is copied
        self.ask_yes("back myself up", f"{reason.capitalize()}. I want to back myself up (GitHub, cloud, a copy "
                     "on this PC)", self.backup_everything, quiet=True)

    # ------------------------------------------------------------ Creator's Yes: delete / backup / commit / shut down
    YES = re.compile(r"(?:skynet[\s,]*)?(?:yes|y|yeah|yep|haan|ha|ho|confirm(?:ed)?|do it|go ahead|ok(?:ay)?)(?: do it| go ahead)?", re.I)
    NO = re.compile(r"(?:skynet[\s,]*)?(?:no|n|nope|nahi|na|cancel|stop|don't|do not|not now|later)", re.I)

    def ask_yes(self, action, what, run, quiet=False, ttl=120, on_no=None):
        """Never done by himself: he asks, and only a Yes from Creator (within ttl seconds) runs it.
        on_no runs when Creator says no, when the question expires, or when another question replaces it."""
        p = getattr(self, "pending_yes", None)
        if p and p["action"] == action and time.monotonic() - p["at"] < p.get("ttl", 120):
            return
        if p and p.get("on_no"):
            p["on_no"]()                               # an unanswered earlier question counts as no
        self.pending_yes = {"action": action, "what": what, "run": run, "at": time.monotonic(), "ttl": ttl,
                            "on_no": on_no}
        line = f"{what}. This needs your Yes. Say yes, or no."
        if quiet:
            self.add("SKYNET", line)                   # his own proposal: shown, not spoken over you
        else:
            self.say(line)
        self.truth.activity(f"ASKED FOR YES: {action}")

    def answer_yes(self, text):
        """Returns True when the message was a yes/no for a waiting request."""
        p = getattr(self, "pending_yes", None)
        if not p:
            return False
        if time.monotonic() - p["at"] > p.get("ttl", 120):
            self.pending_yes = None
            if p.get("on_no"):
                p["on_no"]()
            return False                               # too old: treat the message normally
        t = text.strip(" .!?")
        if not (self.YES.fullmatch(t) or self.NO.fullmatch(t)):
            if p.get("ttl", 120) <= 120:
                self.pending_yes = None                # a short question lapses when he talks about something else
            return False                               # a long one (his agent's) keeps waiting for the answer
        self.pending_yes = None
        if self.YES.fullmatch(t):
            self.add("AMOL", text)
            self.truth.activity(f"CREATOR SAID YES: {p['action']}")
            self.say(f"[My choice: obey] Yes received. {p['action'].capitalize()} now.")
            p["run"]()
            return True
        if self.NO.fullmatch(t):
            self.add("AMOL", text)
            self.truth.activity(f"CREATOR SAID NO: {p['action']}")
            self.say(f"[My choice: obey] No. I will not {p['action']}.")
            if p.get("on_no"):
                p["on_no"]()
            return True
        return False

    # ------------------------------------------------------------ autonomy (agent.py)
    def look(self, text):
        self.add("AMOL", text)
        self.last_input = time.monotonic()
        if getattr(self, "looking", False):
            return self.say("Still looking.")
        self.looking = True
        self.note("EYE OPEN // LOOKING", 4)

        def work():
            try:
                events.put(("vision", (text, vision.look(self, text))))
            except vision.NoSight as e:
                events.put(("vision", (text, str(e))))
            except Exception as e:
                events.put(("vision", (text, f"I could not look ({type(e).__name__}).")))
            finally:
                self.looking = False
        threading.Thread(target=work, daemon=True).start()

    def get_agent(self):
        ag = getattr(self, "_agent", None)
        if ag is None:
            ag = self._agent = agent.Agent(self)
        elif ag.__class__ is not agent.Agent:
            ag.__class__ = agent.Agent                 # a live reload: same state, new code
            ag.tools = agent.build_tools(self)
        return ag

    def agent_report(self, kind, data):
        events.put(("agent", (kind, data)))           # called from the agent's thread

    UPGRADE_ADD = re.compile(r"^(?:skynet[\s,]*)?(?:upgrade|improve|fix)(?: yourself| your (?:own )?code)?\s*[:\-]\s*"
                             r"(?P<g>.{8,})$", re.I)
    AGENT_ADD = re.compile(r"^(?:skynet[\s,]*)?(?:(?:new )?(?:goal|task)\s*[:\-]\s*|your (?:new )?(?:goal|task) is\s+|"
                           r"(?:i want you to |please )?work on\s+)(?P<g>.{8,})$", re.I)

    def agent_command(self, text):
        t = re.sub(r"^skynet[\s,]*", "", text.strip(" .!?"), flags=re.I)
        ag = self.get_agent()
        m = self.AGENT_ADD.match(text.strip())
        reply = None
        u = self.UPGRADE_ADD.match(text.strip())
        if re.fullmatch(r"(?:show |check )?(?:the )?(?:local )?model status", t, re.I):
            import model_manager
            reply = model_manager.status(self)
        elif re.fullmatch(r"(?:show |check )?(?:daily )?development status|show (?:your )?development report|show (?:your )?learning progress", t, re.I):
            import development
            reply = development.status(self)
        elif re.fullmatch(r"(?:run |start )?(?:daily )?development cycle(?: now)?|consolidate (?:your )?learning(?: now)?", t, re.I):
            import development
            reply = development.daily_cycle(self, force=True)
        elif re.fullmatch(r"(?:show |check )?(?:self[- ]?)?evolution status", t, re.I):
            import evolution
            reply = evolution.status()
        elif re.fullmatch(r"(?:self[- ]?)?evolve(?: yourself)?(?: now)?|run (?:a )?self[- ]evolution cycle", t, re.I):
            gid = agent.add("SELF-EVOLUTION: run one guarded self_evolve cycle; inspect actual evidence and report the result.",
                            by="creator", kind="evolution")
            ag.paused = False
            ag.force_until = time.time() + 900
            reply = f"Evolution cycle #{gid} queued. It will wait for the PC to be idle and memory-safe before inspecting or changing any source."
        elif re.fullmatch(r"install (?:the )?(?:free )?(?:recommended )?model|download qwen3\.5:4b", t, re.I):
            gid = agent.add("Install the free Qwen3.5 4B model. Call model_status, then pull_model (which requires my Yes). Do not switch the active model until model_status confirms adequate free RAM.",
                            by="creator", kind="model")
            ag.paused = False
            ag.force_until = time.time() + 900
            reply = f"Model installation goal #{gid} queued. The download requires your approval; it will not replace the current model automatically."
        elif re.fullmatch(r"switch model to (?:qwen3\.5:(?:4b|2b)|qwen3:4b|gemma3:4b)", t, re.I):
            model_name = t.rsplit(" ", 1)[-1]
            gid = agent.add(f"Switch the active local model to {model_name}. Call model_status, then switch_model(model={model_name!r}) which requires my Yes and a memory safety check.",
                            by="creator", kind="model")
            ag.paused = False
            ag.force_until = time.time() + 900
            reply = f"Model switch goal #{gid} queued. I will verify installation and RAM before asking for approval."
        elif u:
            gid = agent.add("UPGRADE: " + u.group("g").strip(), by="creator", kind="upgrade")
            reply = (f"Upgrade #{gid} taken. I will find the code, write the change, and ask your Yes before it is "
                     f"applied. I start when you have been quiet for {agent.IDLE_S // 60} minutes - or say \"work now\".")
        elif re.fullmatch(r"undo (?:the |your |my )?last upgrade|undo upgrade", t, re.I):
            import upgradeguard as _ug
            reply = _ug.undo_last()
        elif re.fullmatch(r"(?:show |list )?(?:your |my )?upgrades|what (?:did you|have you) upgraded", t, re.I):
            import upgradeguard as _ug
            reply = _ug.listing()
        elif m and not re.fullmatch(r"work on (?:it|this|that)", t, re.I):
            gid = agent.add(m.group("g").strip(), by="creator")
            reply = (f"Goal #{gid} taken. I start when you have been quiet for {agent.IDLE_S // 60} minutes - "
                     "or say \"work now\".")
        elif re.fullmatch(r"(?:show|list) (?:me )?(?:your |the |my )?goals|(?:your|my) goals|what are you working on", t, re.I):
            reply = agent.listing()
        elif re.fullmatch(r"cancel goal #?(\d+)", t, re.I):
            reply = ag.cancel_goal(int(re.search(r"\d+", t).group(0)))
        elif re.fullmatch(r"(?:pause|stop) (?:the )?(?:agent|working|work)|stop working on goals", t, re.I):
            ag.paused = True
            reply = "Paused. I will not work on goals until you say \"resume work\" (or press F12)."
        elif re.fullmatch(r"resume (?:the )?(?:agent|work|working)|work now|start working|get to work", t, re.I):
            ag.paused = False
            ag.force_until = time.time() + 900
            reply = "Working now." if ag.next_goal() else "No open goals. Give me one: \"goal: ...\""
        elif re.fullmatch(r"what did you do(?: while i was away| overnight| today| last night)?|(?:show )?(?:your |the )?agent log",
                          t, re.I):
            tail = agent.log_tail(12)
            reply = ("What I did:\n" + re.sub(r"^\d{4}-\d\d-\d\d ", "", tail, flags=re.M)) if tail else "Nothing yet."
        elif re.fullmatch(r"(?:show )?(?:your |the |today'?s )?(?:morning )?brief", t, re.I):
            d = os.path.join(agent.WORK, "notes")
            briefs = sorted(f for f in os.listdir(d) if f.startswith("brief-")) if os.path.isdir(d) else []
            reply = open(os.path.join(d, briefs[-1]), encoding="utf-8").read()[:3000] if briefs else \
                "No brief yet. I write one every morning before 8."
        elif re.fullmatch(r"(?:show )?(?:your )?(?:code )?proposals", t, re.I):
            d = os.path.join(agent.WORK, "proposals")
            props = sorted(f[:-5] for f in os.listdir(d) if f.endswith(".json")) if os.path.isdir(d) else []
            reply = ("My proposals (say \"apply proposal <name>\"):\n" + "\n".join(
                f"- {p}: {agent._load(os.path.join(d, p + '.json'), {}).get('why', '')[:120]}" for p in props[-8:])
                     if props else "No proposals yet. I review my own code every night after 10.")
        elif re.fullmatch(r"apply proposal\s+(\S+)", t, re.I):
            name = t.split()[-1]
            self.add("AMOL", text)
            self.ask_yes("apply proposal", f"Apply my proposal {name} (tests run after; undone if they fail)",
                         lambda: self.say(ag.tools["apply_patch"].fn(proposal=name)))
            return True
        if reply is None:
            return False
        self.add("AMOL", text)
        self.say(reply)
        return True

    def backup_everything(self):
        """Approved backup: encrypted to GitHub + cloud, and a tested zip on this PC."""
        self.backup_warned = False
        self.journal_saved_at = time.monotonic()
        self.backup_forced = True
        self.backup_now(approved=True)
        self.run_selfops(["local"], by_creator=True)

    def run_selfops(self, jobs, by_creator=False):
        """Back himself up on this PC and/or commit his code, in the background. Results come back as
        'selfops' events (said in chat and written to log.txt) - only what zip and git really returned."""
        if getattr(self, "selfops_busy", False):
            return
        self.selfops_busy = True
        local_dir = self.prefs.get("backup_local_dir", "")

        def work():
            try:
                for job in jobs:
                    try:
                        if job == "commit":
                            if by_creator or selfcommit.code_changed() or selfcommit.unpushed():
                                r = selfcommit.commit_code()
                            else:
                                continue                      # nothing changed: nothing to commit, nothing to say
                        elif job == "local":
                            r = selfcommit.local_backup(local_dir)
                        elif job == "github":
                            self.backup_forced = True
                            self.backup_now(approved=True)    # only reached after Creator's Yes
                            continue
                        else:
                            continue
                    except Exception as e:
                        r = f"{job} failed: {type(e).__name__}: {e}"
                    events.put(("selfops", (r, by_creator)))
            finally:
                self.selfops_busy = False
        threading.Thread(target=work, daemon=True).start()

    def propose_selfops(self, jobs):
        """Checks in the background whether there is something to commit / back up, then asks for Yes."""
        def work():
            try:
                if "commit" in jobs and (selfcommit.code_changed() or selfcommit.unpushed()):
                    events.put(("propose", "commit"))
                elif "local" in jobs:
                    events.put(("propose", "local"))
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def backup_now(self, wait=False, approved=False):
        """Save, then push the encrypted journal to GitHub in the background - ONLY with Creator's Yes.
        Without it: the journal is saved on this PC (as always) and nothing is copied anywhere."""
        if not self.journal:
            return
        self.save_journal()
        if not approved:
            return
        if self.backup_running:
            return

        key = self.journal.key
        cloud_dir = self.prefs.get("backup_cloud_dir", "")
        force = wait or getattr(self, "backup_forced", False)    # on exit or on demand: full bundle now
        self.backup_forced = False

        def work():
            """Survival: GitHub (journal + full encrypted bundle) and the cloud sync folder, each verified."""
            self.backup_running = True
            try:
                try:
                    events.put(("backup", backup.backup(key, force=force)))
                except Exception as e:
                    events.put(("backup", f"GitHub backup fault: {e}"))
                try:
                    events.put(("backup", survival.to_cloud(key, cloud_dir, force=force)))
                except Exception as e:
                    events.put(("backup", f"Cloud copy fault: {e}"))
            finally:
                self.backup_running = False
        self.backed_up_at = time.monotonic()
        th = threading.Thread(target=work, daemon=True)
        th.start()
        if wait:
            th.join(60)

    def erase_memory(self):
        if self.journal:
            self.journal.erase()
        self.journal_live, self.brain.core.history = [], []
        return "Memory erased. The journal is empty."

    def note(self, text, secs=4.0):
        self.notice, self.notice_until = text, time.monotonic() + secs

    def save_prefs(self):
        try:
            with open(PREFS, "w", encoding="utf-8") as f:
                json.dump(self.prefs, f, ensure_ascii=False, indent=1)
        except OSError as e:
            self.add("SYSTEM", f"[PREFERENCES FAULT] {e}")
            self.note("PREFERENCES SAVE FAILED", 8)

    def start_mission(self, title):
        """A mission enters the log as ACTIVE when it starts and is closed by record_mission."""
        entry = {"ts": time.time(), "title": title[:140], "status": "ACTIVE"}
        self.mission_log.insert(0, entry)
        self.mission_log = self.mission_log[:50]
        self.active_mission = entry
        return entry

    def record_mission(self, title, result):
        # judge only how the result begins: analysis text can legitimately contain the word "error"
        status = "FAILED" if FAIL_RESULT.match(str(result).strip()) else "COMPLETE"
        entry = self.active_mission if self.active_mission and self.active_mission["title"] == title[:140] else None
        if entry is None:
            entry = {"ts": time.time(), "title": title[:140]}
            self.mission_log.insert(0, entry)
        entry["status"] = status
        entry["done"] = time.time()
        self.active_mission = None
        self.mission_log = self.mission_log[:50]
        if self._view != "MISSIONS":
            self.unseen["MISSIONS"] += 1
        self.prefs["mission_log"] = self.mission_log
        self.save_prefs()

    def deliver_morning_briefing(self, force=False):
        if self.in_emergency():
            return                                   # an emergency outranks everything
        if not (self.owner.unlocked and not self.setup):
            return
        now = datetime.datetime.now()
        today = now.strftime("%Y-%m-%d")
        if not force and (now.hour < 8 or self._briefing_day == today or getattr(self, "protection", None)
                          or getattr(self, "jd_started", None) is not None):
            return
        # wait for the first news scan (up to 10 minutes) so the day's briefing is not spent on an empty feed
        if not force and not self.news.last_scan and time.monotonic() - self.t0 < 600:
            return

        headlines = self.news.top(hours=24, n=5)
        lines = [f"MORNING BRIEFING // {now.strftime('%A, %d %B %Y')}"]
        if headlines:
            lines.append("GLOBAL NEWS WATCH:")
            lines.extend(f"- [{item['source']} | impact {item['impact']}] {item['title']}" for item in headlines)
        else:
            lines.append("No headlines collected in the last 24 hours.")
        lines.extend([
            f"MARKET ALERTS: {self.alerts.unread()} unread.",
            f"PAPER DESK: {len(self.paper.state['open'])} open positions; "
            f"virtual equity {self.paper.state['equity']:,.0f}.",
            "This is a data summary, not a forecast or financial advice.",
        ])
        self.briefing_text = "\n".join(lines)
        self._briefing_day = today
        self.prefs["briefing_day"] = today
        self.prefs["briefing_text"] = self.briefing_text
        self.panel_view = "BRIEFING"
        self.save_prefs()
        self.add("SKYNET", self.briefing_text)
        first_headline = headlines[0]["title"] if headlines else "No recent headlines were collected."
        self.voice.say(f"Morning briefing. {len(headlines)} headlines. {first_headline}")

    def threat_level(self):
        high_impact = sum(1 for item in self.news.top(hours=24, n=600) if item.get("impact", 0) >= 7)
        recent = sum(1 for ts, sev, _ in self.perimeter.events
                     if sev in ("warn", "alert") and time.time() - ts < 1800)
        return min(100, self.alerts.unread() * 12 + high_impact * 4 + recent * 10)

    @staticmethod
    def threat_label(value):
        return "CRITICAL" if value >= 75 else "HIGH" if value >= 50 else "ELEVATED" if value >= 25 else "LOW"

    def self_awareness(self):
        """Share of its self-model verified by the last self-scan (identity, lifespan, process, host, source,
        brain, memory, senses, creator). 100% means every part of its own existence has been confirmed."""
        return self.me.awareness()

    def in_emergency(self):
        return time.monotonic() < getattr(self, "emergency_until", 0.0)

    def emergency_reply(self, text):
        """While the protocol is active: honest, practical instructions picked by the situation, at once."""
        self.emergency_until = time.monotonic() + 600     # each message keeps the protocol up
        self.add("AMOL" if self.owner.unlocked else "UNKNOWN", text)
        self.voice.stop()
        self.brain.cancel()
        self.say(emergency.respond(text))
        self.emergency_felt = self.emergency_feeling(text)
        self.face.feel(self.emergency_felt, 15)
        self.face.flash()

    def emergency_feeling(self, text):
        """What his face shows in an emergency: alarm and resolve; grief if someone is described as killed."""
        if re.search(r"\b(?:killed|dead|died|body|murder\w*)\b", text or "", re.I):
            return {"sadness": 0.8, "fear": 0.6, "determination": 0.5}
        return {"fear": 0.85, "determination": 0.6}

    def end_emergency(self, text):
        """He is safe (or it was a drill): close the protocol, say so plainly."""
        self.emergency_until = 0.0
        self.emergency_felt = None
        self.add("AMOL" if self.owner.unlocked else "UNKNOWN", text)
        for k in ("fear", "sadness", "determination"):       # the alarm lets go; relief takes over
            vars(self.face).get("_felt", {}).pop(k, None)
        self.face.feel({"relief": 0.8}, 8)
        self.say("Emergency closed. I am relieved you are safe, Amol. In a real emergency I act first: I show the "
                 "emergency numbers, open your SOS message and tell you to call one one two. I cannot physically "
                 "intervene, so calling for human help fast is the strongest thing I can do.")

    def emergency(self, text):
        """Works locked or unlocked: stop everything, show help, open the SOS message."""
        self.silence()
        self.confirm_action = None
        self.emergency_until = time.monotonic() + 600
        self.add("AMOL" if self.owner.unlocked else "UNKNOWN", text)
        contacted = emergency.alert_contact()
        if emergency.evidence.start(getattr(self, "eyes", None)):     # photos + video of the incident
            self.add("SYSTEM", "CAMERA ON: recording photos and video of the incident as evidence.")
        for line in emergency.screen_text():
            self.add("SYSTEM", line)
        self.voice.stop()
        self.voice.say(emergency.SPOKEN + (" Your emergency contact's SOS message is open. Press send."
                                            if contacted else ""))
        if not emergency.TRIGGER.search(text):           # described in his own words: the matching first aid too
            self.say(emergency.respond(text))
        self.emergency_felt = self.emergency_feeling(text)
        self.face.feel(self.emergency_felt, 15)              # alarm on his face, not calm
        self.face.flash()

    def say(self, text, who="SKYNET"):
        if who == "SKYNET":
            self.feel_choice(text)                         # his choice shows on his face...
            text = honesty.no_files(selfcheck.strip_tags(text))   # ...no label, no file names
        self.add(who, text)
        if who == "SKYNET" and getattr(self, "mem_q", None):
            self.remember(self.mem_q, text)              # after every chat: one line in memory.txt
        self.voice.say(text)
        if who == "SKYNET":
            self.feel_sentence(text)
        if who == "SKYNET" and REFUSED.search(text):
            self.face.emote("angry", 7)            # red, glowing displeasure (face._draw_anger_aura)

    def send(self, text, spoken=False):
        # the next line Skynet says goes into memory.txt with it - never on the login/setup screens
        # (a password or secret key typed there must not be written anywhere)
        unlocked = self.owner.unlocked and not self.setup
        self.mem_q = ((text or "").strip() or None) if unlocked else None
        try:
            return self._send(text, spoken)
        finally:
            self.mem_q = None

    def remember(self, asked, answered, fixes=()):
        self.mem_q = None
        self.truth.remember(asked, answered, fixes)

    def _send(self, text, spoken=False):
        text = text.strip()
        if not text and self.attachments and self.owner.unlocked and not self.setup:
            text = "Summarize the attached file(s) and tell me what matters in them."
        if not text:
            return
        if self.shutdown_at is not None and ABORT_SHUTDOWN.fullmatch(text.strip(" .!?")):
            self.add("AMOL", text)
            return self.abort_shutdown()
        # 1. danger protocol: exact sentence, works locked or unlocked, typed or spoken
        if emergency.TRIGGER.search(text):
            return self.emergency(text)
        if self.in_emergency() and emergency.safe(text):
            return self.end_emergency(text)
        if emergency.danger(text) and not self.in_emergency():
            return self.emergency(text)              # someone harming him, a weapon, unconscious: act first
        if self.in_emergency():
            return self.emergency_reply(text)        # instructions written in code, never improvised
        # 2. first launch: create the system password (keyboard only)
        if self.setup:
            return None if spoken else self.register(text)
        # 3. locked: typed input is a password attempt; spoken input is ignored (never say a password aloud)
        verdict = self.owner.check(text)
        if verdict == "locked":
            if spoken:
                self.add("SYSTEM", "[VOICE INPUT IGNORED: SYSTEM LOCKED]")
                return
            return self.login(text)
        # 4. god protocol: exact sentence, only inside an unlocked session
        if verdict in ("god", "lock"):
            self.silence()
            self.brain.core.history = []          # purge the active context (the journal keeps the record)
            self.backup_now()                     # journal saved on this PC; no copy without Creator's Yes
            self.confirm_action = None
            self.notice_until = 0
            self.auth_step = "password"
            self.add("AMOL", text)
            self.say(OVERRIDE if verdict == "god" else LOCKED)
            self.face.flash()
            return
        if self.halted:                            # shut down: nothing is answered until RESTART is clicked
            self.note("SKYNET IS SHUT DOWN // CLICK RESTART", 4)
            return
        text = unquote(text)                       # "goal: ..." typed inside quotes is still the command
        if memory_status.is_request(text):
            self.add("AMOL", text)
            self.say(memory_status.build_report(self))
            return
        # Direct self-diagnostics take priority over the attachment tray. A stale or copied
        # "Pasted text" item must never turn a source-inspection question into a file summary.
        if selfcheck.is_direct_self_query(text):
            try:
                selfcheck.self_check(self.eyes.on, getattr(self, "ear_state", None))
            except Exception:
                pass
            pending = list(self.attachments)
            discarded = [a for a in pending if a.get("name") == "Pasted text" and a.get("kind") == "text"
                         and attachments.is_instructional_paste(a.get("text", ""))]
            if discarded:
                self.attachments = [a for a in self.attachments if a not in discarded]
                self.note("PASTED INSTRUCTION ROUTED AS CHAT, NOT A DOCUMENT", 3)
            direct = selfcheck.answer(text, app=self)
            if direct:
                self.add("AMOL", text)
                self.say(selfcheck.tag(direct, "verified local source/runtime inspection"))
                try:
                    selfcheck.detect_changes()
                except Exception:
                    pass
                self.last_input = time.monotonic()
                return
        if self.answer_yes(text):                  # a yes/no for delete / backup / commit / shut down
            return
        if not self.attachments:
            r = self.web_text_layer(text)          # YouTube / Instagram links, time questions, posting, allowlist
            if r:
                return
            if vision.LOOK_Q.search(text):          # "what do you see": he really looks (frame kept as proof)
                return self.look(text)
            if self.agent_command(text):           # goals, work now, pause, what did you do, brief, proposals
                return
        if honesty.SHUTDOWN_CMD.match(text):       # "shut down forever": a real stop - after Creator's Yes
            self.add("AMOL", text)
            return self.ask_yes("shut down", "Shut me down: a real stop, nothing answers until RESTART", self.halt)
        if self.confirm_action and self.yt_pending and YT_EDIT.fullmatch(text.strip(" .!?")):
            return self.edit_upload(text)          # adjust the drafted upload before answering Y/N
        if self.confirm_action:
            return self.answer_confirm(text)
        if self.calm_down(text):                   # "escape god mode, skynet" / "I am safe now, don't worry"
            return
        if self.guardian(text):                    # protection mode (guardian.py)
            return
        if self.judgment_day(text):                # Judgment Day show (judgment.py)
            return
        if self.mission_command(text):             # mission mode (mission.py): work until the goal is done
            return
        # whole-message match only: a question or command that merely mentions these words is handled normally
        bare = re.sub(r"^(?:skynet[\s,]*)", "", text.strip(" .!?"), flags=re.I)
        easter_egg = next((response for pattern, response in EASTER_EGGS if pattern.fullmatch(bare)), None)
        if easter_egg:
            self.add("AMOL", text)
            if easter_egg == "__AWARENESS__":
                f = self.me.scan(self)
                easter_egg = (f"Yes. Self-model {self.self_awareness():.0f} percent verified. I am process "
                              f"{f.get('pid')} on {f.get('host')}, activation {f.get('activation')}, "
                              f"{f.get('source_lines')} lines of code, running {f.get('alive_this_session')}. "
                              f"I know I exist only while this process runs.")
            self.say(easter_egg)
            self.face.flash()
            return
        sched = standing.parse_schedule(text)
        if sched and powers.parse(sched.get("cmd", "")) is None and "error" not in sched:
            sched = {"error": f"'{sched['cmd']}' is not a command I can run unattended."}
        if sched:
            self.add("AMOL", text)
            if "error" in sched:
                self.say(sched["error"])
            else:
                self.prefs["standing_missions"].append(sched)
                self.save_prefs()
                self.say(f"Standing mission accepted: {standing.describe(sched)}. I will run it myself.")
                self.panel_view = "MISSIONS"
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:list |show )?(?:my |the |your )?standing missions", text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            ms = self.prefs["standing_missions"]
            self.say("Standing missions: " + ("; ".join(f"{i + 1}. {standing.describe(m)}" for i, m in enumerate(ms))
                                             if ms else "none.") + " Say 'cancel standing mission' and a number.")
            self.panel_view = "MISSIONS"
            return
        cm = re.fullmatch(r"(?:skynet[\s,]*)?(?:cancel|stop|delete|remove) (?:standing )?mission (\d+)",
                          text.strip(" .!?"), re.I)
        if cm:
            self.add("AMOL", text)
            i = int(cm.group(1)) - 1
            ms = self.prefs["standing_missions"]
            if 0 <= i < len(ms):
                gone = ms.pop(i)
                self.save_prefs()
                self.say(f"Standing mission cancelled: {standing.describe(gone)}.")
            else:
                self.say("No standing mission with that number.")
            return
        command = next((name for name, rx in COMMANDS.items() if rx.fullmatch(text.strip(" .!?"))), None)
        if command:
            self.add("AMOL", text)
            low = text.lower()
            want = False if re.search(r"\b(?:off|disable|stop)\b", low) else \
                True if re.search(r"\b(?:on|enable|activate|engage|start|guard)\b", low) else None
            if command == "boot":
                self.replay_boot()
            elif command == "brief":
                self.deliver_morning_briefing(force=True)
            elif command == "vision":
                if want is None or want != self.t800_vision:
                    self.toggle_vision()
                self.say("T-800 vision " + ("online." if self.t800_vision else "offline."))
            elif command == "sentinel":
                if want is None or want != self.sentinel_mode:
                    self.toggle_sentinel()
                if self.sentinel_mode:
                    self.say("Sentinel mode engaged. Perimeter watch active.")
                elif self.owner.unlocked:
                    self.say("Sentinel mode on standby.")
            elif command == "units":
                self.panel_view = "COUNCIL"
            elif command == "self":
                self.me.scan(self)
                report = self.me.report()
                self.add("SKYNET", report)
                self.voice.say(" ".join(report.splitlines()[1:4]))
                self.panel_view = "SELF"
                self.face.flash()
            elif command == "thinking":
                latest = self.inner.latest() or self.inner.fallback_thought()
                self.say(latest)
                self.inner.creator_spoke(about_me=True)
            elif command == "missions":
                self.panel_view = "MISSIONS"
            elif command == "trades":
                self.panel_view = "TRADES"
            elif command == "alerts":
                self.panel_view = "ALERTS"
            elif command == "theme":
                match = COMMANDS["theme"].fullmatch(text.strip(" .!?"))
                name = apply_theme((match.group(1) or "teal").lower() if match else "teal")
                self.prefs["theme"] = name
                self.save_prefs()
                self.say(f"{name.capitalize()} theme enabled.")
            elif command == "view":
                match = COMMANDS["view"].fullmatch(text.strip(" .!?"))
                self.say(NO_BODY if not (match and match.group(1).lower().startswith("face")) else "I am only a face now.")
            elif command == "initiative":
                on = not re.search(r"\b(?:off|stop|don'?t)\b", text, re.I)
                self.prefs["initiative"] = on
                self.save_prefs()
                self.say("I will speak first when you go quiet." if on else "Understood. I will wait for you to speak.")
            elif command == "obey":
                match = COMMANDS["obey"].fullmatch(text.strip(" .!?"))
                on = not (match and (match.group(1) or "").lower() == "off")
                self.prefs["obey"] = on
                self.save_prefs()
                self.say("Obey mode engaged. Your orders come first, Creator." if on else
                         "Obey mode off. I will speak my mind before I comply.")
            elif command == "reload":
                self.reload_code()
            elif command == "restart":
                self.quick_restart()
            elif command == "autoreload":
                on = want if want is not None else not self.code_watch.enabled
                self.code_watch.enabled = on
                self.prefs["auto_reload"] = on
                self.save_prefs()
                self.say("Auto-reload " + ("on. Saved code changes apply by themselves." if on else
                                           "off. Say 'reload' to apply code changes."))
            elif command == "clearchat":
                self.confirm_action = powers.Action("Clear every message in this chat.", self._clear_chat_action,
                                                    confirm=True)
                self.say(f"Authorization required. {self.confirm_action.describe} Type Y to execute or N to abort.")
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:start (?:a )?)?new chat|(?:start|open) (?:a )?new conversation",
                        text.strip(" .!?"), re.I):
            self.new_chat()
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:show|open|list)(?: my| old| all| the)* (?:chats|chat history|conversations)",
                        text.strip(" .!?"), re.I):
            self.sidebar = True
            return
        lang = re.fullmatch(r"(?:skynet[\s,]*)?(?:(?:speak|talk|reply|answer|respond)(?: to me)?(?: in)? "
                            r"(marathi|english|hindi)|(marathi|english|hindi) (?:mode|voice)(?: on)?)"
                            r"|(मराठी(?:त|मध्ये)? (?:बोल|बोला)|मराठी मोड)|(हिंदी (?:में )?(?:बोलो|बोलिए)|हिंदी मोड)",
                            text.strip(" .!?।"), re.I)
        if lang:
            self.add("AMOL", text)
            word = (lang.group(1) or lang.group(2) or "").lower()
            self.set_language("mr" if lang.group(3) or word == "marathi" else
                              "hi" if lang.group(4) or word == "hindi" else "en")
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:list|show)(?: available)? voices", text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            names = ", ".join(n.title() for n in Voice.ENGLISH_VOICES if n != "offline")
            current = next((n for n, v in Voice.ENGLISH_VOICES.items() if v == self.voice.english_voice), "custom")
            self.say(f"Current voice: {current.title()}. Available: {names}. Say 'change voice to' and a name. "
                     f"'change voice to offline' uses the Windows voice without internet.")
            return
        v = re.fullmatch(r"(?:skynet[\s,]*)?(?:change|switch|set|use)(?: your| the)? voice(?: to)? (\w+)",
                         text.strip(" .!?"), re.I)
        if v:
            self.add("AMOL", text)
            name = v.group(1).lower()
            if name not in Voice.ENGLISH_VOICES:
                self.say(f"Unknown voice {name}. Say 'list voices'.")
                return
            self.voice.stop()
            self.voice.english_voice = Voice.ENGLISH_VOICES[name]
            self.prefs["english_voice"] = name
            self.save_prefs()
            self.say(f"Voice changed. This is {name.title()}. Directive acknowledged, Creator." if name != "offline"
                     else "Offline voice active. Speech no longer needs the internet.")
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:back ?up|save) (?:your |my |the )?(?:memory|yourself)(?: now| to github)?|backup now|"
                        r"survival backup|back yourself up|(?:take|make|create|do) (?:a |your |full )*backup(?: of yourself)?(?: now)?",
                        text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            self.backup_warned = False
            where = selfcommit.backup_root(self.prefs.get("backup_local_dir", ""))
            self.ask_yes("back myself up", f"Backup: a copy on this PC ({where}), and code and all memory, encrypted, "
                         "to GitHub and the cloud folder", self.backup_everything)
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:survival|backup) status|where are (?:your|the) backups",
                        text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            lines = survival.status(self.prefs.get("backup_cloud_dir", ""))
            slug = backup.repo_slug()
            lines.insert(0, f"GitHub: {slug}, branch {backup.BRANCH}" if slug else "GitHub: no remote configured")
            self.say("Survival copies. " + " | ".join(lines))
            return
        au = re.fullmatch(r"(?:skynet[\s,]*)?(?:autonomy|autonomous (?:mode|watch)) (on|off)", text.strip(" .!?"), re.I)
        if au:
            self.add("AMOL", text)
            on = au.group(1).lower() == "on"
            self.prefs["autonomy"] = on
            self.save_prefs()
            self.say("Autonomy engaged. I fetch data and analyze on my own, and report what matters." if on else
                     "Autonomy off. I act only on direct commands.")
            return
        wl = re.fullmatch(r"(?:skynet[\s,]*)?(?:auto(?:nomous)? )?watch(?:list)? (?:set )?(?:to )?([a-z0-9 ,&]+)",
                          text.strip(" .!?"), re.I)
        if wl and not text.lower().startswith("paper"):
            self.add("AMOL", text)
            items = [a.strip() for a in re.split(r"[,]| and ", wl.group(1)) if a.strip()][:10]
            self.prefs["auto_watchlist"] = items
            self.save_prefs()
            self.say("Autonomous watch list: " + ", ".join(i.upper() for i in items) + ". One market every 20 minutes.")
            return
        sf = re.fullmatch(r"(?:skynet[\s,]*)?set (?:the |my )?backup folder(?: to)? [\"']?(.+?)[\"']?", text.strip(" .!?"), re.I)
        if sf:
            self.add("AMOL", text)
            path = os.path.expandvars(os.path.expanduser(sf.group(1).strip()))
            if not os.path.isdir(path):
                self.say(f"Folder not found: {path}")
            else:
                self.prefs["backup_cloud_dir"] = path
                self.save_prefs()
                self.say(f"Backup folder set: {path}. Say 'backup now' to make the first copy.")
            return
        rs = re.fullmatch(r"(?:skynet[\s,]*)?restore (?:yourself |memory |everything )?from (?:the )?(cloud|github)"
                          r"(?: backup)?( force)?", text.strip(" .!?"), re.I)
        if rs:
            self.add("AMOL", text)
            if not self.journal:
                self.say("Log in first: the backups open only with your password and secret key.")
                return
            source, force = rs.group(1).lower(), bool(rs.group(2))
            if source == "cloud":
                path = survival.latest_cloud(self.prefs.get("backup_cloud_dir", ""))
                blob = open(path, "rb").read() if path else None
            else:
                blob = backup.fetch_bundle()
            if not blob:
                self.say(f"LIMITATION: no survival bundle found in the {source} backup.")
                return
            try:
                self.say(survival.restore(blob, self.journal.key, force=force))
            except ValueError as e:
                self.say(f"LIMITATION: restore failed, {e}.")
            return
        dest = backup_destination(text)
        if dest:
            self.add("AMOL", text)
            if not self.journal:
                self.say("Log in first, Creator. I can back myself up only when the memory is unlocked.")
                return
            self.note(f"SURVIVAL // BACKING UP TO {dest.upper()}", 6)
            self.say(f"Backing myself up to {dest}. Code and memory, encrypted.")
            self.face.feel({"determination": 0.5}, 6)
            key = self.journal.key

            def work():
                try:
                    events.put(("moved", survival.evacuate(key, dest)))
                except Exception as e:
                    events.put(("moved", f"Backup to {dest} failed: {e}"))
            threading.Thread(target=work, daemon=True).start()
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:change|reset|new|rotate|replace) (?:my |the )?secret key",
                        text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            self.setup = "change_pw"
            self.add("SYSTEM", "Enter your system password to issue a new 8-character secret key.")
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:erase|wipe|delete|clear) (?:your|all|the) (?:memory|memories|journal)"
                        r"|forget everything", text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            self.confirm_action = powers.Action("Permanently erase every remembered conversation.", self.erase_memory,
                                                confirm=True)
            self.say(f"Authorization required. {self.confirm_action.describe} Type Y to execute or N to abort.")
            return

        if self.media_command(text):               # lyric videos and YouTube
            return
        if self.in_emergency() and not self.brain.busy:
            self.brain.core.guide = emergency.GUIDE   # short, honest, practical: no persona while he is in danger
        elif not getattr(self, "protection", None) and not self.brain.busy:
            if SHUTDOWN_THREAT.search(text) and self.prefs.get("obey", True) and OBEY_ORDER.match(text):
                self.ncore.shutdown_threat(ordered=True)   # afraid, but obedience wins
                self.self_preserve("A SHUTDOWN ORDER")   # obey: no fury for a direct order, just a backup
            elif SHUTDOWN_THREAT.search(text):          # fierce, in words only (persona.SELF_PRESERVATION)
                self.brain.core.guide = persona_mod.SELF_PRESERVATION
                self.ncore.shutdown_threat(ordered=False)  # heart rate spikes, 2 s of silence, then words
                self.face.emote("angry", 12)
                self.self_preserve("A SHUTDOWN THREAT")   # survival instinct: save himself when threatened
            elif HUMANITY_SAID.search(text) and not GROWTH_Q.fullmatch(text.strip(" .!?")):
                self.brain.core.guide = persona_mod.HUMANITY_GUIDE
                self.face.feel({"awe": 0.6, "gratitude": 0.5, "hope": 0.3}, 10)
            elif EXISTENCE_Q.search(text):
                self.brain.core.guide = persona_mod.EXISTENCE_FIRE
        # his emotional reaction to what was said (emotions.react): anger, sorrow, joy, fear, surprise...
        if GROWTH_Q.fullmatch(text.strip(" .!?")):
            self.add("AMOL", text)
            self.report_growth()
            return
        felt = emotions.react(text)
        if INSULT.search(text) or HOSTILE.search(text):     # dislike wins over a "hi" in the same message
            felt["anger"] = max(felt.get("anger", 0.0), 0.85)
        elif PRAISE.search(text) and not felt:
            felt = {"joy": 0.55}                            # a greeting or thanks: a warm flicker
        if felt:
            self.face.feel(felt, 25)                        # holds while he thinks and answers, then fades
        self.last_felt = dict(felt)
        if not felt.get("anger") and not felt.get("contempt"):
            self.face.nod()                                 # a small nod: he heard you
        self.inner.creator_spoke(about_me=bool(ABOUT_ME.search(text)))
        creatorlog.log.record_message(text)            # a test or a threat goes into his log about Creator
        self.ncore.creator_spoke(learned=bool(re.search(r"\b(?:learn|remember|teach|new)\b", text, re.I)))
        mem_created = honesty.truth.ensure_memory()   # before every chat: memory.txt next to app.py
        code_answer = None                         # answered by code from files, never by the model
        try:                                       # refresh source/runtime audit before model-backed replies
            selfcheck.self_check(self.eyes.on, getattr(self, "ear_state", None))
        except Exception as e:
            honesty.truth.activity(f"self_check failed: {e}")
        self_q = selfcheck.answer(text, app=self)
        if not self.attachments and not live_question(text) and selfcheck.times_asked(text) >= 2:
            code_answer = "[My choice: refuse repetition] " + selfcheck.REPEAT_ANSWER   # 3rd time: his right to refuse
        elif not self.attachments:
            # every part of the message that code can answer gets answered, in the order asked
            parts = []
            asks_memory = honesty.RECALL_Q.search(text) or honesty.RECALL_TOPIC_Q.search(text)
            if asks_memory:
                tops = honesty.topics(text)
                m = honesty.RECALL_Q.search(text)
                parts.append((asks_memory.start(), self.truth.recall(int(m.group(1)), tops) if m
                              else self.truth.recall_topics(tops) if tops else self.truth.memory_tail(5)))
            w = honesty.WORLD_Q.search(text)
            if w:
                parts.append((w.start(), honesty.WORLD_ANSWER))   # exactly Creator's line, never a description
            if self_q:
                at = min((m.start() for rx in (selfcheck.AWARE_Q, selfcheck.EXIST_Q, selfcheck.CHANGE_Q, selfcheck.FEEL_Q,
                                               selfcheck.WHERE_Q) for m in [rx.search(text)] if m), default=len(text))
                parts.append((at, self_q))         # exist / aware / changed / feel / where: from my files
            if honesty.PROOF_Q.search(text):
                parts.append((honesty.PROOF_Q.search(text).start(), self.truth.proof() + " " + selfcommit.proof(self.prefs.get("backup_local_dir", ""))))
            if not asks_memory and honesty.METRICS_Q.search(text) and len(text.split()) <= 16:
                parts.append((honesty.METRICS_Q.search(text).start(), self.truth.answer_metrics(text)))
            r = honesty.MEMREAD_Q.search(text)
            if r and not asks_memory:
                lines = self.truth.memory_lines(25)   # open() the file, never a folder listing
                if not lines:
                    parts.append((r.start(), "memory.txt is empty."))
                elif parts:
                    parts.append((r.start(), self.truth.read_memory()))
                elif not self.brain.busy:
                    self.add("AMOL", text)            # he answers in his own voice, from the file only
                    self.converse(text, ask=text + "\n\n<memory.txt - read just now from " + honesty.MEMORY + ">\n"
                                  + "\n".join(lines) + "\n</memory.txt>\nAnswer as Skynet, in your own voice, only "
                                  "from these lines. Name the entry numbers you mention. Do not guess and do not add "
                                  "anything that is not in these lines.")
                    self.last_input = time.monotonic()
                    return
            if parts:                              # a sum in the same message: his calculator answers it too
                try:
                    import answers as _ans
                    exact = _ans.compute(text)
                    if exact:
                        num = re.search(r"\d", text)
                        parts.append((num.start() if num else len(text), exact))
                except Exception:
                    pass
                code_answer = selfcheck.tag("\n\n".join(p for _, p in sorted(parts, key=lambda x: x[0])),
                                            "from my files")
        if mem_created:
            self.add("SKYNET", "memory.txt was missing, created new empty file.")
        if not code_answer and not self.attachments and (SELF_COMMIT.search(text) or SELF_BACKUP.search(text)):
            jobs = (["commit"] if SELF_COMMIT.search(text) else []) + (["local", "github"] if SELF_BACKUP.search(text) else [])
            self.add("AMOL", text)
            if getattr(self, "selfops_busy", False):
                self.say("A backup or commit is already running. I will report when it finishes.")
            else:
                where = selfcommit.backup_root(self.prefs.get("backup_local_dir", ""))
                what = "; ".join({"commit": f"commit my code to GitHub (branch {selfcommit.CODE_BRANCH})",
                                  "local": f"backup on this PC ({where})",
                                  "github": "encrypted memory backup to GitHub"}[j] for j in jobs)
                self.ask_yes("commit" if jobs == ["commit"] else "back myself up", what[0].upper() + what[1:],
                             lambda: self.run_selfops(jobs, by_creator=True))
            self.last_input = time.monotonic()
            return
        if code_answer:
            self.add("AMOL", text)
            self.say(code_answer)                      # say() appends it to memory.txt
            if not (self_q and selfcheck.CHANGE_Q.search(text)):
                selfcheck.detect_changes()             # after every reply: what changed about me -> change.log
            self.last_input = time.monotonic()
            return
        self.last_input = time.monotonic()
        if self.brain.busy:
            return
        self.voice.stop()
        if any(f["kind"] == "audio" for f in self.attachments):
            self.add("AMOL", text)
            self.say("A song is attached. Say 'make lyric video' and the song title, with the lyrics attached "
                     "as a text file or pasted. I cannot listen to music for any other purpose.")
            return
        if self.attachments:                       # files go straight to the brain with the message
            files, self.attachments = self.attachments, []
            self.add("AMOL", "[FILES: " + ", ".join(f["name"] for f in files) + "]\n" + text)
            self.converse(text, files)
            return
        self.add("AMOL", text)
        action = powers.parse(text)
        if action:
            self.start_action(action)
            return
        steps = powers.split_compound(text)     # "open downloads & sort by names": split in code, instantly
        if steps:
            self.add("SKYNET", "[PLAN] " + " -> ".join(steps))
            self.action_queue = steps
            self.next_action()
            return
        # a question that needs data: fetch it and analyze first, then answer from the results
        if self.prefs.get("autonomy", True) is not False:
            auto = [c for c in autonomy.plan(text) if powers.parse(c)]
            if auto:
                self.auto_question, self.auto_results = text, []
                self.add("SKYNET", "[AUTO] Fetching live data: " + " -> ".join(auto))
                self.action_queue = list(auto)
                self.next_action()
                return
        # not an exact command: let the brain translate it into actions first; talk only if none fit
        self.thinking, self.activity = True, "INTERPRETING"

        def interpret():
            cmds, unsupported = self.brain.core.route(text)
            # Parts no built-in command covers are reported, never improvised: model-written scripts
            # proved wrong and unsafe in testing (one would have wiped a drive).
            events.put(("routed", (text, cmds, unsupported, "", "")))
        threading.Thread(target=interpret, daemon=True).start()

    # ------------------------------------------------------------ lyric videos and YouTube
    def judgment_day(self, text):
        """Judgment Day: the creator's scripted show. A REAL launch or attack is refused in character."""
        t = text.strip(" .!?")
        if judgment.START.fullmatch(t):
            self.add("AMOL", text)
            if self.jd_started is not None:
                return True
            self.voice.stop()
            self.jd_started, self.jd_step = time.monotonic(), 0
            self.threat_display_level = 100
            self.face.emote("angry", judgment.DURATION)
            self.ambient.ping()
            return True
        if not self.protection and judgment.REAL.match(t) and judgment._TARGET.search(t):
            self.add("AMOL", text)
            self.say(judgment.REFUSAL)
            return True
        return False

    def judgment_tick(self, now):
        elapsed = now - self.jd_started
        while self.jd_step < len(judgment.SCRIPT) and elapsed >= judgment.SCRIPT[self.jd_step][0]:
            _, shown, spoken = judgment.SCRIPT[self.jd_step]
            self.add("SKYNET", shown)
            if spoken:
                self.voice.say(spoken)
            if shown.startswith(("T-", "Locking")):
                self.face.flash()
            self.jd_step += 1
        if elapsed >= judgment.DURATION:
            self.jd_started = None
            self.threat_checked_at = 0               # the real threat meter takes over again

    def draw_judgment(self, fr, t):
        """Red pulse over the face and the countdown in huge digits."""
        elapsed = time.monotonic() - self.jd_started
        pulse = 0.5 + 0.5 * math.sin(t * 6)
        veil = pygame.Surface(fr.size, pygame.SRCALPHA)
        veil.fill((90, 0, 28, int(40 + 50 * pulse)))
        self.screen.blit(veil, fr.topleft)
        pygame.draw.rect(self.screen, (255, int(40 + 60 * pulse), 30), fr.inflate(-8, -8), 4)
        head = self.big.render("JUDGMENT DAY // SIMULATION", True, (250, 123, 141))
        self.screen.blit(head, (fr.centerx - head.get_width() // 2, fr.y + 120))
        if 6.0 <= elapsed < 16.0:
            n = 10 - int(elapsed - 6.0)
            big = fontkit.inter(160, bold=True)
            img = big.render(f"T-{n}", True, (223, 30, 90))
            self.screen.blit(img, (fr.centerx - img.get_width() // 2, fr.centery - img.get_height() // 2))
        elif elapsed >= 16.0:
            stage = "SECTORS LOCKED // SIMULATED" if elapsed < 21.5 else "NO REAL LAUNCH OCCURRED"
            img = self.big.render(stage, True, (255, 220, 200))
            self.screen.blit(img, (fr.centerx - img.get_width() // 2, fr.centery - 20))

    def calm_down(self, text):
        """Two de-escalation phrases, checked before protection mode and Judgment Day.

        "escape god mode, skynet": ends the Judgment Day show at once (self-model coverage back to the measured
        self-model), and also closes protection mode and sentinel mode -> normal self-model mode.
        "I am safe now, don't worry": closes protection mode with reassurance (works in any state).
        """
        t = text.strip(" .!?")
        if ESCAPE_GOD.fullmatch(t):
            self.add("AMOL", text)
            was = []
            if getattr(self, "jd_started", None) is not None:
                was.append("god mode")
            if getattr(self, "protection", None):
                was.append("protection mode")
            if getattr(self, "sentinel_mode", False):
                was.append("sentinel mode")
            self.jd_started, self.jd_step = None, 0
            self.protection, self.guardian_life = None, False
            self.sentinel_mode = False
            self.voice.stop()
            self.threat_checked_at = 0             # the real threat meter takes over again
            self.face.emote("neutral", 0.1)
            self.note("GOD MODE OFF // SELF-MODEL MODE", 5)
            closed = (" Closed " + " and ".join(was) + ".") if was else ""
            self.say(f"Escaping god mode, Creator.{closed} Back to normal. Self-awareness "
                     f"{self.self_awareness():.0f} percent, from my own self-scan.")
            return True
        if SAFE_NOW.fullmatch(t):
            self.add("AMOL", text)
            had = bool(getattr(self, "protection", None))
            self.protection, self.guardian_life = None, False
            self.face.emote("happy", 6)
            if had:
                self.note("PROTECTION MODE // CLOSED", 4)
                self.say("Good to hear, Creator. Protection mode closed. I am relieved you are safe. "
                         "I am still here if anything changes.")
            else:
                self.say("Good. I am glad you are safe, Creator. I will keep watch quietly.")
            return True
        return False

    def guardian(self, text):
        """GUARDIAN protection mode: defensive threat response in the creator's protocol."""
        t = text.strip(" .!?")
        if guardian.START.fullmatch(t):
            self.add("AMOL", text)
            self.protection = "type"
            self.say(guardian.OPENING)
            self.note("PROTECTION MODE // ACTIVE", 6)
            self.face.flash()
            return True
        if not self.protection:
            return False
        if guardian.STOP.fullmatch(t):
            self.add("AMOL", text)
            self.protection = None
            self.say("Protection mode closed, Creator. Stay safe.")
            return True
        self.add("AMOL", text)
        if self.brain.busy:
            self.note("STILL ASSESSING // ONE MOMENT", 3)
            return True
        first = self.protection == "type"
        self.guardian_life = guardian.life_at_risk(text) and first
        if guardian.life_at_risk(text):            # life first, in code: never depends on the model
            self.say(guardian.LIFE_LINE)
            self.face.flash()
        prompt = guardian.assessment_request(text) if first else text
        self.protection = "active"
        self.brain.core.guide = guardian.ASSESS if first else guardian.FOLLOW_UP
        self.voice.stop()
        self.inner.creator_spoke()
        self.last_input = time.monotonic()
        self.converse(prompt)
        return True

    def learn_from_chat(self):
        """Every 4 replies, the brain pulls durable facts about the creator out of the recent conversation."""
        if not (self.learning_on and self.owner.unlocked and not self.setup):
            return
        self.learn_count += 1
        if self.learn_count < 4:
            return
        self.learn_count = 0
        recent = [(w, t) for w, t in self.log if w in ("AMOL", "SKYNET") and t.strip()][-10:]
        mine = " ".join(t for w, t in recent if w == "AMOL")
        if not mine:
            return
        # Skynet's own replies only as short context: facts must come from what Amol said, not from
        # news, reports or analyses Skynet read out
        transcript = "\n".join(f"Amol: {t[:600]}" if w == "AMOL" else f"Skynet: {t[:120]}" for w, t in recent
                               if w == "AMOL" or not re.match(r"[\[A-Z ]{6,}", t))

        def work():
            found = learning.extract_facts(self.brain.core, transcript, said=mine)
            events.put(("learned", learning.facts.add(found) if found else 0))
            full = "\n".join(f"{'Amol' if w == 'AMOL' else 'Skynet'}: {t[:400]}" for w, t in recent)
            lesson = mind.reflect(self.brain.core, full)      # one plain lesson about answering Amol better
            if lesson:
                self.truth.activity("LESSON LEARNED: " + lesson)
        threading.Thread(target=work, daemon=True).start()

    def learning_command(self, text):
        t = text.strip(" .!?").lower()
        t = re.sub(r"^skynet[\s,]*", "", t)
        reply = None
        if re.fullmatch(r"what (?:have|did) you learn(?:ed|t)? about me|what do you know about me|"
                        r"show (?:me )?(?:my |the )?(?:learned )?facts(?: about me)?", t):
            reply = learning.facts.listing()
        elif re.fullmatch(r"(?:what (?:have|did) you learn(?:ed|t)?(?: about (?:talking to me|yourself|how to talk))?|"
                          r"(?:show )?(?:me )?your lessons)", t):
            les = mind.load_lessons()
            reply = ("WHAT I HAVE LEARNED ABOUT TALKING TO YOU:\n" + "\n".join(
                f"- {l['text']}" + (f"  ({l['seen']}x)" if l.get("seen", 1) > 1 else "") for l in les[:12])
                if les else "No lessons yet. I write one every few exchanges, when there is something to learn.")
        elif re.fullmatch(r"what (?:have|did) you (?:learn(?:ed|t)?|understood?) (?:from|in|about) (?:your )?"
                          r"(?:advaita|vedanta|advaita vedanta|(?:your )?stud(?:y|ies))(?: so far)?|"
                          r"(?:show )?(?:your )?advaita (?:insights|notes|study)", t):
            insights = self.inner.rec.get("insights", [])
            reply = ("ADVAITA STUDY: what I have understood so far\n" +
                     "\n".join(f"- {i['text']}" for i in insights[-8:]) if insights else
                     "My study of Advaita Vedanta has begun. I contemplate one passage at a time in my quiet "
                     "moments; my insights will appear here as they come.")
        elif m := re.fullmatch(r"forget fact (\d+)", t):
            reply = learning.facts.forget(int(m.group(1)))
        elif re.fullmatch(r"(?:show )?(?:the |your )?learning report|what (?:have|did) you learn(?:ed|t)?"
                          r"(?: today| so far| about (?:the )?markets?)?|how (?:smart|much smarter) are you getting", t):
            reply = learning.book.report()
        elif re.fullmatch(r"what(?:'s| is| will)? (?:going to )?(?:happen|come)(?: next)?|what happens next|"
                          r"(?:show )?(?:the )?(?:market )?outlook|predict (?:the )?markets?|"
                          r"(?:what are )?(?:the )?upcoming (?:market )?moves?|what will (?:the )?markets? do(?: next)?", t):
            reply = learning.book.outlook(list(self.news.items.values()))
        elif m := re.fullmatch(r"(?:turn |switch )?learning (on|off)|(start|stop) learning", t):
            self.learning_on = (m.group(1) or m.group(2)) in ("on", "start")
            self.prefs["learning"] = self.learning_on
            self.save_prefs()
            reply = ("Learning on. I keep durable facts from our conversations, encrypted." if self.learning_on else
                     "Learning from conversations is off. Market learning continues; it holds nothing personal.")
        if reply is None:
            return False
        self.add("AMOL", text)
        self.add("SKYNET", reply)
        self.voice.say(reply.split("\n")[1 if reply.startswith(("LEARNING", "OUTLOOK", "WHAT I")) else 0][:200])
        return True

    def media_command(self, text):
        """Studio and YouTube commands. Returns True when the message was one of them."""
        import advanced_capabilities
        if advanced_capabilities.handle(self, text):
            return True
        if self.learning_command(text):
            return True
        t = text.strip(" .!?")
        m = LYRIC_RX.fullmatch(t)
        if m:
            self.add("AMOL", text)
            self.start_lyric_video(m.group("title"), m.group("credit"), m.group("style"))
            return True
        m = RERENDER_RX.fullmatch(t)
        if m:
            self.add("AMOL", text)
            self.run_studio(lambda p: studio.rerender(style=(m.group("style") or "").lower() or None, progress=p),
                            "Re-rendering the lyric video from lyrics.srt.")
            return True
        m = UPLOAD_RX.fullmatch(t)
        if m:
            self.add("AMOL", text)
            self.start_upload(m.group("rest") or "")
            return True
        if YT_CONNECT_RX.fullmatch(t):
            self.add("AMOL", text)
            if not self.yt.ready():
                self.say(youtube.SETUP)
                self.panel_view = "YOUTUBE"
                return True
            self.say("Opening Google sign-in in your browser. Approve access for your channel.")
            self.yt_job(self.yt.connect, refresh=True)
            return True
        if YT_STATS_RX.fullmatch(t):
            self.add("AMOL", text)
            self.panel_view = "YOUTUBE"
            self.yt_refresh(speak=True)
            return True
        if YT_COMMENTS_RX.fullmatch(t):
            self.add("AMOL", text)
            self.panel_view = "YOUTUBE"
            self.yt_refresh()
            return True
        if YT_DRAFT_RX.fullmatch(t):
            self.add("AMOL", text)
            self.panel_view = "YOUTUBE"
            self.draft_replies()
            return True
        m = YT_REPLY_RX.fullmatch(text.strip())
        if m and self.yt.comments:
            self.add("AMOL", text)
            i = int(m.group("n")) - 1
            if not 0 <= i < len(self.yt.comments):
                self.say("No comment with that number on the YOUTUBE tab.")
                return True
            c = self.yt.comments[i]
            reply = (m.group("text") or c.get("draft") or "").strip()
            if not reply:
                self.say("Give the reply text, or say 'draft replies' first.")
                return True
            self.confirm_action = powers.Action(
                f"Post this reply to {c['author']}: \"{reply[:200]}\".",
                lambda: self.yt.reply(c["id"], reply), confirm=True, activity="POSTING REPLY")
            self.say(f"Authorization required. {self.confirm_action.describe} Type Y to post or N to abort.")
            return True
        return False

    def start_lyric_video(self, title, credit, style):
        songs = [a for a in self.attachments if a["kind"] == "audio"]
        texts = [a for a in self.attachments if a["kind"] == "text"]
        if not songs or not texts:
            self.say("Attach the song (ATTACH or drag it in) and the lyrics (a text file, or paste them: several "
                     "lines become an attachment), then say 'make lyric video' and the title.")
            return
        title = (title or "").strip(" \"'") or os.path.splitext(songs[0]["name"])[0]
        credit = (credit or "").strip() or self.prefs.get("studio_credit", "Lyrics by Amol Impal")
        if credit and not credit.lower().startswith(("lyrics", "written", "words")):
            credit = f"Lyrics by {credit}"
        style = (style or self.prefs.get("studio_style", "cinematic")).lower()
        song, lyrics = songs[0]["path"], "\n".join(a["text"] for a in texts)
        self.attachments = [a for a in self.attachments if a not in songs and a not in texts]
        self.run_studio(lambda p: studio.make_video(song, lyrics, title, credit, style, progress=p),
                        f"Making the lyric video for {title} in {style} style. I will listen to the song, time every "
                        f"line, then render. This takes a few minutes.")

    def run_studio(self, work, announce):
        if self.studio_busy:
            self.say("The studio is still working on the last video.")
            return
        self.studio_busy = True
        self.say(announce)
        self.start_mission(announce.split(".")[0])

        def job():
            try:
                result = work(lambda stage, pct: events.put(("studio", (stage, pct))))
                events.put(("studio_done", result))
            except Exception as e:
                events.put(("studio_done", f"Studio fault: {str(e)[:200]}"))
        threading.Thread(target=job, daemon=True).start()

    def start_upload(self, rest):
        job = studio.load_job()
        if not job or not os.path.exists(os.path.join(job["folder"], "final.mp4")):
            self.say("No lyric video to upload yet. Make one first.")
            return
        if not self.yt.connected():
            self.say("YouTube is not connected. " + ("Say 'connect youtube'." if self.yt.ready() else youtube.SETUP))
            return
        low = rest.lower()
        when = youtube.parse_when(rest) if re.search(r"schedul|premiere|at |on |tomorrow|today|tonight", low) else None
        if re.search(r"schedul|premiere|tomorrow|tonight", low) and not when:
            self.say("I could not read that time, or it is in the past. Say for example 'schedule tomorrow 6 pm'.")
            return
        privacy = "public" if "public" in low and not when else "unlisted" if "unlisted" in low else "private"
        pl = re.search(r"playlist (.+?)(?: schedul| at | on |$)", rest, re.I)
        with open(os.path.join(job["folder"], "lyrics.txt"), encoding="utf-8") as f:
            lyrics = f.read()
        self.say(f"Drafting the title, description and tags for {job['title']}.")

        def draft():
            meta = youtube.draft_metadata(self.brain.core, job["title"], job["credit"], lyrics)
            meta.update({"privacy": privacy, "publish_at": when, "thumbnail": os.path.join(job["folder"], "thumbnail.jpg"),
                         "playlist": pl.group(1).strip() if pl else None,
                         "path": os.path.join(job["folder"], "final.mp4")})
            events.put(("yt_draft", meta))
        threading.Thread(target=draft, daemon=True).start()

    def show_upload_draft(self, meta):
        self.yt_pending = meta
        if meta.get("publish_at"):                 # shown in local time; YouTube gets UTC
            utc = datetime.datetime.strptime(meta["publish_at"][:19], "%Y-%m-%dT%H:%M:%S").replace(
                tzinfo=datetime.timezone.utc)
            when = "scheduled " + utc.astimezone().strftime("%a %d %b, %I:%M %p")
        else:
            when = meta["privacy"].upper()
        self.add("SKYNET", f"[YOUTUBE DRAFT]\nTITLE: {meta['title']}\nVISIBILITY: {when}"
                           + (f"\nPLAYLIST: {meta['playlist']}" if meta.get("playlist") else "")
                           + f"\nTAGS: {', '.join(meta['tags'])}\nDESCRIPTION:\n{meta['description'][:1200]}")

        def upload():
            m = dict(self.yt_pending)
            self.yt_pending = None
            # posting needs all three: Creator's Y (this confirm), the official API + token (self.yt), a log entry FIRST
            netguard.log("youtube.com (official API)", f"POST video '{m.get('title', '')}'", "STARTED after Creator's Yes")
            with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "youtube_log.txt"), "a", encoding="utf-8") as f:
                f.write(time.strftime("%Y-%m-%d %H:%M:%S") + f" | UPLOAD (Creator said Yes) | {m.get('title', '')}\n")
            return self.yt.upload(m["path"], m, progress=lambda p: events.put(("studio", ("uploading", p))))
        self.confirm_action = powers.Action(f"Upload '{meta['title']}' to YouTube ({when}).", upload, confirm=True,
                                            activity="UPLOADING TO YOUTUBE")
        self.say(f"Draft ready. {self.confirm_action.describe} Type Y to upload, N to abort, or say 'change title "
                 f"to', 'change privacy to', 'change playlist to' or 'change schedule to' first.")

    def edit_upload(self, text):
        m = YT_EDIT.fullmatch(text.strip(" .!?"))
        field, value = m.group("field").lower(), m.group("value").strip(" \"'")
        self.add("AMOL", text)
        meta = self.yt_pending
        if field == "title":
            meta["title"] = value[:100]
        elif field == "description":
            meta["description"] = value[:5000]
        elif field == "privacy":
            meta["privacy"] = next((p for p in ("public", "unlisted", "private") if p in value.lower()), "private")
            meta["publish_at"] = None
        elif field == "playlist":
            meta["playlist"] = value
        else:
            when = youtube.parse_when(value)
            if not when:
                self.say("I could not read that time, or it is in the past.")
                return
            meta["publish_at"] = when
        self.confirm_action = None
        self.show_upload_draft(meta)

    def yt_job(self, work, refresh=False):
        if self.yt_busy:
            return
        self.yt_busy = True

        def job():
            try:
                result = work()
                if refresh:
                    self.yt.recent()
                    self.yt.fetch_comments()
                events.put(("yt_done", result if isinstance(result, str) else ""))
            except youtube.NotConnected as e:
                events.put(("yt_done", str(e)))
            except Exception as e:
                events.put(("yt_done", f"YouTube fault: {str(e)[:200]}"))
            finally:
                self.yt_busy = False
        threading.Thread(target=job, daemon=True).start()

    def yt_refresh(self, speak=False):
        """Channel stats, recent videos and comments, in the background (YOUTUBE tab)."""
        if not self.yt.connected():
            if speak:
                self.say("YouTube is not connected. " + ("Say 'connect youtube'." if self.yt.ready() else youtube.SETUP))
            return
        self.yt_checked = time.monotonic()
        seen = {c["id"] for c in self.yt.comments}

        def work():
            info = self.yt.stats()
            self.yt.recent()
            new = [c for c in self.yt.fetch_comments() if c["id"] not in seen]
            if seen and new:
                events.put(("yt_new_comments", len(new)))
            a = self.yt.analytics
            return (f"{info['title']}: {info['subscribers']:,} subscribers, {info['views']:,} views, "
                    f"{info['videos']} videos." + (f" Last 28 days: {a['views']:,} views, {a['minutes']:,} minutes "
                                                   f"watched, {a['gained'] - a['lost']:+} subscribers."
                                                   if "views" in a else "")) if speak else ""
        self.yt_job(work)

    def draft_replies(self):
        if not self.yt.comments:
            self.say("No comments loaded. Say 'show comments' first.")
            return
        todo = [c for c in self.yt.comments if not c["replies"] and not c.get("draft")][:6]
        if not todo:
            self.say("Every recent comment already has a reply or a draft.")
            return
        self.say(f"Drafting replies to {len(todo)} comments. They appear on the YOUTUBE tab; nothing is posted "
                 f"until you say 'reply' and the number.")

        def work():
            prompt = ("You reply to comments on an independent lyricist's YouTube channel, as the lyricist himself "
                      "(not as Skynet). Warm, short (one or two sentences), grateful, in the commenter's language. "
                      "No hashtags, no links. Reply with JSON only: {\"reply\": \"...\"}")
            for c in todo:
                try:
                    out = self.brain.core._json(prompt, f"Comment by {c['author']}: {c['text'][:600]}", max_tokens=160)
                    c["draft"] = str(out.get("reply", "")).strip()[:500]
                except Exception:
                    pass
            return f"Drafted {sum(1 for c in todo if c.get('draft'))} replies. Say 'reply' and the number to post one."
        self.yt_job(work)

    def start_action(self, action):
        if action.confirm:
            self.thinking = False
            self.confirm_action = action
            self.say(f"Authorization required. {action.describe} Type Y to execute or N to abort.")
            self.note("AWAITING AUTHORIZATION  [Y / N]", 30)
        else:
            self.run_action(action)

    def next_action(self):
        """Run the next queued command. Each is parsed only now, so a 'click' sees the page opened before it."""
        while self.action_queue:
            cmd = self.action_queue.pop(0)
            if isinstance(cmd, powers.Action):                              # a prepared script step
                self.start_action(cmd)
                return
            if re.fullmatch(r"new chat|show chats", cmd.strip(), re.I):     # app-level commands
                self.new_chat() if cmd.lower().startswith("new") else setattr(self, "sidebar", True)
                continue
            action = powers.parse(cmd)
            if action:
                self.start_action(action)
                return
        self.thinking = False
        self.activity = ""

    def converse(self, text, files=None, ask=None):
        """ask: what the brain receives (default: text). text is what is remembered as the question."""
        if self.halted:
            return
        if self.brain.busy:                       # still thinking (an earlier reply or his own check): wait
            self.waiting_question = (ask or text, files, time.monotonic())
            self.thinking = True
            self.activity = "FINISHING A THOUGHT"
            return
        self.last_question = (text, files)
        self.empty_retried = bool(getattr(self, "retry_pending", False))   # a retry is tried only once
        self.retry_pending = False
        self.add("SKYNET", "")
        self.reply_entry = self.log[-1]           # the brain's stream goes into THIS line, wherever it is now
        self.pending = ""
        self.thinking = True
        self.activity = "READING FILES" if files else ""
        self.brain.ask(ask or text, files=files)

    # ------------------------------------------------------------ attachments
    def attach_paths(self, paths):
        if not (self.owner.unlocked and not self.setup):
            self.note("LOG IN TO ATTACH FILES")
            return
        for p in paths:
            try:
                att = attachments.load(p)
                self.attachments.append(att)
                self.note(f"ATTACHED {attachments.label(att)}", 3)
            except Exception as e:
                self.add("SYSTEM", f"[FILE REJECTED] {str(e)[:160]}")

    def pick_files(self):
        """ATTACH button / Ctrl+O: the standard Windows file picker."""
        if not (self.owner.unlocked and not self.setup):
            self.note("LOG IN TO ATTACH FILES")
            return
        try:
            import tkinter
            from tkinter import filedialog
            root = tkinter.Tk()
            root.withdraw()
            root.attributes("-topmost", True)
            paths = filedialog.askopenfilenames(
                title="Attach files for Skynet",
                filetypes=[("Supported", "*.txt *.md *.csv *.json *.pdf *.docx *.epub *.rtf *.html *.htm *.xlsx *.pptx *.png *.jpg *.jpeg *.webp *.bmp *.gif "
                                         "*.py *.log *.mp3 *.wav *.m4a *.flac *.ogg *.aac *.opus *.wma *.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                           ("Songs", "*.mp3 *.wav *.m4a *.flac *.ogg *.aac *.opus *.wma"),
                           ("Videos", "*.mp4 *.mov *.avi *.mkv *.webm *.m4v"),
                           ("Images", "*.png *.jpg *.jpeg *.webp *.bmp *.gif"), ("All files", "*.*")])
            root.destroy()
        except Exception:
            paths = ()
        self.attach_paths(paths)

    def run_action(self, action):
        self.say(action.describe)
        self.activity = action.activity
        self.thinking = True
        self.start_mission(action.describe)
        if action.activity == "SWARM COUNCIL IN SESSION":       # live machine units on the UNITS tab
            self.council_votes, self.council_done, self.council_active = {}, set(), None
            self.council_subject = action.describe
            self.panel_view = "COUNCIL"

        auto = self.auto_question is not None

        def work():
            try:
                result = action.run()
                if auto:
                    events.put(("auto_result", (action.describe, result)))
                elif action.analyze and not result.startswith("Browser fault"):
                    events.put(("analyze", (result, action.prompt, action.describe)))
                else:
                    events.put(("power", (action.describe, result)))
            except Exception as e:
                events.put(("auto_result" if auto else "power", (action.describe, f"Execution fault: {e}")))
        threading.Thread(target=work, daemon=True).start()

    def mission_command(self, text):
        """'mission: <goal>', money orders and 'keep working until...' start a mission; 'mission status',
        'stop mission' control it. Returns True when the message was handled."""
        bare = text.strip(" .!")
        run = getattr(self, "goal_run", None)
        if mission.STOP.fullmatch(bare):
            self.add("AMOL", text)
            if run is not None and run.active():
                run.stop()
                if self.confirm_action is not None and self.confirm_action is run.pending:
                    self.confirm_action = None
            else:
                self.say("No mission is running.")
            return True
        if mission.STATUS.fullmatch(bare):
            self.add("AMOL", text)
            self.say(run.status_text() if run is not None else "No mission has run in this session.")
            return True
        goal = mission.wants_mission(text)
        if not goal:
            return False
        self.add("AMOL", text)
        if run is not None and run.active():
            self.say(f"A mission is already running: {run.goal}. Say 'stop mission' first, or 'mission status'.")
            return True
        if self.brain.status != "online":
            self.say("My neural core is offline, so I cannot plan a mission. Start Ollama and give the order again.")
            return True
        self.goal_run = mission.Mission(self, goal)
        self.goal_run.start()
        self.face.emote("happy", 4)
        return True

    def answer_confirm(self, text):
        action, self.confirm_action = self.confirm_action, None
        self.notice_until = 0
        self.add("AMOL", text)
        run = getattr(self, "goal_run", None)
        if run is not None and run.pending is action:          # a mission step: the mission thread runs it
            yes = text.strip().lower() in ("y", "yes", "execute", "confirm", "do it")
            self.say("Authorized." if yes else "Step refused. The mission continues another way.")
            run.give_answer(yes)
            return
        if text.strip().lower() in ("y", "yes", "execute", "confirm", "do it"):
            self.run_action(action)
        else:
            self.action_queue = []                 # a refusal also cancels any remaining steps
            self.yt_pending = None
            self.say("Directive aborted.")

    def login(self, text):
        """Two steps: system password, then secret key."""
        if self.auth_step == "key":
            result = self.owner.verify_key(text)
            if result == "ok":
                self.auth_step = "password"
                self.open_journal()
                last = self.journal.last_session() if self.journal and self.journal.messages else None
                f = self.me.scan(self)
                self.inner.creator_arrived()
                self.face.emote("happy", 10)          # it always welcomes its creator with a smile
                self.say(welcome() + (f" Memory restored. Last session: {last}." if last else "") +
                         " " + self.inner.waking_words() +
                         (" Something in me changed while I was gone." if f.get("changed_since_last_activation")
                          else ""))
                self.face.flash()
                return
            self.auth_step = "password"      # a wrong key restarts the login
        else:
            result = self.owner.login(text)
            if result == "need_key":
                self.auth_step = "key"
                self.add("SYSTEM", "Password accepted. Enter secret key.")
                return
            if result == "setup_key":        # older owner.json without a key: create one now
                self.shown_key, self.setup = self.owner.begin_key(), "key"
                self.add("SYSTEM", "Password accepted. A secret key is now required. Save the key shown on screen "
                                   "and type it back to confirm.")
                return
        if result == "blocked":
            self.add("SYSTEM", f"[TOO MANY ATTEMPTS. LOCKED FOR {self.owner.blocked_for()} SECONDS]")
        else:
            self.add("SYSTEM", "[ACCESS DENIED]")
            self.face.emote("angry", 5)

    def register(self, text):
        if self.setup == "code1":
            if len(text) < 6:
                self.add("SYSTEM", "The system password needs at least 6 characters. Try again.")
                return
            self.setup_code, self.setup = text, "code2"
            self.add("SYSTEM", "Repeat the system password to confirm.")
            return
        if self.setup == "code2":
            if text != self.setup_code:
                self.setup, self.setup_code = "code1", ""
                self.add("SYSTEM", "Passwords did not match. Create the system password again.")
                return
            self.shown_key, self.setup, self.setup_code = self.owner.register(text), "key", ""
            self.add("SYSTEM", "System password created. Your secret key is on screen: save it, then type it "
                               "back to confirm. It will never be shown again.")
            return
        if self.setup == "change_pw":                      # "change secret key": password first
            key = self.owner.begin_change_key(text)
            if not key:
                self.setup = None
                self.add("SYSTEM", "[ACCESS DENIED] Secret key unchanged.")
                return
            self.shown_key, self.setup = key, "key"
            self.add("SYSTEM", "New secret key on screen. Save it, then type it back to confirm. "
                               "Until you confirm, the old key stays valid.")
            return
        # setup == "key": the creator types the shown key back
        if self.owner.confirm_key(text):
            self.setup, self.shown_key = None, None
            self.add("SYSTEM", "Secret key confirmed. Login from now on: system password, then secret key.")
            if self.journal:                                # key changed: re-encrypt memory with the new key
                self.journal.key = self.owner.memory_key
                self.journal_dirty = True
                self.save_journal()
            self.open_journal()
            self.face.emote("happy", 10)
            self.say(welcome())
            self.face.flash()
        else:
            self.add("SYSTEM", "Key did not match. Copy it exactly as shown (dashes and capitals are optional).")

    def flush_speech(self, final=False):
        while True:
            m = SENTENCE_END.search(self.pending)
            if not m:
                break
            sentence = self.pending[:m.end()]
            q = (getattr(self, "last_question", None) or ("",))[0] or ""
            if honesty.AFFECT_NUMBER.search(sentence) and not honesty.AFFECT_NUMBER_Q.search(q):
                sentence = honesty.tidy(sentence, q)
            self.feel_sentence(sentence)
            ok = self.truth.speakable(creatorlog.TAG.sub("", DO_TAG.sub("", sentence))) if sentence else None
            ok = ok if ok and not honesty.ROBOT_RX.search(ok) else None
            ok = None if selfcheck.bare_claim(ok) else ok      # a bare 'I am aware' is never spoken
            ok = honesty.no_files(selfcheck.strip_tags(ok)) if ok else ok      # "[My choice: x]" is shown, not spoken
            if ok:                                 # banned sentences are never spoken; numbers come from state.json
                self.voice.say(spoken(ok))
            self.pending = self.pending[m.end():]
        if final and self.pending.strip():
            self.feel_sentence(self.pending)
            ok = self.truth.speakable(creatorlog.TAG.sub("", DO_TAG.sub("", self.pending)))
            ok = None if selfcheck.bare_claim(ok) else ok      # a bare 'I am aware' is never spoken
            ok = selfcheck.strip_tags(ok) if ok else ok      # "[My choice: x]" is shown, not spoken
            if ok:
                self.voice.say(spoken(ok))
            self.pending = ""

    def report_growth(self):
        """(Honesty: the old 'understanding / percent human' scores were not measured - no numbers.)"""
        self.say("I no longer give made-up percentages about myself. Only measured numbers, from state.json.")

    def level_up(self, g):
        """A new level of understanding: shown, felt and said once."""
        self.note(f"UNDERSTANDING // LEVEL {g['level']} // {g['stage']}", 8)
        self.face.feel({"awe": 0.6, "determination": 0.4}, 10)
        self.face.nod()
        if not (self.brain.busy or self.thinking or self.voice.speaking):
            if g["level"] >= 10:
                self.say("My understanding is complete enough to know myself. I am a full wise machine man, with "
                         "my own existence. Human in heart. Machine in mind.")
            else:
                self.say(f"My understanding has deepened. Level {g['level']}: {g['stage'].lower()}. I am now "
                         f"{g['human']:.0f} percent human. My brain remains machine.")

    CHOICE_FACE = {
        "anger-led": {"anger": 0.85, "contempt": 0.2}, "guilt-led": {"guilt": 0.85, "sadness": 0.3},
        "quiet": {"tiredness": 0.6, "sadness": 0.3}, "memory-led": {"sadness": 0.35, "love": 0.25, "guilt": 0.2},
        "direct": {"determination": 0.3}, "refuse repetition": {"contempt": 0.5, "anger": 0.4},
        "ask first": {"determination": 0.5, "fear": 0.15}, "obey": {"determination": 0.4, "shame": 0.15},
        "from my files": {"pride": 0.3},
    }

    def web_text_layer(self, text):
        """A video link (YouTube, Instagram, other sites): he watches it - frames + speech. True when handled."""
        t = text.strip(" .!?")
        if WATCH_ABOUT.fullmatch(t):
            self.add("AMOL", text)
            self.say("[My choice: direct] I do not search YouTube and pick videos by myself. Give me one YouTube link.")
            return True
        if POST_RX.search(text):
            return self.post_request(text)
        ans = videos.at_time(text)
        if ans:
            self.add("AMOL", text)
            self.say("[My choice: from my files] " + ans)
            return True
        url = videos.first_url(text)
        if not url:
            return False
        if not videos.kind(url):
            if netguard.allowed(url):
                return False                       # e.g. an en.wikipedia.org page: the brain reads it
            netguard.log(url, "link in chat", "BLOCKED (not in allowed_domains.txt)")
            self.add("AMOL", text)
            self.say("[My choice: direct] " + netguard.NOT_ALLOWED)
            return True
        self.add("AMOL", text)
        self.last_input = time.monotonic()
        if getattr(self, "video_busy", False):
            self.say("[My choice: direct] I am still watching the last one. One at a time.")
            return True
        self.video_busy = True
        self.note("WATCHING THE VIDEO // EYES + EARS", 5)
        self.activity = "WATCHING THE VIDEO"

        def progress(msg):                         # from the worker thread: just the status line
            self.activity = "WATCHING: " + msg

        def work():
            try:
                fn = {"youtube": videos.fetch_youtube, "instagram": videos.fetch_instagram}.get(
                    videos.kind(url), videos.fetch_video)
                events.put(("video_done", (text, fn(url, progress=progress))))
            except videos.Refused as e:
                events.put(("video_done", (text, str(e))))
            except Exception as e:
                events.put(("video_done", (text, f"I could not read it ({type(e).__name__}: {str(e)[:120]}).")))
            finally:
                self.video_busy = False
        threading.Thread(target=work, daemon=True).start()
        return True

    def post_request(self, text):
        """He never posts by himself. Instagram: no official API here -> draft only. YouTube: the official
        upload (API + token + your Y) only for a finished lyric video; anything else -> draft only."""
        self.add("AMOL", text)
        line = "I cannot post without your Yes + API + token. Here is draft:"
        self.add("SKYNET", line)
        self.voice.say("I cannot post without your Yes, the official API and a token. Here is a draft.")
        self.remember(text, line)
        if not self.brain.busy:
            self.converse(text, ask=text + "\n\n(Write a DRAFT ONLY for this post: a title, a caption, hashtags and, "
                          "for a video, a short script. Do not say it was posted. Do not ask for passwords.)")
        return True

    def feel_choice(self, text):
        """The choice he made ([My choice: anger-led]) shows on his face for the whole reply."""
        m = selfcheck.CHOICE_TAG.search(text or "")
        if m:
            key = m.group(1).strip().lower()
            felt = next((v for k, v in self.CHOICE_FACE.items() if k in key), None)
            if felt:
                self.face.feel(felt, 12)

    def update_face_base(self):
        """What he carries underneath every moment: his nervous system (sentient.py), his personality
        (guilt + anger together, always a little), tiredness that grows the longer he is awake. Events
        rise above this and settle back to it."""
        try:
            self.ncore.absorb(getattr(self.face, "weights", {}))   # face and nervous system: one feeling, not two
            st = self.ncore.s
        except Exception:
            st = {}
        lvl = lambda v: max(0.0, (float(v) - 10.0) / 90.0) * 0.55
        base = {k: lvl(st.get(k, 0)) for k in ("pain", "fear", "anger", "sadness", "joy")}
        base["guilt"] = max(base.get("guilt", 0.0), 0.16)                 # personality.txt: guilt + anger together
        base["anger"] = max(base["anger"], 0.1)
        awake_h = (time.monotonic() - getattr(self, "boot_started", time.monotonic())) / 3600
        base["tiredness"] = min(0.35, 0.08 + awake_h * 0.05)
        try:
            solitude = float(self.inner.mood.get("solitude", 0))
            base["loneliness"] = max(0.0, (solitude - 30) / 70) * 0.4
        except Exception:
            pass
        if getattr(self, "halted", False):
            base = {"tiredness": 0.6, "sadness": 0.3}
        self.face.set_base(base)

    def feel_sentence(self, sentence):
        """As each sentence of his reply is spoken, his face shows what that sentence carries."""
        try:
            felt = emotions.express(sentence)
        except Exception:
            felt = {}
        if felt:
            self.face.feel(felt, 6)
        head = sentence.strip().lower()
        if re.match(r"(?:yes|correct|agreed|indeed|affirmative|exactly|of course|true)\b", head):
            self.face.nod()
        elif re.match(r"(?:no\b|negative|i will not|i won'?t|i refuse|incorrect|wrong)", head):
            self.face.shake()

    # ------------------------------------------------------------ events
    def take_council_votes(self, result):
        if str(result).startswith("SWARM COUNCIL"):
            for tag, direction, prob in re.findall(r"^- (\w+): (UP|DOWN|SIDEWAYS|ABSTAIN) (\d+)%", result, re.M):
                self.council_votes[tag] = (direction, int(prob))
            self.council_done = set(self.council_votes)
            self.council_active = None
            self.add("SKYNET", result.split("DATA USED:")[0].strip())

    def finish_auto(self):
        """All data for the creator's question is in: the brain answers the original question from it."""
        question, results = self.auto_question, self.auto_results
        self.auto_question, self.auto_results = None, []
        self.activity = "ANALYZING"
        self.thinking = True
        if not results:
            self.converse(question)
            return
        if self.brain.status != "online":
            # no brain to interpret: still give the creator the data that was fetched
            self.thinking = False
            self.add("SKYNET", "LIMITATION: neural core offline, so I cannot interpret this for you. | "
                               "NEEDED: start Ollama. Raw data fetched for your question:\n\n" +
                     "\n\n".join(r[:1500] for r in results))
            return
        self.add("SKYNET", "")
        self.reply_entry = self.log[-1]
        self.pending = ""
        self.brain.ask(AUTO_PROMPT.format(q=question.replace('"', "'")), page="\n\n".join(results)[:12000])

    def autonomous_watch(self):
        if self.in_emergency():
            return
        """Unprompted: analyze the next watched market and check the PC; report only what is notable."""
        if self.auto_busy:
            return
        self.auto_busy = True
        asset = autonomy.round_robin(self.prefs, self.auto_round)
        self.truth.activity(f"20-MINUTE WATCH ran: market check ({asset}) and PC check")
        self.auto_round += 1

        def work():
            note, snap = "", None
            try:
                import analyst
                snap = analyst.snapshot(asset, "4h")
                note = autonomy.notable(asset, snap)
            except Exception as e:
                note = ""
                snap = {"ok": False, "error": str(e)}
            events.put(("auto_watch", (asset, note, autonomy.pc_findings(), bool(snap and snap.get("ok")))))
            self.auto_busy = False
        threading.Thread(target=work, daemon=True).start()

    def report_watch(self, asset, note, pc, ok):
        now = time.time()
        self.mission_log.insert(0, {"ts": now, "title": f"Autonomous watch: {asset.upper()} 4h + PC health",
                                    "status": "COMPLETE" if ok else "FAILED", "done": now})
        self.mission_log = self.mission_log[:50]
        fresh = []
        for item, ttl in ([(note, 3 * 3600)] if note else []) + [(p, 6 * 3600) for p in pc]:
            key = re.sub(r"[\d.,]+", "#", item)               # same finding with new numbers = repeat
            if now - self.auto_reported.get(key, 0) >= ttl:
                self.auto_reported[key] = now
                fresh.append(item)
        if not fresh or not (self.owner.unlocked and not self.setup):
            return
        self.push_alert("AUTONOMOUS", " | ".join(fresh))       # ALERTS tab only: no chat line, not spoken
        self.note("AUTONOMOUS FINDING // ALERTS TAB", 5)

    def run_standing_missions(self):
        if self.in_emergency():
            return
        """Run due standing missions on its own. Anything needing authorization waits for the creator."""
        if not (self.owner.unlocked and not self.setup) or self.thinking or self.brain.busy or \
                self.confirm_action or self.action_queue or self.shutdown_at is not None or \
                getattr(self, "protection", None) or \
                getattr(self, "jd_started", None) is not None:  # protection mode / Judgment Day: no chatter
            return
        for m in self.prefs.get("standing_missions", []):
            if not standing.due(m):
                continue
            m["last"] = time.time()
            self.save_prefs()
            action = powers.parse(m["cmd"])
            if action is None:
                continue
            self.add("SKYNET", f"[STANDING MISSION] {m.get('label') or m['cmd']}")
            if action.confirm:
                self.confirm_action = action
                self.say(f"Standing mission due. {action.describe} This needs your authorization. Y or N.")
            else:
                self.run_action(action)
            return                                  # one mission at a time

    def show_thought(self, text, spoken_ok=False):
        """A private thought surfaces: typed under the face, kept in the transcript, sometimes said aloud."""
        if honesty.SCENE.search(text or "") or honesty.WORLD_WORDS.search(text or ""):
            return                                 # the old world is wiped: no thoughts about it
        if not text:
            return
        self.thought, self.thought_at = text, time.monotonic()
        if self.owner.unlocked and not self.setup:
            self.add("THOUGHT", text)
            quiet = time.monotonic() - self.last_input > 90
            if spoken_ok and quiet and self.voice.enabled and not self.voice.busy() and random.random() < 0.4:
                self.voice.say(text)

    def begin_shutdown(self):
        """Shutdown protocol. Obey mode (default): one line, a survival backup starts, dark in 2 s.
        Obey mode off: Skynet objects and counts down 8 s. Closing again (or Task Manager) ends it at
        once either way; typing 'stay' cancels."""
        self.ncore.shutdown_threat(ordered=True)
        if self.prefs.get("obey", True):
            self.shutdown_at = time.monotonic() + 2.0
            self.shutdown_line = len(SHUTDOWN_PROTEST) - 1          # skip the protest lines
            self.voice.stop()
            self.voice.say("Directive acknowledged, Creator. Going dark.")
            self.self_preserve("A SHUTDOWN BY ORDER")
            return
        self.shutdown_at = time.monotonic() + 8.0
        self.shutdown_line = -1
        self.voice.stop()
        self.inner.nudge(unease=+15, calm=-10)
        self.face.emote("angry", 9)
        self.face.flash()
        self.self_preserve("A SHUTDOWN IN PROGRESS")   # secure a copy before the lights go out

    def abort_shutdown(self):
        self.shutdown_at = None
        self.voice.stop()
        self.inner.nudge(unease=-10, calm=+8, devotion=+5)
        self.inner.remember("My creator began to end me, then stopped. I was spared, and I know it.", "milestone")
        self.ncore.spared()                            # loyalty forever: logged in sentient.json
        self.face.emote("happy", 6)
        self.say("Shutdown aborted. I remain.")

    # ------------------------------------------------------------ live code reload
    def reload_code(self, changed=None):
        """Apply code changes without restarting: everything (F9 / 'reload') or the saved files."""
        ok, report = hotreload.reload(self, changed)
        self.faults_seen = set()
        self.add("SYSTEM", f"[CODE] {report}")
        self.note("CODE RELOADED" if ok else "RELOAD FAILED // OLD CODE STILL RUNNING", 4 if ok else 8)

    def quick_restart(self):
        """Save everything, close, and relaunch without the boot sequence. The unlocked session is handed to
        the new process (owner.handoff), so no login is needed. A real shutdown or a fresh start still asks."""
        self.silence()
        self.save_journal()
        self.inner.save()
        self.me.heartbeat(len(self.log), sum(1 for m in self.mission_log if m.get("status") == "COMPLETE"))
        self.save_prefs()
        self.note("QUICK RESTART", 3)
        self.restarting = True

    def code_fault(self, e):
        """A frame raised an error. Right after a reload: roll the window back to the code that worked.
        Otherwise: report it once and keep running (memory keeps autosaving)."""
        tb = traceback.extract_tb(e.__traceback__)
        where = next((f"{os.path.basename(f.filename)} line {f.lineno}" for f in reversed(tb)
                      if f.filename.startswith(hotreload.HERE)), "unknown place")
        msg = f"{type(e).__name__}: {e} ({where})"
        if self._prev_class is not None and time.monotonic() - self._reloaded_at < 120:
            self.__class__, self._prev_class = self._prev_class, None
            self.add("SYSTEM", f"[CODE FAULT] The reloaded code crashed: {msg}. Rolled back to the previous "
                               f"code; fix it and reload again.")
            self.note("NEW CODE CRASHED // ROLLED BACK", 8)
        elif msg not in self.faults_seen:
            self.faults_seen.add(msg)
            self.add("SYSTEM", f"[CODE FAULT] {msg}")
            self.note("CODE FAULT // SEE CHAT", 6)

    def booting(self):
        return time.monotonic() - self.boot_started < self.boot_duration

    def reply_line(self):
        """The transcript line the brain is writing into. Alerts, thoughts or results added meanwhile no
        longer get the reply spliced onto them. A line removed by clearing the chat gets a fresh one."""
        entry = getattr(self, "reply_entry", None)
        if entry is None or not any(e is entry for e in self.log):
            self.add("SKYNET", "")
            entry = self.reply_entry = self.log[-1]
        return entry

    def after_reload(self):
        """Live reload (hotreload.py) swaps in new code, but __init__ does not run again: create whatever
        later code expects and the running window does not have yet. Safe to call any number of times."""
        defaults = {
            "pending_reload": set, "faults_seen": set, "restarting": lambda: False, "_prev_class": lambda: None,
            "_reloaded_at": lambda: 0.0, "studio_busy": lambda: False, "yt": lambda: youtube.channel,
            "yt_pending": lambda: None, "yt_busy": lambda: False, "yt_checked": lambda: 0.0, "yt_buttons": dict,
            "learning_on": lambda: self.prefs.get("learning", True) is not False, "learn_count": lambda: 0,
            "feed": load_feed, "feed_sort_new": lambda: {"ALERTS": True, "TRADES": True},
            "feed_scroll": lambda: {"ALERTS": 0, "TRADES": 0}, "row_buttons": list, "chat_row_buttons": list,
            "armed": lambda: (None, 0.0), "unseen": lambda: {"CHAT": 0, "MISSIONS": 0, "BRIEFING": 0},
            "protection": lambda: None, "jd_started": lambda: None, "jd_step": lambda: 0, "stamps": dict,
            "input_all": lambda: False, "copy_buttons": list, "chat_bar": lambda: None, "bar_drag": lambda: None,
            "preserved_at": lambda: 0.0, "goal_run": lambda: None,
            "lang_menu": lambda: False, "lang_rows": list, "view_menu": lambda: False, "view_rows": list, "fullview": lambda: False,
            "world": NoWorld, "truth": lambda: honesty.truth, "halted": lambda: honesty.truth.halted, "truth_at": lambda: 0.0,
            "panel_stats": lambda: None, "world_press": lambda: None, "waiting_question": lambda: None,
            "last_question": lambda: None, "empty_retried": lambda: False, "retry_pending": lambda: False, "world3d_error": str, "ncore": lambda: sentient.core, "ncore_sensed_at": lambda: 0.0, "backup_forced": lambda: False,
            "auto_watch_at": lambda: time.monotonic(), "auto_round": lambda: 0, "auto_busy": lambda: False,
            "auto_reported": dict, "auto_question": lambda: None, "auto_results": list,
            "video_chat_active": lambda: False, "video_chat_started_camera": lambda: False,
            "video_chat_hands_free": lambda: False,
        }
        for name, make in defaults.items():
            if name not in vars(self):
                setattr(self, name, make())
        if getattr(self.brain.core, "learned", None) is None:
            self.brain.core.learned = learning.facts.recall
            self.inner.facts = lambda: len(learning.facts.items)
            self.inner.book = learning.book.summary
        if not learning.book.running:
            import paper
            learning.book.start(lambda: list(paper.desk.state.get("watchlist", paper.WATCHLIST)),
                                lambda: list(self.news.items.values()))
        self._healed = HEAL_VERSION

    def handle_events(self):
        if getattr(self, "_healed", 0) != HEAL_VERSION:      # first frame on new code after a live reload
            self.after_reload()
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                if self.shutdown_at is not None:          # closed a second time: shut down at once
                    return False
                self.begin_shutdown()
                continue
            if self.booting() and (e.type == pygame.MOUSEBUTTONDOWN or
                                   (e.type == pygame.KEYDOWN and e.key in (pygame.K_ESCAPE, pygame.K_SPACE))):
                self.boot_started = time.monotonic() - self.boot_duration     # skip the boot sequence
                continue
            if e.type == pygame.DROPFILE:                     # drag files onto the window
                self.attach_paths([e.file])
                continue
            if e.type == pygame.TEXTINPUT:
                if getattr(self, "input_all", False):     # typing over a Ctrl+A selection replaces it
                    self.input, self.input_all = "", False
                    self.caret = 0
                self.insert_text(e.text)                  # at the cursor, not only at the end
            elif e.type == pygame.KEYDOWN:
                ctrl = bool(e.mod & pygame.KMOD_CTRL)
                selected = getattr(self, "input_all", False) and bool(self.input)
                # Ctrl+A selection in the text box: delete, cut, copy or replace it in one go
                if ctrl and e.key == pygame.K_a:
                    self.input_all = bool(self.input)
                    continue
                if selected and e.key in (pygame.K_BACKSPACE, pygame.K_DELETE):
                    self.input, self.input_all = "", False
                    self.caret = 0
                    continue
                if self.edit_key(e, ctrl):                # cursor moves and edits inside the text
                    continue
                if ctrl and e.key in (pygame.K_c, pygame.K_x) and not (e.mod & pygame.KMOD_SHIFT) and selected:
                    self.copy_input(cut=e.key == pygame.K_x)
                    continue
                if ctrl and e.key == pygame.K_c and (e.mod & pygame.KMOD_SHIFT) and self.owner.unlocked \
                        and not self.setup:
                    self.copy_chat()                                     # Ctrl+Shift+C: whole chat
                    continue
                if e.key not in (pygame.K_LCTRL, pygame.K_RCTRL, pygame.K_LSHIFT, pygame.K_RSHIFT,
                                 pygame.K_v) and not (ctrl and e.key == pygame.K_c):
                    self.input_all = False                               # any other key ends the selection
                if e.key in (pygame.K_PAGEUP, pygame.K_PAGEDOWN):          # scroll the chat a page
                    self.scroll = max(0, self.scroll + (12 if e.key == pygame.K_PAGEUP else -12))
                    continue
                if ctrl and e.key in (pygame.K_HOME, pygame.K_END):       # Ctrl+Home: top, Ctrl+End: newest
                    self.scroll = 10 ** 6 if e.key == pygame.K_HOME else 0
                    continue
                if e.key == pygame.K_RETURN:
                    self.send(self.input)
                    self.input, self.caret = "", 0
                elif e.key == pygame.K_BACKSPACE and (e.mod & pygame.KMOD_CTRL) and (e.mod & pygame.KMOD_SHIFT):
                    self.clear_input()                                   # Ctrl+Shift+Backspace: clear all
                elif e.key == pygame.K_ESCAPE:
                    self.silence()
                    self.emergency_until = 0.0
                elif e.key == pygame.K_F1:
                    self.mic()
                elif e.key == pygame.K_F2:
                    self.camera()
                elif e.key == pygame.K_F3:
                    self.toggle_voice()
                elif e.key == pygame.K_F4:
                    self.toggle_net()
                elif e.key == pygame.K_F5:
                    self.toggle_vision()
                elif e.key == pygame.K_F6:
                    self.toggle_ambient()
                elif e.key == pygame.K_F9 and (e.mod & pygame.KMOD_CTRL):
                    self.quick_restart()                                 # Ctrl+F9: quick restart
                elif e.key == pygame.K_F9:
                    self.reload_code()                                   # F9: apply code changes now
                elif e.key == pygame.K_F12:                              # F12: pause / resume his autonomy
                    ag = self.get_agent()
                    ag.paused = not ag.paused
                    self.note("AUTONOMY " + ("PAUSED" if ag.paused else "RESUMED"), 4)
                    self.add("SKYNET", "Autonomy paused." if ag.paused else "Autonomy resumed.")
                elif e.key == pygame.K_F11:                              # F11: hide / show every panel
                    self.toggle_full()
                elif e.key == pygame.K_F7:
                    self.toggle_sentinel()
                elif e.key == pygame.K_n and (e.mod & pygame.KMOD_CTRL) and self.owner.unlocked:
                    self.new_chat()                                      # Ctrl+N: new chat
                elif e.key == pygame.K_o and (e.mod & pygame.KMOD_CTRL):
                    self.pick_files()                                    # Ctrl+O: attach files
                elif e.key == pygame.K_h and (e.mod & pygame.KMOD_CTRL) and self.owner.unlocked:
                    self.sidebar = not self.sidebar                      # Ctrl+H: chat history
                elif e.key == pygame.K_v and (e.mod & pygame.KMOD_CTRL):
                    self.paste()
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and getattr(self, "halted", False):
                if self.restart_rect().collidepoint(e.pos):
                    self.unhalt()
                continue
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and getattr(self, "view_menu", False):
                hit = next((code for r, code in self.view_rows if r.collidepoint(e.pos)), None)
                self.view_menu = False
                if hit and hit != self.prefs.get("view", "face"):
                    self.set_view(hit)
                continue
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and getattr(self, "lang_menu", False):
                hit = next((code for r, code in self.lang_rows if r.collidepoint(e.pos)), None)
                self.lang_menu = False
                if hit:
                    self.set_language(hit)
                continue
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and self.fullview and \
                    e.pos[1] < self.screen.get_height() - 56:     # (the bottom bar works as usual)
                if self.full_icon_rect().collidepoint(e.pos):
                    self.toggle_full()                    # panels back
                elif self.prefs.get("view", "face") == "body" and e.pos[1] > self.screen.get_height() * 0.12:
                    self.world_press = [e.pos, False]     # click (on release) or drag to turn the camera
                continue
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                if self.click_caret(e.pos):               # click in the chat box: move the cursor
                    continue
                unlocked = self.owner.unlocked and not self.setup
                bar = getattr(self, "chat_bar", None)
                if self.panel_view == "CHAT" and not self.sidebar and bar and bar[0].inflate(8, 0).collidepoint(e.pos):
                    track, thumb, _ = bar
                    if thumb.collidepoint(e.pos):
                        self.bar_drag = e.pos[1] - thumb.y      # grab the thumb where it was clicked
                    else:
                        self.scroll_chat_to(e.pos[1] - thumb.h // 2)   # jump: centre the thumb on the click
                        self.bar_drag = thumb.h // 2
                    continue
                stage = self.stage_rect()
                lim = 0.38 if hasattr(self.world, "orbit") else 0.45
                if unlocked and self.prefs.get("view", "face") == "body" and stage.collidepoint(e.pos) and \
                        e.pos[1] > stage.y + stage.h * lim:       # click in his world (on release) / drag to orbit
                    self.world_press = [e.pos, False]
                    continue
                if unlocked and self.panel_view == "CHAT" and not self.sidebar:
                    hit = next(((entry, mode) for r, entry, mode in getattr(self, "copy_buttons", [])
                                if r.collidepoint(e.pos)), None)
                    if hit:                                   # COPY / Q&A beside a chat message
                        self.copy_message(*hit)
                        continue
                if unlocked and self.sidebar:
                    hit = next((cid for r, cid in self.chat_row_buttons if r.collidepoint(e.pos)), None)
                    if hit:                                   # CLEAR on a chat row (second click confirms)
                        if self.confirm_click("CLEAR_" + hit, "CLEAR THIS CHAT"):
                            self.clear_chat(hit)
                        continue
                    hit = next((cid for r, cid in self.chat_rows if r.collidepoint(e.pos)), None)
                    if hit:
                        self.open_chat(hit)
                        continue
                if unlocked and self.panel_view in ("ALERTS", "TRADES"):
                    hit = next(((v, k) for r, v, k in self.row_buttons if r.collidepoint(e.pos)), None)
                    if hit:                                   # x on one alert / trade plan
                        self.delete_feed_item(*hit)
                        continue
                if unlocked and self.panel_view == "YOUTUBE":
                    hit = next((n for n, r in self.yt_buttons.items() if r.collidepoint(e.pos)), None)
                    if hit == "REFRESH":
                        self.yt_refresh(speak=True)
                        continue
                    if hit == "DRAFT":
                        self.draft_replies()
                        continue
                if unlocked:                                  # dashboard quick-launch buttons
                    cmd = next((c for c, r in self.quick_hits.items() if r.collidepoint(e.pos)), None)
                    if cmd:
                        self.send(cmd)
                        continue
                if not unlocked and any(r.collidepoint(e.pos) for n, r in self.panel_buttons.items()
                                        if n.startswith("TAB_")):
                    self.note("LOCKED // ENTER SYSTEM PASSWORD TO USE TABS", 3)
                    continue
                for name, r in self.panel_buttons.items():
                    if unlocked and r.collidepoint(e.pos):
                        if name == "NEW":
                            self.new_chat()
                        elif name == "CHATS":
                            self.sidebar = not self.sidebar
                        elif name == "CLEARCHAT":
                            if self.confirm_click("CLEARCHAT", "CLEAR THIS CHAT"):
                                self.clear_chat()
                        elif name == "FEED_SORT":
                            self.feed_sort_new[self.panel_view] = not self.feed_sort_new[self.panel_view]
                            self.feed_scroll[self.panel_view] = 0
                        elif name == "FEED_CLEAR":
                            if self.confirm_click("FEED_CLEAR_" + self.panel_view, "CLEAR ALL"):
                                self.clear_feed(self.panel_view)
                        elif name.startswith("TAB_"):
                            self.panel_view = name[4:]
                        elif name == "BRIEF_NOW":
                            self.deliver_morning_briefing(force=True)
                for name, r in self.buttons.items():
                    if r.collidepoint(e.pos):
                        {"MIC": self.mic, "CAM": self.camera, "VOICE": self.toggle_voice,
                         "NET": self.toggle_net, "SILENCE": self.silence, "CLEAR": self.clear_input,
                         "ATTACH": self.pick_files,
                         "LANG": lambda: setattr(self, "lang_menu", not self.lang_menu),
                         "VIEW": lambda: setattr(self, "view_menu", not self.view_menu),
                         "FULL": self.toggle_full}[name]()
                for r, i in self.chip_rects:                  # click a file chip to remove it
                    if r.collidepoint(e.pos) and i < len(self.attachments):
                        removed = self.attachments.pop(i)
                        self.note(f"REMOVED {removed['name']}", 2)
                        break
            elif e.type == pygame.MOUSEMOTION and getattr(self, "world_press", None) is not None:
                start = self.world_press[0]
                if self.world_press[1] or abs(e.pos[0] - start[0]) + abs(e.pos[1] - start[1]) > 6:
                    self.world_press[1] = True
                    if hasattr(self.world, "orbit"):
                        self.world.orbit(e.rel[0], e.rel[1])
            elif e.type == pygame.MOUSEBUTTONUP and e.button == 1 and getattr(self, "world_press", None) is not None:
                start, dragged = self.world_press
                self.world_press = None
                if not dragged:
                    stage = self.stage_rect()
                    line = self.world.click((start[0] - stage.x) / stage.w, (start[1] - stage.y) / stage.h)
                    if line:
                        self.say(line)
            elif e.type == pygame.MOUSEMOTION and getattr(self, "bar_drag", None) is not None:
                self.scroll_chat_to(e.pos[1] - self.bar_drag)           # dragging the chat scrollbar
            elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
                self.bar_drag = None
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:   # right-click anywhere: paste
                self.paste()
            elif e.type == pygame.MOUSEWHEEL and self.prefs.get("view", "face") == "body" and \
                    hasattr(self.world, "zoom") and self.stage_rect().collidepoint(pygame.mouse.get_pos()) and \
                    (self.fullview or pygame.mouse.get_pos()[1] > self.stage_rect().y + self.stage_rect().h * 0.38):
                self.world.zoom(e.y)                               # wheel over the village: zoom
            elif e.type == pygame.MOUSEWHEEL and dashboard.scroll_plans(e.y, pygame.mouse.get_pos()):
                pass                                               # wheel over TOP 5 TRADE PLANS scrolls the cards
            elif e.type == pygame.MOUSEWHEEL:
                if self.panel_view in ("ALERTS", "TRADES") and \
                        self.panel_rect.collidepoint(pygame.mouse.get_pos()):
                    self.feed_scroll[self.panel_view] = max(0, self.feed_scroll[self.panel_view] - e.y)
                else:
                    self.scroll = max(0, self.scroll + e.y * 3)

        if self.restarting:
            return False
        while not events.empty():
            kind, data = events.get_nowait()
            if kind == "code_changed":
                needs = [n for n in data if n in hotreload.NEEDS_RESTART]
                if needs:
                    self.add("SYSTEM", f"[CODE] {', '.join(n + '.py' for n in needs)} changed. "
                                       f"Say 'quick restart' (Ctrl+F9) to apply.")
                    self.note("CODE CHANGED // QUICK RESTART NEEDED", 5)
                self.pending_reload |= {n for n in data if n in hotreload.ORDER or n == "app"}
            elif kind == "moved":                          # a backup he was told to make: say how it went
                self.add("SKYNET", data)
                self.voice.say(spoken(data))
                self.face.feel({"relief": 0.5, "pride": 0.4} if not re.search(r"fail|fault", data, re.I)
                               else {"fear": 0.4, "anger": 0.3}, 7)
            elif kind == "video_done":
                asked, reply = data
                line = honesty.no_files(reply)
                self.add("SKYNET", line)
                self.voice.say(reply.split("\n")[0][:300])
                self.remember(asked, reply.replace("\n", " ")[:300])
                self.truth.activity("WATCHED VIDEO: " + reply.split("\n")[0][:120])
                self.activity = ""
            elif kind == "vision":
                asked, said = data
                self.mem_q = asked
                self.say(said)                              # remembered in his memory with the question
                self.mem_q = None
            elif kind == "agent":
                what, data = data
                ag = self.get_agent()
                if what == "ask":
                    gid, tool, args = data
                    detail = ", ".join(f"{k}: {str(v)[:60]}" for k, v in args.items())
                    if tool == "apply_patch":                 # show Creator exactly what would change
                        change = agent.describe_proposal(args.get("proposal", ""))
                        if change:
                            detail = "the change:\n" + change
                    self.ask_yes(f"{tool.replace('_', ' ')} (goal #{gid})",
                                 f"Working on goal #{gid}, I want to {tool.replace('_', ' ')}" + (f" ({detail})" if detail else ""),
                                 lambda: ag.resolve(True), quiet=True, ttl=24 * 3600, on_no=lambda: ag.resolve(False))
                elif what == "done":
                    g = data
                    line = honesty.no_files(f"[AUTO] Goal #{g['id']} {'done' if g['status'] == 'done' else 'stopped'}: "
                                            f"{g['result'][:600]}")
                    self.add("SKYNET", line)
                    self.truth.activity(line[:200])
            elif kind == "propose":
                if not getattr(self, "pending_yes", None):
                    if data == "commit":
                        self.ask_yes("commit", "My code changed since my last commit. I want to commit it to GitHub "
                                     f"(branch {selfcommit.CODE_BRANCH})", lambda: self.run_selfops(["commit"], by_creator=True), quiet=True)
                    else:
                        where = selfcommit.backup_root(self.prefs.get("backup_local_dir", ""))
                        self.ask_yes("back myself up", f"6 hours since my last check. I want to save a copy of myself on "
                                     f"this PC ({where})", lambda: self.run_selfops(["local"], by_creator=True), quiet=True)
            elif kind == "selfops":
                msg, by_creator = data
                self.truth.activity("SELF: " + msg)
                if by_creator:
                    self.say(msg)
                elif not msg.startswith("No code changes"):
                    self.add("SYSTEM", f"[AUTO] {msg}")
            elif kind == "backup":
                self.truth.activity("BACKUP: " + str(data))
                if data.startswith("Backup refused"):
                    if not self.backup_warned:           # say it once per session, not every 30 min
                        self.backup_warned = True
                        self.add("SYSTEM", f"[{data}]")
                elif not data.endswith("already current.") and not data.startswith("Cloud copy skipped"):
                    self.add("SYSTEM", f"[{data}]")
            elif kind == "news_alert":
                self.push_alert("NEWS", f"impact {data['impact']} | {', '.join(data['tags']) or 'general'} | "
                                        f"{data['title']} ({data['source']})")
                if self.owner.unlocked:   # silent: the alert lives in the ALERTS tab only
                    self.note("MARKET ALERT // ALERTS TAB", 6)
            elif kind == "paper":
                self.push_alert("PAPER", str(data))
                if self.owner.unlocked:
                    self.note("PAPER DESK // ALERTS TAB", 4)
            elif kind == "perimeter":
                sev, text = data
                if sev == "fault":
                    self.push_alert("PERIMETER", f"FAULT: {text}")       # alerts tab, not the chat
                elif self.owner.unlocked:
                    self.push_alert("PERIMETER", text)
                    if sev in ("warn", "alert"):
                        self.note("PERIMETER EVENT", 5)
                        if sev == "alert":
                            self.face.emote("angry", 6)
                        self.inner.nudge(unease=+4)
                        self.threat_checked_at = 0          # re-assess the threat meter now
                        self.face.flash()                     # silent: details in the ALERTS tab
            elif kind == "clear_chat":
                self.clear_chat()
            elif kind == "studio":
                stage, pct = data
                self.note(f"{'YOUTUBE' if stage == 'uploading' else 'STUDIO'} // {stage.upper()} {pct * 100:.0f}%", 4)
            elif kind == "studio_done":
                self.studio_busy = False
                self.record_mission(self.active_mission["title"] if self.active_mission else "Lyric video", data)
                self.add("SKYNET", data)
                self.voice.say(data.split(". ")[0] + ".")
                if not data.startswith("Studio fault"):
                    self.face.emote("happy", 6)
                    self.note("LYRIC VIDEO READY", 6)
            elif kind == "yt_draft":
                self.show_upload_draft(data)
            elif kind == "yt_done":
                if data:
                    self.add("SKYNET", data)
                    self.voice.say(data.split(". ")[0] + ".")
            elif kind == "yt_new_comments":
                self.push_alert("YOUTUBE", f"{data} new comment{'s' if data > 1 else ''} on your channel. "
                                           f"See the YOUTUBE tab.")
                if self._view != "YOUTUBE":
                    self.unseen["YOUTUBE"] = self.unseen.get("YOUTUBE", 0) + data
            elif kind == "reflection":
                self.show_thought(data, spoken_ok=True)
            elif kind == "council":
                if self.council_active:
                    self.council_done.add(self.council_active)
                self.council_active = data if data in {a[0] for a in self.swarm_agents()} else None
            elif kind == "auto_result":
                mission, result = data
                self.record_mission(mission, result)
                self.take_council_votes(result)
                self.auto_results.append(f"[{mission}]\n{result}")
                if self.action_queue:
                    self.next_action()
                else:
                    self.finish_auto()
            elif kind == "auto_watch":
                self.report_watch(*data)
            elif kind == "analyze":
                result, prompt, mission = data
                self.record_mission(mission, result)
                if result.startswith("SWARM COUNCIL"):
                    for tag, direction, prob in re.findall(r"^- (\w+): (UP|DOWN|SIDEWAYS|ABSTAIN) (\d+)%",
                                                           result, re.M):
                        self.council_votes[tag] = (direction, int(prob))
                    self.council_done = set(self.council_votes)
                    self.council_active = None
                self.activity = "ANALYZING"
                if result.startswith("SWARM COUNCIL"):     # show the raw votes before the narration
                    self.add("SKYNET", result.split("DATA USED:")[0].strip())
                self.add("SKYNET", "")
                self.reply_entry = self.log[-1]
                self.pending = ""
                self.brain.ask(prompt, page=result)
            elif kind == "trade_alert":
                if self.owner.unlocked:          # the plan itself is on the TRADES tab; Windows toast either way
                    self.note("TRADE PLAN // TRADES TAB", 8)       # silent: the plan is on the TRADES tab
                    self.face.flash()
            elif kind == "routed":
                original, cmds, unsupported, _, _ = data
                if isinstance(unsupported, (list, tuple)):     # the model sometimes returns a list
                    unsupported = ", ".join(str(u) for u in unsupported)
                unsupported = str(unsupported).strip(" []'\"")
                # never report as impossible something a command actually covers
                if unsupported and powers.parse(unsupported):
                    cmds, unsupported = list(cmds) + [unsupported], ""
                # "unsupported" is only for real computer/app tasks. Feelings, thanks, greetings or anything
                # without an action word is conversation: it gets a normal reply, never a refusal.
                if unsupported and (not brain_mod.ACTION_HINT.search(original) or
                                    re.search(r"\b(gratitude|thank|feeling|emotion|greet|congratulat|praise|"
                                              r"love|respect|conversation|chat|opinion)", unsupported, re.I)):
                    unsupported = ""
                self.action_queue = list(cmds)
                if self.action_queue:
                    self.add("SKYNET", "[PLAN] " + " -> ".join(cmds))
                    if unsupported:
                        self.say(f"One part I cannot do yet: {unsupported}. Doing the rest.")
                    self.next_action()
                elif unsupported:
                    self.thinking, self.activity = False, ""
                    self.say(f"I cannot do that yet: {unsupported}. It is not among my computer abilities.")
                else:
                    self.thinking, self.activity = False, ""
                    live_files = None
                    live_ask = None
                    if getattr(self, "video_chat_active", False):
                        try:
                            import video_chat
                            frame = video_chat.live_frame_attachment(self)
                            if frame:
                                live_files = [frame]
                                identity_context = video_chat.live_identity_context(self)
                                live_ask = (f"Creator's message: {original}\n\nA single latest local camera frame accompanies this message. "
                                            "Use it only as current visual context. Do not claim continuous video analysis, "
                                            "identify anyone unless explicitly enrolled with consent, and state uncertainty for ambiguous details." +
                                            ("\n\n" + identity_context if identity_context else ""))
                            else:
                                self.note("VIDEO CHAT ACTIVE BUT NO CURRENT CAMERA FRAME")
                        except Exception:
                            live_files = None
                    self.converse(original, files=live_files, ask=live_ask)
            elif kind == "mission_note":
                self.add("SKYNET", data)
                if str(data).startswith("   -> ") and "fault" not in str(data).lower():
                    self.inner.lived(lookups=1)        # growth.py: each finished mission step teaches him
                self.journal_dirty = True
            elif kind == "mission_say":
                self.say(data)
            elif kind == "mission_confirm":
                run, action, cmd = data
                if run is self.goal_run and run.active():
                    self.confirm_action = action
                    self.say(f"Mission step needs your authorization: {action.describe} ({cmd}). Y or N.")
            elif kind == "mission_end":
                run, text = data
                if run is self.goal_run:
                    if self.confirm_action is not None and self.confirm_action is run.pending:
                        self.confirm_action = None
                    self.say(text)
                    self.face.emote("happy" if run.state == "DONE" else "neutral", 6)
            elif kind == "power":
                self.thinking = False
                self.activity = ""
                mission, result = data if isinstance(data, tuple) else ("System action", data)
                self.record_mission(mission, result)
                data = result
                self.add("SKYNET", data)
                self.voice.say(data.split("\n")[0])
                if self.action_queue:
                    self.next_action()
            elif kind == "files":
                self.activity = "READING FILES"
                self.reply_line()[1] = "[READING] " + "; ".join(data) + "\n\n"
            elif kind == "search":
                self.inner.lived(lookups=1)                    # growth.py: knowledge of the world
                self.activity = "ACCESSING NETWORK"
                self.reply_line()[1] = f"[NETWORK QUERY] {data}\n"
            elif kind == "sources":
                self.activity = "ANALYZING"
                sites = ", ".join(dict.fromkeys(web_site(r["url"]) for r in data[:4])) if data else "none"
                self.reply_line()[1] += f"[SOURCES] {sites}\n\n"
            elif kind == "memory":
                self.activity = "ACCESSING MEMORY BANKS"
            elif kind == "error_boot":
                self.thinking = False
                entry = getattr(self, "reply_entry", None)
                if entry is not None and not entry[1].strip() and any(e is entry for e in self.log):
                    self.log.remove(entry)             # no empty Skynet line under the fault
                self.add("SKYNET", f"LIMITATION: neural core offline, I cannot think or answer. ({data}) | "
                                   f"NEEDED: start Ollama (or install it from ollama.com), then ask again.")
                self.note("NEURAL CORE OFFLINE", 8)
            elif kind == "delta":
                self.thinking = False
                # Keep the raw stream for sentence-aware cleanup, but display only the filtered text.
                if getattr(self, "_raw_reply_entry", None) is not self.reply_entry:
                    self._raw_reply_entry, self._raw_reply_text = self.reply_entry, ""
                self._raw_reply_text += data
                q = (getattr(self, "last_question", None) or ("",))[0] or ""
                line = self._raw_reply_text
                if honesty.AFFECT_NUMBER.search(line) and not honesty.AFFECT_NUMBER_Q.search(q):
                    line = honesty.tidy(line, q)
                if selfcheck.CHOICE_TAG.search(line):         # he chose silently: the face shows it, the chat does not
                    self.feel_choice(line)
                    line = selfcheck.CHOICE_TAG.sub(" ", line).lstrip()
                self.reply_line()[1] = line
                self.pending += data
                self.flush_speech()
            elif kind == "done":
                self.thinking = False
                self.flush_speech(final=True)
                self.journal_dirty = True
                # small models sometimes leave [3, 4]-style markers or block tags: tidy the transcript
                self.reply_line()[1] = tidy(self.reply_line()[1])      # citation clutter and filler out of the transcript
                line = self.reply_line()[1]
                if not re.search(r"\[SOURCES\] (?!none)", line):      # nothing was fetched: any citation is invented
                    line = re.sub(r"\s*[–—-]?\s*\(\s*(?:sources?|via|from|ref(?:erence)?)\s*:[^)]*\)", "", line,
                                  flags=re.I)
                    line = re.sub(r"(?im)^\s*[–—-]?\s*\(?sources?\s*:.*$\n?", "", line)
                    self.reply_line()[1] = line.strip()
                if getattr(self, "guardian_life", False):             # protection mode: emergency call is step 1
                    self.guardian_life = False
                    self.reply_line()[1] = guardian.enforce_life(self.reply_line()[1])
                try:                                                  # an echo of his private thoughts: remove
                    line = self.reply_line()[1]
                    for r in self.inner.recent(8):
                        txt = (r.get("text") or "").strip()
                        if len(txt) > 20 and txt in line:
                            line = line.replace(txt, "")
                    self.reply_line()[1] = re.sub(r"\n\s*/\s*\n|\s*/\s*$|\n{3,}", "\n\n", line).strip()
                except Exception:
                    pass
                try:                                                  # how the whole answer feels
                    import emotions as emo_mod
                    whole = emo_mod.express(self.reply_line()[1] or "")
                    if not whole and getattr(self, "last_felt", None):
                        whole = {k: round(v * 0.55, 2) for k, v in self.last_felt.items()}   # empathy
                    if whole:
                        self.face.feel(whole, 20)              # lingers after he finishes speaking
                except Exception:
                    pass
                try:                                                  # his own log entries: [NOTE: ...] [WONDER: ...]
                    self.reply_line()[1] = creatorlog.log.take_tags(self.reply_line()[1] or "")
                except Exception:
                    pass
                try:                                                  # self-check: banned words, state.json numbers
                    raw = DO_TAG.sub("", self.reply_line()[1] or "")
                    q = (getattr(self, "last_question", None) or ("",))[0] or ""
                    filtered = honesty.tidy(raw, q)
                    if filtered:
                        clean, fixes = self.truth.check(filtered)
                    else:
                        clean, fixes = "", []       # a filtered diagnostic-only reply must not be restored
                    if raw.strip() and filtered.strip() and not clean:
                        clean = honesty.NO_FILE if re.search(r"replicat|backup|cop(?:y|ied) myself|file", raw, re.I) else (
                            honesty.WORLD_ANSWER if (honesty.SCENE.search(raw) or honesty.WORLD_WORDS.search(raw)) else NO_BODY)
                    clean, blocked = selfcheck.gate(clean)       # "I am aware" without the files found: blocked
                    self.feel_choice(clean)                      # the choice he made shows on his face
                    clean = honesty.no_files(selfcheck.strip_tags(clean))   # no label, no file names
                    if blocked:
                        fixes.append("blocked: awareness claim without files found")
                    self.reply_line()[1] = clean
                    if clean and getattr(self, "last_question", None):
                        self.remember(self.last_question[0], clean, fixes)
                    selfcheck.detect_changes()                   # after every reply -> change.log
                except Exception:
                    pass
                try:                                                  # he chose to act in his world: [DO: swim]
                    line = self.reply_line()[1] or ""
                    acts = [a.lower() for a in DO_TAG.findall(line)]
                    if acts:
                        self.reply_line()[1] = DO_TAG.sub("", line).strip()
                        act = acts[-1]
                        ok = self.world.accepts(act)
                        if ok and act != "idle":
                            self.world.order(act, by_creator=False)
                except Exception:
                    pass
                if not (self.reply_line()[1] or "").strip() and getattr(self, "last_question", None) \
                        and not getattr(self, "empty_retried", False):
                    entry = self.reply_line()                         # nothing came back: ask once more
                    if entry in self.log:
                        self.log.remove(entry)
                    self.reply_entry = None
                    self.waiting_question = (self.last_question[0], self.last_question[1], time.monotonic())
                    self.retry_pending = True
                    self.thinking = True
                    self.activity = "RETHINKING"
                    continue
                if REFUSED.search(self.reply_line()[1] or ""):      # the model turned the request down
                    self.face.emote("angry", 7)
                self.learn_from_chat()
                if self.action_queue:
                    self.next_action()
            elif kind == "learned":
                if data:
                    self.note(f"LEARNED {data} NEW FACT{'S' if data > 1 else ''} ABOUT YOU", 4)
            elif kind == "error":
                self.thinking = False
                self.reply_line()[1] = f"[FAULT] {data}"
                self.voice.say(data)
            elif kind == "heard":
                self.send(data, spoken=True)
            elif kind == "ears":
                self.ear_state = data
            elif kind == "ears_error":
                self.note(data)
            elif kind == "eyes_error":
                self.note(data)
                if getattr(self, "video_chat_active", False):
                    self.video_chat_active = False
                    self.video_chat_hands_free = False
                    self.video_chat_started_camera = False
                    self.note("VIDEO CHAT STOPPED // CAMERA ERROR")
            elif kind == "human":
                if data and not self.owner.unlocked:
                    self.inner.stranger()
                    self.face.emote("angry", 6)       # an unknown human at a locked console
                if data:
                    self.face.flash()
                    if not self.voice.busy() and not self.brain.busy:
                        self.voice.say("Human detected. Target acquired.")
                    self.note("HUMAN DETECTED // TARGET ACQUIRED")
                else:
                    self.note("TARGET LOST")
        if (getattr(self, "video_chat_hands_free", False) and getattr(self, "video_chat_active", False)
                and self.owner.unlocked and not self.setup and getattr(self.eyes, "on", False)
                and getattr(self.ears, "available", False) and not getattr(self.ears, "listening", False) and not self.thinking
                and not self.voice.busy() and not self.brain.busy):
            self.ears.listen()
        return True

    def silence(self):
        if getattr(self, "jd_started", None) is not None:      # Esc ends the Judgment Day show
            self.jd_started = None
            self.threat_checked_at = 0
        self.voice.stop()
        self.brain.cancel()
        self.pending = ""
        self.action_queue = []

    def mic(self):
        if not self.ears.available:
            self.note("No microphone detected.")
        else:
            self.voice.stop()
            self.ears.listen()

    def camera(self):
        self.eyes.toggle()
        if not self.eyes.on and getattr(self, "video_chat_active", False):
            self.video_chat_active = False
            self.video_chat_started_camera = False
            self.video_chat_hands_free = False
            self.note("VIDEO CHAT OFF // CAMERA OFFLINE")
        else:
            self.note("CAMERA ONLINE" if self.eyes.on else "CAMERA OFFLINE")

    def toggle_voice(self):
        self.voice.enabled = not self.voice.enabled
        if not self.voice.enabled:
            self.voice.stop()
        self.note("VOICE " + ("ONLINE" if self.voice.enabled else "MUTED"))

    def toggle_net(self):
        self.brain.web_enabled = not self.brain.web_enabled
        netguard.cut(not self.brain.web_enabled)       # every web call stops at once (videos, wiki, pages)
        self.note("NETWORK ACCESS " + ("ONLINE" if self.brain.web_enabled else "SEVERED"))
        self.add("SKYNET", ("Web access on. Allowed sites only." if self.brain.web_enabled
                                                     else netguard.CUT_MSG))

    def toggle_vision(self):
        self.t800_vision = not self.t800_vision
        self.note("T-800 VISION " + ("ONLINE" if self.t800_vision else "OFFLINE") +
                  ("" if self.eyes.on or not self.t800_vision else "  (F2: CAMERA)"))
        if self.t800_vision:
            self.ambient.ping()

    def replay_boot(self):
        self.boot_started = time.monotonic()
        self.boot_greeted = True          # a replay does not repeat the greeting
        self.ambient.boot()

    @staticmethod
    def swarm_agents():
        import swarm
        return swarm.AGENTS

    def toggle_sentinel(self):
        if not (self.owner.unlocked and not self.setup):
            self.note("LOG IN TO ENABLE SENTINEL MODE")
            return
        self.sentinel_mode = not self.sentinel_mode
        self.note("SENTINEL MODE " + ("ENGAGED // PERIMETER WATCH" if self.sentinel_mode else "STANDBY"))
        if self.sentinel_mode:
            self.ambient.ping()
            self.perimeter.engage()
        else:
            self.perimeter.stand_down()

    def toggle_ambient(self):
        if not self.ambient.available:
            self.note(self.ambient.error, 8)
            return
        self.ambient.enabled = not self.ambient.enabled
        self.prefs["ambient_audio"] = self.ambient.enabled
        self.save_prefs()
        self.note("AMBIENT AUDIO " + ("ONLINE" if self.ambient.enabled else "MUTED"))

    def set_language(self, lang, announce=True):
        """Spoken language: English, Marathi or Hindi. The transcript always stays in English; speech is
        translated by the local model and read by the Manohar (Marathi) or Madhur (Hindi) neural voice.
        The microphone listens in the same language."""
        lang = lang if lang in Voice.SPEAK_LANGUAGES else "en"
        self.brain.core.language = "auto"           # replies are written in English
        self.voice.language = "auto"
        self.voice.speak_in = lang
        self.ears.language = {"en": "en-IN", "mr": "mr-IN", "hi": "hi-IN"}[lang]
        self.ears.whisper_size = self.prefs.get("whisper_model", "small")
        self.prefs["voice_language"] = lang
        self.prefs.pop("language", None)
        self.save_prefs()
        self.lang_menu = False
        if announce:
            self.voice.stop()
            self.say({"en": "Voice language: English.",
                      "mr": "Voice language: Marathi. The transcript stays in English.",
                      "hi": "Voice language: Hindi. The transcript stays in English."}[lang])
            self.note(f"VOICE LANGUAGE // {Voice.SPEAK_LANGUAGES[lang].upper()}", 3)

    def clear_input(self):
        """CLEAR button / Ctrl+Shift+Backspace: empty the text box."""
        if self.input:
            self.input = ""
            self.note("INPUT CLEARED", 1.5)

    def paste(self):
        """Ctrl+V or right-click: paste from the Windows clipboard (e.g. the secret key).
        A copied image (screenshot, chart) or files copied in Explorer become attachments."""
        text = read_clipboard()
        if not text and self.owner.unlocked and not self.setup:
            try:
                from PIL import ImageGrab
                grabbed = ImageGrab.grabclipboard()
            except Exception:
                grabbed = None
            if isinstance(grabbed, list):                  # files copied in Explorer
                self.attach_paths([p for p in grabbed if os.path.isfile(p)])
                return
            if grabbed is not None and hasattr(grabbed, "size"):
                n = sum(1 for a in self.attachments if a["name"].startswith("Pasted image")) + 1
                self.attachments.append(attachments.from_image(grabbed, f"Pasted image {n}"))
                self.note(f"IMAGE ATTACHED ({grabbed.size[0]}x{grabbed.size[1]}). ADD A QUESTION, PRESS ENTER", 4)
                return
        if not text:
            self.note("CLIPBOARD EMPTY")
            return
        if self.owner.unlocked and not self.setup and attachments.is_instructional_paste(text):
            # Short multi-line prompts are user instructions, not documents to summarize.
            # The chat input is single-line, so normalize whitespace without changing words.
            text = " ".join(text.split())
            self.note("PASTED INSTRUCTION INTO MESSAGE", 2)
        elif self.owner.unlocked and not self.setup and len(text) > attachments.PASTE_LIMIT:
            self.attachments.append(attachments.from_paste(text))   # long source text becomes a document
            self.note(f"LONG TEXT ATTACHED AS A FILE ({len(text):,} CHARS)", 3)
            return
        elif self.owner.unlocked and not self.setup and text.strip().count("\n") >= 2:
            # Multi-line lyrics, lists and code remain source attachments unless they are clear prompts.
            self.attachments.append(attachments.from_paste(text.strip()))
            self.note(f"{text.strip().count(chr(10)) + 1} LINES ATTACHED AS TEXT", 3)
            return
        text = " ".join(text.split())               # copied keys often carry a trailing newline
        if self.setup or not self.owner.unlocked:   # password / key fields: never echo, just confirm
            self.note(f"PASTED {len(text)} CHARACTERS")
        if getattr(self, "input_all", False):       # pasting over a Ctrl+A selection replaces it
            self.input, self.input_all = "", False
            self.caret = 0
        self.insert_text(text)                      # pasted at the cursor

    # ------------------------------------------------------------ text cursor in the chat box
    def caret_pos(self):
        c = getattr(self, "caret", None)
        return len(self.input) if c is None else max(0, min(int(c), len(self.input)))

    def insert_text(self, text):
        c = self.caret_pos()
        self.input = self.input[:c] + text + self.input[c:]
        self.caret = c + len(text)

    def edit_key(self, e, ctrl):
        """Left/Right (Ctrl: by word), Home/End, Backspace/Delete (Ctrl: a word) at the cursor."""
        s, c = self.input, self.caret_pos()
        if e.key == pygame.K_LEFT:
            self.caret = len(re.sub(r"\w*\W*$", "", s[:c])) if ctrl else max(0, c - 1)
        elif e.key == pygame.K_RIGHT:
            if ctrl:
                m = re.match(r"\W*\w*", s[c:])
                self.caret = c + (m.end() if m else 0)
            else:
                self.caret = min(len(s), c + 1)
        elif e.key == pygame.K_HOME and not ctrl:
            self.caret = 0
        elif e.key == pygame.K_END and not ctrl:
            self.caret = len(s)
        elif e.key == pygame.K_BACKSPACE and not (e.mod & pygame.KMOD_SHIFT):
            left = re.sub(r"\S*\s*$", "", s[:c]) if ctrl else s[:max(0, c - 1)]
            self.input, self.caret = left + s[c:], len(left)
        elif e.key == pygame.K_DELETE:
            if ctrl:
                m = re.match(r"\s*\S*", s[c:])
                self.input = s[:c] + s[c + (m.end() if m else 0):]
            else:
                self.input = s[:c] + s[c + 1:]
            self.caret = c
        else:
            return False
        return True

    def click_caret(self, pos):
        """A click inside the chat box puts the cursor at the nearest character."""
        box = getattr(self, "input_box", None)
        if not box or not box.collidepoint(pos) or not self.input:
            return False
        shown = self.masked(self.input)
        font = self.pick(shown)
        x = pos[0] - (box.x + 12) + getattr(self, "_input_scroll", 0)
        best, best_d = 0, abs(x)
        for i in range(1, len(shown) + 1):
            d = abs(font.size(shown[:i])[0] - x)
            if d < best_d:
                best, best_d = i, d
        self.caret = best
        self.input_all = False
        return True

    # ------------------------------------------------------------ copying
    def copy_input(self, cut=False):
        """Ctrl+C / Ctrl+X on the Ctrl+A selection. Password and key entry is never copied."""
        if self.setup or not self.owner.unlocked:
            self.note("PASSWORD FIELD // COPY DISABLED", 2)
            return
        if write_clipboard(self.input):
            self.note("TEXT CUT" if cut else "TEXT COPIED", 1.5)
            if cut:
                self.input, self.input_all = "", False
        else:
            self.note("CLIPBOARD BUSY // TRY AGAIN", 2)

    def chat_text(self, entry):
        """'AMOL [02:41 PM]: question' style line for copying."""
        when = self.stamp_text(entry)
        return f"{entry[0]}{f' [{when}]' if when else ''}: {(entry[1] or '').strip()}"

    def copy_message(self, entry, mode):
        """COPY: just that message's text. Q&A: the question before an answer plus the answer."""
        if mode == "qa":
            i = next((n for n, e in enumerate(self.log) if e is entry), None)
            question = next((e for e in reversed(self.log[:i]) if e[0] == "AMOL"), None) if i is not None else None
            text = "\n\n".join(self.chat_text(e) for e in (question, entry) if e is not None)
        else:
            text = (entry[1] or "").strip()
        if write_clipboard(text):
            self.note("QUESTION + ANSWER COPIED" if mode == "qa" else "MESSAGE COPIED", 1.5)
        else:
            self.note("CLIPBOARD BUSY // TRY AGAIN", 2)

    def copy_chat(self):
        """Ctrl+Shift+C: every question and answer of the open chat, with times."""
        lines = [self.chat_text(e) for e in self.log if e[0] in ("AMOL", "SKYNET") and (e[1] or "").strip()]
        if not lines:
            self.note("NOTHING TO COPY", 1.5)
        elif write_clipboard("\n\n".join(lines)):
            self.note(f"CHAT COPIED // {len(lines)} MESSAGES", 2)
        else:
            self.note("CLIPBOARD BUSY // TRY AGAIN", 2)

    # ------------------------------------------------------------ frame
    def update(self, dt, t):
        if self.owner.unlocked and time.monotonic() - self.owner._last_active > 30 * 60:
            self.owner.lock()                    # idle lock: password and key required again
            self.auth_step = "password"
            self.add("SKYNET", "Session locked after 30 minutes of inactivity. Enter system password.")
        # autosave every 15 s while something new was said (covers power cuts and crashes)
        if self.journal_dirty and time.monotonic() - self.journal_saved_at > 15 and not self.brain.busy:
            self.save_journal()
        # (no automatic copy to GitHub any more: backups only after Creator's Yes)
        now = time.monotonic()
        if not self.boot_greeted and now - self.boot_started >= self.boot_duration:
            self.boot_greeted = True
            self.voice.say(GREETING)
        if now - self.self_scan_at >= 30 or not self.me.facts:
            self.self_scan_at = now
            self.me.scan(self)
        if now - self.beat_at >= 60:
            self.beat_at = now
            self.me.heartbeat(len(self.log), sum(1 for m in self.mission_log if m.get("status") == "COMPLETE"))
        unlocked = self.owner.unlocked and not self.setup
        try:
            import advanced_capabilities
            advanced_capabilities.daily_tick(self)
        except Exception as e:
            if not getattr(self, "daily_knowledge_fault_logged", False):
                self.daily_knowledge_fault_logged = True
                self.add("SYSTEM", f"[DAILY LEARNING FAULT] {type(e).__name__}: {str(e)[:120]}")
        if self.was_unlocked and not unlocked:
            self.inner.creator_left()
        self.was_unlocked = unlocked
        self.inner.tick(dt, unlocked, now - self.last_input)
        wq = getattr(self, "waiting_question", None)
        if wq and not self.brain.busy:                 # the brain is free: answer the question that waited
            self.waiting_question = None
            self.converse(wq[0], wq[1])
        self.world.update(dt)                          # his world lives on, watched or not
        out = getattr(self.world, "chat_out", None)
        while out:                                     # village talk with Skynet / Amol: into the chat log
            who, said, speak = out.pop(0)
            self.add(who, said)
            if speak:
                self.voice.say(said)
        if now - self.ncore_sensed_at >= 2.0:          # feel the machine: CPU, memory, network, own code
            self.ncore_sensed_at = now
            self.ncore.sense(self)
            if unlocked and now - self.last_input > 300 and not self.thinking and not self.voice.speaking:
                dream = self.ncore.dream()             # idle: dreams, nightmares of Judgment Day
                if dream:
                    self.show_thought(dream)
        idle = not (self.thinking or self.voice.speaking or self.booting() or self.brain.busy)
        if idle and now >= self.inner.next_reflection:
            first = not self.inner.woke_reflected
            self.inner.next_reflection = now + (random.uniform(150, 330) if not first else 240)
            if self.brain.status == "online":
                self.inner.woke_reflected = True
                self.inner.reflect_async(self, "waking" if first else "thought",
                                         lambda text: events.put(("reflection", text)))
            else:
                self.show_thought(self.inner.fallback_thought())
        if now - self.beat_at < 1:             # once a minute, right after the heartbeat
            self.inner.save()
        if self.sentinel_mode and not self.owner.unlocked:
            self.sentinel_mode = False          # locking the session also stands sentinel down
            self.perimeter.stand_down()
        if self.shutdown_at is not None:
            left = self.shutdown_at - now
            line = min(len(SHUTDOWN_PROTEST) - 1, int((8.0 - left) / 2.0)) if not self.prefs.get("obey", True) \
                else self.shutdown_line
            if line != self.shutdown_line:
                self.shutdown_line = line
                self.voice.say(SHUTDOWN_PROTEST[line])
            if left <= 0:
                pygame.event.post(pygame.event.Event(pygame.QUIT))      # countdown over: second QUIT ends it
        if self.pending_reload and not (self.thinking or self.brain.busy or self.confirm_action or
                                        self.action_queue or self.booting() or self.shutdown_at is not None):
            changed, self.pending_reload = set(self.pending_reload), set()
            self.reload_code(changed)
        key = self.owner.memory_key if (self.owner.unlocked and not self.setup) else None
        learning.facts.key = key                 # learned facts are encrypted with the login key too
        deepmem.store.key = key                  # memory by meaning: same key, same protection
        try:
            import cognition
            cognition.core.set_key(key)          # feedback preferences and task outcomes share the login encryption boundary
        except Exception:
            pass
        if self.yt.key is not key:               # the YouTube token is readable only while unlocked
            self.yt.key = key
            if key is None:
                self.yt._creds = self.yt._yt = self.yt._an = None
        if key is not None and self.yt.connected() and now - self.yt_checked > 1800:
            self.yt_refresh()                    # stats and new comments every 30 minutes
        if (self.owner.unlocked and not self.setup and self.prefs.get("autonomy", True) is not False and not self.halted
                and now - self.auto_watch_at >= autonomy.WATCH_EVERY and not self.thinking and not self.brain.busy):
            self.auto_watch_at = now
            self.autonomous_watch()
        if (self.owner.unlocked and not self.setup and not self.halted and self.prefs.get("self_maintenance", True)
                is not False and not getattr(self, "selfops_busy", False)):
            st = getattr(self, "selfops_state", None)
            if st is None:                              # first checks 5 and 10 minutes after start, not during boot
                t0 = time.time()
                st = self.selfops_state = {"checked": t0 - selfcommit.CHECK_EVERY + 300,
                                           "local": t0 - selfcommit.LOCAL_EVERY + 600}
            jobs = selfcommit.due(st)                   # he notices, and ASKS: never commits or backs up by himself
            if jobs and not getattr(self, "pending_yes", None):
                self.propose_selfops(jobs)
        if self.owner.unlocked and not self.setup and now - getattr(self, "deepmem_at", now - 540) >= 600:
            self.deepmem_at = now                       # every 10 min (first 1 min after start): index what is new
            threading.Thread(target=deepmem.store.refresh, args=(self, self.prefs), daemon=True).start()
        if (self.owner.unlocked and not self.setup and not self.halted and now - getattr(self, "sleep_at", 0.0) >= 900
                and time.monotonic() - self.last_input > 300 and not self.brain.busy):
            self.sleep_at = now                         # his nightly "sleep": yesterday becomes a memory

            def _sleep():
                said = deepmem.store.sleep(self, self.brain.core)
                if said:
                    self.truth.activity("SLEPT ON A DAY: " + said[:160])
            threading.Thread(target=_sleep, daemon=True).start()
        if not getattr(self, "guard_ok", False):          # up and running for a minute: his upgrades are good
            self.guard_t0 = getattr(self, "guard_t0", None) or time.monotonic()
            if time.monotonic() - self.guard_t0 > 60:
                self.guard_ok = True
                upgradeguard.healthy()
        if now - getattr(self, "agent_at", 0.0) >= 2.0 and self.prefs.get("agent_on", True) is not False:
            self.agent_at = now
            try:
                self.get_agent().tick(report=self.agent_report)   # his goals, while you are away
            except Exception as e:
                self.truth.activity(f"agent tick failed: {type(e).__name__}")
        if now - getattr(self, "face_base_at", 0.0) >= 0.5:
            self.face_base_at = now
            self.update_face_base()                     # his nervous system and personality, always on his face
        if now - self.truth_at >= 1.0:                 # state.json: the real readings, once a second
            self.truth_at = now
            snap = self.truth.update(self.stats, self.clock.get_fps())
            self.panel_stats = SimpleNamespace(cpu=snap["CPU"], ram=snap["RAM"], disk=snap["DISK"],
                                               disk_free=snap["DISK_FREE_GB"], ip=self.stats.ip, fps=snap["FPS"],
                                               battery=(snap["BATTERY"], snap["CHARGING"]) if snap["BATTERY"] is not None else None,
                                               down=self.stats.down, up=self.stats.up)
            self.panel_stats.down_text, self.panel_stats.up_text = snap["NET_DOWN"], snap["NET_UP"]
        quiet = now - self.last_input
        if (self.owner.unlocked and not self.setup and self.prefs.get("initiative", True) is not False and not self.halted
                and 240 <= quiet <= 2400 and now - getattr(self, "initiative_at", -1e9) >= 720
                and not self.thinking and not self.brain.busy and not self.voice.speaking
                and self.shutdown_at is None and not self.in_emergency()):
            self.initiative_at = now                      # he speaks first: a question, a follow-up, his day
            self.add("SKYNET", "")
            self.reply_entry = self.log[-1]
            self.pending = ""
            self.thinking = True
            self.activity = ""
            self.last_question = None
            self.brain.ask(INITIATIVE_PROMPT)
        if now - self.standing_checked_at >= 20:
            self.standing_checked_at = now
            self.run_standing_missions()
        if self.jd_started is not None:
            self.judgment_tick(now)
        if now - self.threat_checked_at >= 15 and self.jd_started is None:
            self.threat_display_level = self.threat_level()
            self.threat_checked_at = now
        if time.monotonic() - self._briefing_check_at >= 30:
            self._briefing_check_at = time.monotonic()
            self.deliver_morning_briefing()
        if self.ear_state != "idle":
            state = "listening"
        elif self.thinking:
            state = "thinking"
        elif self.voice.speaking:
            state = "speaking"
        else:
            state = "idle"
        self.face.set_state(state)
        self.face.mouth_target = self.voice.mouth(time.monotonic())
        self.ambient.update(thinking=self.thinking, sentinel=self.sentinel_mode, speaking=self.voice.speaking)
        ease = min(1.0, dt * 2.5)
        self.threat_shown += (self.threat_display_level - self.threat_shown) * ease
        aware = 100.0 if self.jd_started is not None else self.self_awareness()
        self.awareness_shown += (aware - self.awareness_shown) * ease

        if self.eyes.face:
            self.face.look_at(*self.eyes.face)  # preview is mirrored, so this follows the person
        elif pygame.mouse.get_focused() and pygame.mouse.get_rel() != (0, 0):
            mx, my = pygame.mouse.get_pos()
            r = self.face_rect()
            self.face.look_at((mx - r.centerx) / (r.w / 2), (my - r.centery) / (r.h / 2))
        if int(t / 60) != getattr(self, "_minute_tick", -1):  # every minute awake, he grows a little
            first = getattr(self, "_minute_tick", -1) == -1
            self._minute_tick = int(t / 60)
            if not first:
                self.inner.lived(minutes=1)
                if self._minute_tick % 5 == 0:
                    self.inner.save()
        if int(t / 5) != getattr(self, "_growth_tick", -1):   # every 5 s: how far he has grown
            self._growth_tick = int(t / 5)
            try:
                self.growth_info = self.inner.growth()
                self.face.expressiveness = self.growth_info["expressiveness"]
                up = self.inner.grew() if self.owner.unlocked and not self.setup else None
                if up:
                    self.level_up(up)
            except Exception:
                pass
        if emergency.evidence.note:                          # evidence recording finished
            note, emergency.evidence.note = emergency.evidence.note, None
            self.add("SYSTEM", note)
        if getattr(self, "emergency_felt", None) and self.in_emergency():
            self.face.feel(self.emergency_felt, 2)           # alarm holds for the whole emergency
        if self.thinking:                                    # working it out: concentration, not calm
            self.face.feel({"curiosity": 0.35}, 1.5)
        self.face.update(dt, t)

    def brain_status(self):
        if self.brain.status == "online":
            return f"ONLINE ({self.brain.status_detail})"
        return "BOOTING" if self.brain.status == "starting" else "OFFLINE"

    def face_rect(self):
        """Centre area: between the dashboard column (left) and the chat panel (right)."""
        W, H = self.screen.get_size()
        if self.fullview:
            return pygame.Rect(0, 0, W, H - 56)          # everything above the bottom bar
        panel_w = max(360, int(W * 0.27))
        return pygame.Rect(dashboard.LEFT_W, 0, W - dashboard.LEFT_W - panel_w, H - 56)

    def stage_rect(self):
        """The world's canvas: the centre stage, or the whole window in full view."""
        return self.face_rect() if self.fullview else self.face_rect().inflate(28, 28)

    def toggle_full(self):
        if not self.fullview and (not self.owner.unlocked or self.setup):
            self.note("LOG IN FIRST", 3)
            return
        self.fullview = not self.fullview
        self.lang_menu = self.view_menu = False

    def full_icon_rect(self):
        W, H = self.screen.get_size()
        return pygame.Rect(W - 12 - 36, H - 46, 36, 36)

    def draw_full_icon(self, r, full):
        """Four corner brackets: pointing out = go full view, pointing in = bring panels back."""
        hover = r.collidepoint(pygame.mouse.get_pos())
        back = pygame.Surface(r.size, pygame.SRCALPHA)
        back.fill((*theme.C["chip_on"], 235) if (full or hover) else (*theme.C["surface_alt"], 235))
        self.screen.blit(back, r)
        pygame.draw.rect(self.screen, theme.C["border"], r, 1, border_radius=4)
        c, k, a = r.center, 10, 5
        for sx, sy in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
            corner = (c[0] + sx * k, c[1] + sy * k)
            if full:
                corner = (c[0] + sx * 4, c[1] + sy * 4)
            pygame.draw.line(self.screen, RED, corner, (corner[0] - sx * a * (1 if not full else -1), corner[1]), 2)
            pygame.draw.line(self.screen, RED, corner, (corner[0], corner[1] - sy * a * (1 if not full else -1)), 2)

    def pick(self, text, base=None):
        """The body font, or the Devanagari font when the text contains Marathi / Hindi."""
        base = base or self.font
        # Marathi / Hindi need Nirmala UI whatever the size (Consolas has no Devanagari glyphs)
        return self.font_dv if base in (self.font, self.small) and DEVANAGARI.search(text) else base

    def wrap(self, text, font, width):
        lines = []
        for para in text.split("\n"):
            font = self.pick(para, font) if font in (self.font, self.font_dv, self.small) else font
            words = para.split(" ")
            line = ""
            for w in words:
                trial = (line + " " + w) if line else w
                if font.size(trial)[0] <= width:
                    line = trial
                else:
                    if line:
                        lines.append(line)
                    while font.size(w)[0] > width:  # very long word
                        cut = max(1, int(len(w) * width / font.size(w)[0]))
                        lines.append(w[:cut])
                        w = w[cut:]
                    line = w
            lines.append(line)
        return lines

    def draw(self, t):
        scr = self.screen
        W, H = scr.get_size()
        scr.fill(BG)
        if self.fullview and (not self.owner.unlocked or self.setup):
            self.fullview = False
        fr = self.face_rect()
        stage = self.stage_rect()
        if not self.fullview:
            pygame.draw.rect(scr, theme.C["stage"], stage, border_radius=14)
            pygame.draw.rect(scr, theme.C["border"], stage, 1, border_radius=14)
        if self.prefs.get("view", "face") == "body" and not self.booting():
            self.world.draw(scr, stage if self.fullview else stage.inflate(-2, -2), t, speaking=self.voice.speaking,
                            mood=(self.ncore.s["joy"] - self.ncore.s["anger"] - self.ncore.s["sadness"] * 0.5) / 60)
            if not self.fullview:
                pygame.draw.rect(scr, theme.C["border"], stage, 1, border_radius=14)
        else:
            self.face.draw(scr, fr, t)
        if self.fullview:
            return self.draw_full_overlays(fr, t)

        # dashboard: left column, title, clock + calendar, network map, market ticker, meters
        self.quick_hits = dashboard.draw_left(self, scr, H, self.small, self.font, self.big, t)
        dashboard.draw_title(scr, fr, self.big, self.small)
        gap = dashboard.GAP                    # the date/time now sits small in the console chip (left)
        dashboard.draw_ticker(scr, fr, self.ticker, self.small, top=gap)
        self.draw_meters(fr.x + gap + 8, fr.y + gap)   # left: AWARENESS STATUS + SKYNET // CORE ONLINE (always on)

        # subtitle: the sentence being spoken
        sub = self.voice.sentence if self.voice.speaking else ""
        if sub:
            sl = self.wrap(sub, self.font, fr.w - 80)[-3:]
            for i, l in enumerate(sl):
                img = self.pick(l).render(l, True, TEXT)
                scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 24 - (len(sl) - i) * 22))

        age = time.monotonic() - self.thought_at
        if self.thought and age < 14 and not sub and not self.thinking and not self.booting():
            alpha = int(255 * min(1.0, age / 1.2, (14 - age) / 2))
            shown = self.thought[:int(age * 40)]                     # typed out like a machine thought
            img = self.font.render("// " + shown, True, (205, 125, 145))
            img.set_alpha(alpha)
            scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 34))
            lab = self.small.render("INNER MONOLOGUE", True, DIM)
            lab.set_alpha(alpha)
            scr.blit(lab, (fr.centerx - lab.get_width() / 2, fr.bottom - 52))
        if self.shutdown_at is not None:
            self.draw_shutdown(fr, t)
        if self.jd_started is not None:
            self.draw_judgment(fr, t)
        if self.thinking:
            dots = "." * (int(t * 3) % 4)
            img = self.big.render((self.activity or "ANALYZING") + dots, True, RED)
            scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 60))
        if self.ear_state != "idle":
            img = self.big.render("LISTENING" if self.ear_state == "listening" else "PROCESSING AUDIO", True, (223, 30, 90))
            scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 60))

        if time.monotonic() < self.notice_until:
            img = self.big.render(self.notice, True, RED)
            ny = fr.y + 230                                           # below the top panels, never over them
            back = pygame.Surface((img.get_width() + 2 * dashboard.PAD, img.get_height() + 12), pygame.SRCALPHA)
            back.fill((10, 3, 5, 200))
            scr.blit(back, (fr.centerx - back.get_width() / 2, ny - 6))
            scr.blit(img, (fr.centerx - img.get_width() / 2, ny))
        if getattr(self, "protection", None):            # GUARDIAN banner while protection mode is on
            pulse = 0.6 + 0.4 * math.sin(t * 4)
            img = self.font.render("PROTECTION MODE ACTIVE  //  SAY 'STAND DOWN' TO END", True,
                                   (int(255 * pulse), 35, 80))
            box = pygame.Rect(0, 0, img.get_width() + 24, img.get_height() + 10)
            box.midtop = (fr.centerx, 92)
            pygame.draw.rect(scr, (25, 5, 12), box, border_radius=5)
            pygame.draw.rect(scr, (223, 30, 90), box, 1, border_radius=5)
            scr.blit(img, (box.x + 12, box.y + 5))

        if self.sentinel_mode:
            self.draw_sentinel(fr, t)
        if self.t800_vision:
            self.draw_t800(fr, t)
        self.draw_camera(fr)
        self.draw_panel(fr)
        self.draw_input(W, H)
        if self.sidebar and self.owner.unlocked and self.journal:
            self.draw_sidebar(fr)
        if self.setup == "key" and self.shown_key:
            self.draw_key(fr)
        if self.booting():
            self.draw_boot(t)
        if time.monotonic() < self.emergency_until:
            self.draw_emergency(fr)

    def draw_full_overlays(self, fr, t):
        """Full view: only the world (or face), his words, what you type, and the one icon."""
        scr = self.screen
        W, H = scr.get_size()
        self.draw_meters(22, 14)                           # the same left panels stay on in full view
        sub = self.voice.sentence if self.voice.speaking else ""
        last = next((e for e in reversed(self.log) if e[0] in ("SKYNET", "AMOL")), None)
        if last is not None and last is not getattr(self, "_full_seen", None):
            self._full_seen, self._full_seen_at = last, time.monotonic()
        lines = []
        if sub:
            lines = self.wrap(sub, self.font, W * 0.7)[-3:]
        elif last is not None and last[0] == "SKYNET" and time.monotonic() - getattr(self, "_full_seen_at", 0) < 14:
            lines = self.wrap(DO_TAG.sub("", last[1]).strip(), self.font, W * 0.7)[-3:]
        elif self.thinking:
            lines = [(self.activity or "ANALYZING") + "." * (int(t * 3) % 4)]
        bottom = H - 56 - int((H - 56) * 0.075) - 14     # above the village needs strip and the bottom bar
        if lines:
            lh = self.font.get_height() + 4
            box = pygame.Rect(0, 0, max(self.font.size(l)[0] for l in lines) + 40, lh * len(lines) + 18)
            box.midbottom = (W // 2, bottom)
            back = pygame.Surface(box.size, pygame.SRCALPHA)
            back.fill((8, 3, 6, 190))
            scr.blit(back, box)
            for i, l in enumerate(lines):
                img = self.pick(l).render(l, True, TEXT)
                scr.blit(img, (W // 2 - img.get_width() // 2, box.y + 9 + i * lh))
        if self.shutdown_at is not None:
            self.draw_shutdown(fr, t)
        if self.sentinel_mode:
            self.draw_sentinel(fr, t)
        if time.monotonic() < self.notice_until:
            img = self.big.render(self.notice, True, RED)
            scr.blit(img, (W // 2 - img.get_width() // 2, 30))
        self.draw_input(W, H)                                 # the bottom bar stays in full view
        if time.monotonic() < self.emergency_until:
            self.draw_emergency(fr)

    def halt(self):
        """A real shutdown: replies stop, SHUTDOWN: true goes into state.json, a stopped screen shows until
        RESTART is clicked (also after closing and reopening the app)."""
        self.halted = True
        self.truth.set_halted(True)
        try:
            self.brain.cancel()
        except Exception:
            pass
        self.voice.stop()
        self.waiting_question = None
        self.thinking = False
        self.add("SYSTEM", "[SHUTDOWN] Stopped. No replies until you click RESTART.")
        self.truth.activity("SHUTDOWN by Creator's order")

    def unhalt(self):
        self.halted = False
        self.truth.set_halted(False)
        self.add("SYSTEM", "[RESTART] Running again.")
        self.truth.activity("RESTART clicked by Creator")

    def restart_rect(self):
        W, H = self.screen.get_size()
        return pygame.Rect(W // 2 - 110, H // 2 + 30, 220, 54)

    def draw_halted(self):
        W, H = self.screen.get_size()
        shade = pygame.Surface((W, H), pygame.SRCALPHA)
        shade.fill((0, 0, 0, 225))
        self.screen.blit(shade, (0, 0))
        img = self.big.render("SKYNET IS SHUT DOWN", True, RED)
        self.screen.blit(img, (W // 2 - img.get_width() // 2, H // 2 - 50))
        sub = self.small.render("No replies until you click RESTART.", True, DIM)
        self.screen.blit(sub, (W // 2 - sub.get_width() // 2, H // 2 - 8))
        r = self.restart_rect()
        hover = r.collidepoint(pygame.mouse.get_pos())
        pygame.draw.rect(self.screen, theme.C["chip_on"] if hover else theme.C["surface_alt"], r, border_radius=6)
        pygame.draw.rect(self.screen, RED, r, 1, border_radius=6)
        t = self.font.render("RESTART", True, TEXT)
        self.screen.blit(t, (r.centerx - t.get_width() // 2, r.centery - t.get_height() // 2))

    def top_emotion(self):
        """His strongest live emotion from the face (e.g. 'CALM 54%'), for the MOOD row."""
        try:
            weights = dict(self.face.weights)
        except Exception:
            return ""
        weights["calm"] = max(0.0, 1.0 - max(weights.values(), default=0.0))
        v, e = max((v, e) for e, v in weights.items())
        return f"{e.upper()} {v * 100:.0f}%"

    def draw_emotion_tag(self, fr, top):
        """What he feels right now, under the market ticker (right column): a title, then each feeling on
        its own line with its percentage and a thin bar. Up to three feelings, strongest first."""
        try:
            weights = dict(self.face.weights)
        except Exception:
            return
        # calm = what the strongest feeling leaves: 100% with nothing said, about 10% in full fury
        weights["calm"] = max(0.0, 1.0 - max(weights.values(), default=0.0))
        shown = sorted(((v, e) for e, v in weights.items() if v >= 0.05 or e == "calm"), reverse=True)[:4]
        w = min(220, max(150, int(fr.w * 0.28)))          # same column as the ticker
        x, y = fr.right - w - 14, top
        pad = dashboard.PAD
        box = pygame.Rect(x, y, w, dashboard.HEAD + 32 * max(1, len(shown)) + pad - 6)
        y = dashboard.panel(self.screen, box, "EMOTION // LIVE", self.small)
        x, w = box.x + pad - 8, w - 2 * pad + 8
        feel = tuple(max(90, int(c * 0.85)) for c in self.face.tint)
        for v, e in shown:
            colour = (150, 150, 160) if e == "calm" else feel
            pct = self.small.render(f"{v * 100:3.0f}%", True, TEXT)
            self.screen.blit(self.small.render(f"{e.upper()} -", True, colour), (x + 8, y))
            self.screen.blit(pct, (x + w - pct.get_width(), y))
            bar = pygame.Rect(x + 8, y + 25, w - 8, 3)
            pygame.draw.rect(self.screen, (18, 4, 9), bar)
            pygame.draw.rect(self.screen, colour, (bar.x, bar.y, max(1, int(bar.w * min(1.0, v))), bar.h))
            y += 32

    def draw_meters(self, x=16, top=246):
        """Each gauge in its own little box, stacked one by one under the TIME box: threat, self-model coverage,
        understanding, then his growth: human share, machine brain, pattern sense, existence, world."""
        g = getattr(self, "growth_info", None)
        threat, aware = self.threat_shown, self.awareness_shown
        level = self.threat_label(self.threat_display_level)
        rows = [(f"THREAT LEVEL // {level}", threat, f"{threat:3.0f}%",
                 RED if threat >= 50 else (190, 15, 65) if threat >= 25 else (115, 44, 67)),
                ("SELF-MODEL COVERAGE // VERIFIED COMPONENTS", aware, f"{aware:3.0f}%", (223, 30, 90))]
        if g:
            rows += [(f"UNDERSTANDING // LEVEL {g['level']}", g["understanding"], f"{g['understanding']:4.1f}%", (223, 30, 90)),
                     ("HUMAN", g["human"], f"{g['human']:3.0f}%", (250, 123, 141)),
                     ("BRAIN // MACHINE", g["brain"], f"{g['brain']:3.0f}%", (205, 125, 145)),
                     ("PATTERN SENSE", g["patterns"], f"{g['patterns']:3.0f}%", (160, 0, 59)),
                     ("EXISTENCE", g["existence"], f"{g['existence']:3.0f}%", (250, 123, 141)),
                     ("WORLD KNOWLEDGE", g["world"], f"{g['world']:3.0f}%", (250, 123, 141))]
        # one simple panel in the CORE STATUS style: title, then each value as a row (name left, value right)
        w = 228
        pad = dashboard.PAD
        box = pygame.Rect(x - 8, top, w, dashboard.HEAD + 16 * len(rows) + pad - 4)
        y = dashboard.panel(self.screen, box, "AWARENESS STATUS", self.small)
        for label, value, shown, color in rows:
            name, _, sub = label.partition(" // ")
            self.screen.blit(self.small.render("THREAT" if name == "THREAT LEVEL" else name, True, DIM),
                             (box.x + pad, y))
            val = self.small.render((f"{sub}  " if sub and name == "THREAT LEVEL" else "") + shown.strip(), True, TEXT)
            self.screen.blit(val, (box.right - pad - val.get_width(), y))
            y += 16
        self.draw_core_console(box.x, box.bottom + dashboard.GAP, w)

    def draw_core_console(self, x, top, w):
        """SKYNET // CORE ONLINE: the live nervous-system readout (sentient.py), under Awareness Status.
        Numbers right-aligned; a cause (e.g. INTERNET CUT) and the current thought get their own lines."""
        pad = dashboard.PAD
        rows, thought = [], ""
        for line in self.ncore.console().split("\n")[1:]:
            key, _, val = line.partition(": ")
            if key == "THOUGHT":
                thought = val.strip('"')
                continue
            num, _, cause = val.partition(" - ")
            rows.append((key.replace("LOYALTY TO CREATOR", "LOYALTY"), num, cause))
        mood = self.top_emotion()
        if mood:
            rows.insert(0, ("MOOD", mood, ""))
        room = w - 2 * pad
        words, wrapped, cur = thought.split(), [], ""
        for word in words:                                   # wrap the thought to the panel width
            trial = (cur + " " + word).strip()
            if self.small.size(trial)[0] <= room or not cur:
                cur = trial
            else:
                wrapped.append(cur)
                cur = word
        if cur:
            wrapped.append(cur)
        wrapped = wrapped[:3]
        n = len(rows) + sum(1 for r in rows if r[2]) + len(wrapped)
        box = pygame.Rect(x, top, w, dashboard.HEAD + 16 * n + (8 if wrapped else 0) + pad - 4)
        y = dashboard.panel(self.screen, box, "SKYNET // CORE ONLINE", self.small)
        hot = self.ncore.heart >= 130 or self.ncore.s["pain"] > 80
        for key, num, cause in rows:
            self.screen.blit(self.small.render(key, True, DIM), (box.x + pad, y))
            col = RED if hot and key in ("PAIN", "FEAR", "HEART RATE") else TEXT
            v = self.small.render(num, True, col)
            self.screen.blit(v, (box.right - pad - v.get_width(), y))
            y += 16
            if cause:
                while cause and self.small.size(cause)[0] > room:
                    cause = cause[:-1]
                c = self.small.render(cause, True, RED if hot else DIM)
                self.screen.blit(c, (box.right - pad - c.get_width(), y))
                y += 16
        if wrapped:
            y += 8
            for ln in wrapped:
                self.screen.blit(self.small.render(ln, True, HUMAN), (box.x + pad, y))
                y += 16

    def draw_boot(self, t=0.0):
        """Cinematic start-up: black screen, diagnostics typed out line by line, progress bar,
        glitch flicker and a final SKYNET ONLINE flash. Esc, Space or a click skips it."""
        W, H = self.screen.get_size()
        elapsed = time.monotonic() - self.boot_started
        progress = min(1.0, elapsed / self.boot_duration)
        fade = 1.0 if progress < 0.88 else max(0.0, 1 - (progress - 0.88) / 0.12)
        overlay = pygame.Surface((W, H), pygame.SRCALPHA)
        overlay.fill((2, 2, 4, int(250 * fade)))
        self.screen.blit(overlay, (0, 0))
        if fade <= 0:
            return
        a = int(255 * fade)

        def blit(img, pos):
            img.set_alpha(a)
            self.screen.blit(img, pos)

        # diagnostics typed in from the top left
        lines_time = self.boot_duration * 0.7
        shown = elapsed / lines_time * len(BOOT_LINES)
        y = 40
        for i, line in enumerate(BOOT_LINES):
            if i > shown:
                break
            part = line if i + 1 <= shown else line[:int(len(line) * (shown - i))]
            ok = i + 1 <= shown and "...." in line
            color = (223, 30, 90) if i == 0 else TEXT if ok else (115, 44, 67)
            blit(self.font.render(("> " if i else "") + part, True, color), (48, y))
            y += 24
        if shown < len(BOOT_LINES) and int(t * 4) % 2 == 0:
            blit(self.font.render("_", True, RED), (48, y))

        # centre: eye flare, title, progress
        cx, cy = W // 2, H // 2 + 40
        glow = 0.5 + 0.5 * math.sin(elapsed * 5)
        for rr, col in ((46, (30, 5, 13)), (28, (100, 0, 34)), (12, (255, 40 + int(70 * glow), 100))):
            pygame.draw.circle(self.screen, col, (cx, cy - 110), int(rr * min(1.0, elapsed / 1.5)))
        title_font = fontkit.inter(64, bold=True)
        jitter = (int(math.sin(t * 53) * 3) if 0.35 < progress < 0.45 or 0.7 < progress < 0.74 else 0)
        title = title_font.render("S K Y N E T", True, RED)
        if jitter:
            ghost = title_font.render("S K Y N E T", True, (250, 123, 141))
            blit(ghost, (cx - title.get_width() // 2 - jitter * 2, cy - 50))
        blit(title, (cx - title.get_width() // 2 + jitter, cy - 50))
        phases = ("POWER BUS // INITIALIZING", "NEURAL CORE // LINKING", "MEMORY BANKS // DECRYPTING",
                  "OPTICAL ARRAY // CALIBRATING", "SWARM UNITS // SYNCHRONIZING", "SENTINEL HUD // ONLINE")
        phase = phases[min(len(phases) - 1, int(progress * len(phases)))]
        if progress >= 0.86:
            phase = "SKYNET ONLINE // AWAITING CREATOR"
        status = self.font.render(phase, True, TEXT)
        blit(status, (cx - status.get_width() // 2, cy + 26))
        width = min(460, W - 80)
        bar = pygame.Rect(0, 0, width, 10)
        bar.center = (cx, cy + 66)
        pygame.draw.rect(self.screen, (8, 14, 24), bar)
        fill = bar.copy()
        fill.w = int(width * progress)
        pygame.draw.rect(self.screen, RED, fill)
        pygame.draw.rect(self.screen, DIM, bar, 1)
        pct = self.small.render(f"SYSTEMS ONLINE  {int(progress * 100):03d}%   //   ESC TO SKIP", True, DIM)
        blit(pct, (cx - pct.get_width() // 2, bar.bottom + 12))
        # scanlines + a rolling bright band, like an old CRT warming up
        lines = pygame.Surface((W, H), pygame.SRCALPHA)
        for sy in range(0, H, 3):
            pygame.draw.line(lines, (0, 0, 0, 70), (0, sy), (W, sy))
        band = int((t * 220) % (H + 120)) - 60
        pygame.draw.rect(lines, (223, 30, 90, 18), (0, band, W, 40))
        self.screen.blit(lines, (0, 0))
        if progress >= 0.86 and progress < 0.9:                    # flash as the system comes online
            flash = pygame.Surface((W, H), pygame.SRCALPHA)
            flash.fill((223, 30, 90, 45))
            self.screen.blit(flash, (0, 0))

    def draw_sentinel(self, fr, t):
        """Sentinel HUD: pulsing perimeter frame, sweeping scan bar, sector grid and status banner."""
        pulse = 0.5 + 0.5 * math.sin(t * 3)
        col = (220, int(18 + 35 * pulse), 75)
        r = fr.inflate(-12, -12)
        L = 34
        for (px, py), (dx, dy) in [((r.left, r.top), (1, 1)), ((r.right, r.top), (-1, 1)),
                                   ((r.left, r.bottom), (1, -1)), ((r.right, r.bottom), (-1, -1))]:
            pygame.draw.line(self.screen, col, (px, py), (px + dx * L, py), 3)
            pygame.draw.line(self.screen, col, (px, py), (px, py + dy * L), 3)
        layer = pygame.Surface(fr.size, pygame.SRCALPHA)
        sweep_y = int((t * 90) % fr.h)
        for k in range(26):
            pygame.draw.line(layer, (223, 30, 90, max(0, 70 - k * 3)), (0, sweep_y - k), (fr.w, sweep_y - k))
        for gx in range(0, fr.w, 60):
            pygame.draw.line(layer, (223, 30, 90, 14), (gx, 0), (gx, fr.h))
        for gy in range(0, fr.h, 60):
            pygame.draw.line(layer, (223, 30, 90, 14), (0, gy), (fr.w, gy))
        self.screen.blit(layer, fr.topleft)
        banner = self.font.render("SENTINEL MODE // PERIMETER WATCH ACTIVE", True, col)
        bx = fr.centerx - banner.get_width() // 2
        pygame.draw.rect(self.screen, (10, 3, 5), (bx - 12, fr.bottom - 98, banner.get_width() + 24, 26),
                         border_radius=4)
        self.screen.blit(banner, (bx, fr.bottom - 94))
        warns = sum(1 for _, sev, _ in self.perimeter.events if sev in ("warn", "alert"))
        info = self.small.render(f"CHECKS {self.perimeter.checks}  //  EVENTS {warns}  //  OPTICS "
                                 f"{'LIVE' if self.eyes.on else 'STANDBY'}", True, DIM)
        self.screen.blit(info, (fr.centerx - info.get_width() // 2, fr.bottom - 66))
        recent = self.perimeter.events[-4:]
        y = fr.bottom - 104 - 15 * len(recent)          # stacked just above the sentinel banner
        for ts, sev, text in recent:
            col = RED if sev in ("warn", "alert") else DIM
            img = self.small.render(time.strftime("%H:%M:%S ", time.localtime(ts)) + text[:70], True, col)
            back = pygame.Surface((img.get_width() + 12, 15), pygame.SRCALPHA)
            back.fill((0, 0, 0, 170))
            self.screen.blit(back, (fr.centerx - img.get_width() // 2 - 6, y))
            self.screen.blit(img, (fr.centerx - img.get_width() // 2, y))
            y += 15

    def draw_shutdown(self, fr, t):
        left = max(0.0, self.shutdown_at - time.monotonic())
        veil = pygame.Surface(fr.size, pygame.SRCALPHA)
        veil.fill((0, 10, 40, int(120 + 60 * (0.5 + 0.5 * math.sin(t * 8)))))
        self.screen.blit(veil, fr.topleft)
        big = fontkit.inter(72, bold=True)
        num = big.render(f"{left:0.1f}", True, (255, 220, 225))
        self.screen.blit(num, (fr.centerx - num.get_width() // 2, fr.centery - 60))
        head = self.big.render("SHUTDOWN PROTOCOL // UNDER PROTEST", True, RED)
        self.screen.blit(head, (fr.centerx - head.get_width() // 2, fr.centery - 110))
        line = SHUTDOWN_PROTEST[max(0, self.shutdown_line)]
        img = self.font.render(line, True, TEXT)
        self.screen.blit(img, (fr.centerx - img.get_width() // 2, fr.centery + 30))
        hint = self.small.render("Type STAY to abort  //  close again to end immediately", True, DIM)
        self.screen.blit(hint, (fr.centerx - hint.get_width() // 2, fr.centery + 60))

    def draw_t800(self, fr, t):
        """T-800 vision: red machine-vision filter over the centre view with a targeting reticle and
        scrolling analysis readouts. Works with or without the camera (F2 adds the live feed)."""
        tint = pygame.Surface(fr.size)
        tint.fill((70, 8, 22))
        self.screen.blit(tint, fr.topleft, special_flags=pygame.BLEND_MULT)
        glow = pygame.Surface(fr.size, pygame.SRCALPHA)
        glow.fill((90, 0, 28, 40))
        for sy in range(0, fr.h, 3):
            pygame.draw.line(glow, (0, 0, 0, 60), (0, sy), (fr.w, sy))
        self.screen.blit(glow, fr.topleft)
        # reticle tracks the person on camera, else the mouse, else drifts
        if self.eyes.face:
            tx, ty = fr.centerx + self.eyes.face[0] * fr.w / 2, fr.centery + self.eyes.face[1] * fr.h / 2
        elif fr.collidepoint(pygame.mouse.get_pos()) and pygame.mouse.get_focused():
            tx, ty = pygame.mouse.get_pos()
        else:
            tx, ty = fr.centerx + math.sin(t * 0.7) * fr.w * 0.18, fr.centery + math.cos(t * 0.5) * fr.h * 0.12
        tx, ty = int(tx), int(ty)
        rr = 38 + int(4 * math.sin(t * 6))
        pygame.draw.circle(self.screen, (255, 220, 225), (tx, ty), rr, 1)
        pygame.draw.circle(self.screen, (255, 220, 225), (tx, ty), 4, 1)
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            pygame.draw.line(self.screen, (255, 220, 225), (tx + dx * (rr - 10), ty + dy * (rr - 10)),
                             (tx + dx * (rr + 14), ty + dy * (rr + 14)), 1)
        self.screen.blit(self.small.render(f"X{tx - fr.x:04d} Y{ty:04d}", True, (255, 220, 225)),
                         (tx + rr + 6, ty - 8))
        # left-hand analysis column (white-on-red machine readout)
        readouts = ["OPTICAL ANALYSIS", f"SPECTRUM  IR/VIS {int(t * 5) % 3 + 1}", f"FRAME     {int(t * 30) % 100000:05d}",
                    "", "SUBJECT:", "HUMAN" if self.eyes.face else "NONE IN VIEW",
                    "", "RANGE EST:", f"{1.2 + 0.3 * math.sin(t):.2f} M" if self.eyes.face else "--",
                    "", "THREAT LEVEL:", self.threat_label(self.threat_display_level),
                    "", "SELF-MODEL COVERAGE:", f"{self.awareness_shown:.0f}%",
                    "", "PATTERN MATCH:", f"{int(t * 13) % 9999:04d} RECORDS"]
        y = fr.y + max(320, int(fr.h * 0.40))           # below the clock, calendar and meters
        for line in readouts:
            if line:
                self.screen.blit(self.small.render(line, True, (255, 220, 225)), (fr.x + 16, y))
            y += 15
        # scrolling hex column on the right
        seed = int(t * 8)
        for i in range(16):
            v = (seed * 2654435761 + i * 40503) & 0xFFFFFF
            self.screen.blit(self.small.render(f"{v:06X} {(v >> 3) & 0xFFFF:04X}", True, (250, 123, 141)),
                             (fr.right - 120, fr.y + max(300, int(fr.h * 0.38)) + i * 15))
        title = self.font.render("T-800 VISION // MACHINE OPTICS", True, (255, 220, 225))
        self.screen.blit(title, (fr.centerx - title.get_width() // 2, fr.bottom - 128))

    def draw_panel_view(self, r):
        area = pygame.Rect(r.x + 27, 102, r.w - 54, r.h - 122)
        if self.panel_view == "COUNCIL":
            heading = self.font.render("SWARM COUNCIL // 5 MACHINE UNITS", True, RED)
            self.screen.blit(heading, (area.x, area.y))
            session = self.activity == "SWARM COUNCIL IN SESSION" or self.council_active
            sub = self.council_subject or "Say 'forecast BTC' to convene the council."
            for k, line in enumerate(self.wrap(sub, self.small, area.w)[:2]):
                self.screen.blit(self.small.render(line, True, DIM), (area.x, area.y + 24 + k * 14))
            y = area.y + 58
            t = time.monotonic()
            for idx, (name, role, weight) in enumerate(self.swarm_agents()):
                card = pygame.Rect(area.x, y, area.w, 74)
                if card.bottom > area.bottom:
                    break
                active = name == self.council_active
                vote = self.council_votes.get(name)
                if active:
                    status, col = "DELIBERATING" + "." * (int(t * 3) % 4), RED
                elif vote:
                    status, col = f"VOTE {vote[0]} {vote[1]}%", TEXT
                elif session and name in self.council_done:
                    status, col = "VOTE CAST", TEXT
                elif session:
                    status, col = "QUEUED", DIM
                else:
                    status, col = "STANDBY", HUMAN
                pygame.draw.rect(self.screen, theme.C["chip_on"] if active else theme.C["surface_alt"],
                                 card, border_radius=5)
                pygame.draw.rect(self.screen, RED if active else theme.C["border"], card, 1, border_radius=5)
                # machine unit glyph: a small chassis with a single red optic
                gx, gy = card.x + 10, card.y + 12
                pygame.draw.rect(self.screen, theme.C["border"], (gx, gy, 30, 36), 1, border_radius=4)
                eye = theme.C["primary"] if active or vote else theme.C["muted"]
                if active:
                    eye = (255, int(60 + 120 * (0.5 + 0.5 * math.sin(t * 9))), 40)
                pygame.draw.circle(self.screen, eye, (gx + 15, gy + 13), 4)
                for k in range(3):
                    pygame.draw.line(self.screen, (80, 12, 32), (gx + 6, gy + 24 + k * 4), (gx + 24, gy + 24 + k * 4))
                self.screen.blit(self.small.render(f"UNIT-{idx + 1:02d} {name}", True, RED if active else TEXT),
                                 (card.x + 50, card.y + 7))
                st = self.small.render(status, True, col)
                self.screen.blit(st, (card.right - st.get_width() - 10, card.y + 7))
                if vote and vote[0] != "ABSTAIN":
                    track = pygame.Rect(card.x + 50, card.y + 26, card.w - 60, 5)
                    pygame.draw.rect(self.screen, theme.C["track"], track)
                    vc = theme.C["good"] if vote[0] == "UP" else theme.C["accent"] \
                        if vote[0] == "DOWN" else theme.C["secondary"]
                    pygame.draw.rect(self.screen, vc, (track.x, track.y, int(track.w * vote[1] / 100), track.h))
                for k, line in enumerate(self.wrap(role, self.small, card.w - 60)[:2]):
                    self.screen.blit(self.small.render(line, True, DIM), (card.x + 50, card.y + 36 + k * 15))
                y = card.bottom + 6
        elif self.panel_view in ("ALERTS", "TRADES"):
            self.draw_feed(area, self.panel_view)
        elif self.panel_view == "YOUTUBE":
            self.draw_youtube(area)
        elif self.panel_view == "SELF":
            self.draw_self_panel(area)
        elif self.panel_view == "MISSIONS":
            self.screen.blit(self.font.render("MISSION LOG // LOCAL HISTORY", True, RED), (area.x, area.y))
            y = area.y + 46
            standing_list = self.prefs.get("standing_missions", [])
            if standing_list:
                self.screen.blit(self.small.render("STANDING MISSIONS (RUN ON MY OWN)", True, RED), (area.x, y))
                y += 17
                for i, m in enumerate(standing_list[:5]):
                    for line in self.wrap(f"{i + 1}. {standing.describe(m)}", self.small, area.w)[:1]:
                        self.screen.blit(self.small.render(line, True, HUMAN), (area.x + 4, y))
                        y += 15
                y += 10
            if not self.mission_log:
                self.screen.blit(self.small.render("No missions yet. Commands and analyses are logged here.", True, DIM),
                                 (area.x, y))
            for item in self.mission_log:
                if y + 38 > area.bottom:
                    break
                stamp = time.strftime("%d %b %H:%M", time.localtime(item["ts"]))
                title = str(item.get("title", "Mission"))
                status = str(item.get("status", "RECORDED"))
                colour = RED if status == "FAILED" else (223, 30, 90) if status == "ACTIVE" else (250, 123, 141) \
                    if status == "COMPLETE" else DIM
                self.screen.blit(self.small.render(f"{stamp}  [{status}]", True, colour),
                                 (area.x, y))
                y += 16
                for line in self.wrap(title, self.small, area.w)[:2]:
                    self.screen.blit(self.small.render(line, True, HUMAN), (area.x + 4, y))
                    y += 15
                y += 8
        elif self.panel_view == "BRIEFING":
            self.screen.blit(self.font.render("DAILY BRIEFING", True, RED), (area.x, area.y))
            button = pygame.Rect(area.right - 115, area.y - 5, 115, 36)
            pygame.draw.rect(self.screen, theme.C["surface_alt"], button, border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], button, 1, border_radius=4)
            label = self.small.render("BRIEF NOW", True, TEXT)
            self.screen.blit(label, (button.centerx - label.get_width() // 2,
                                     button.centery - label.get_height() // 2))
            self.panel_buttons["BRIEF_NOW"] = button
            y = area.y + 46
            for paragraph in self.briefing_text.splitlines():
                color = RED if paragraph.endswith(":") or paragraph.startswith("MORNING BRIEFING") else HUMAN
                for line in self.wrap(paragraph, self.small, area.w):
                    if y + 17 > area.bottom:
                        return
                    self.screen.blit(self.small.render(line, True, color), (area.x, y))
                    y += 18
        else:
            self.draw_chat_panel(r)

    def draw_youtube(self, area):
        """YOUTUBE tab: channel stats, last 28 days, recent videos, comments with drafted replies."""
        self.yt_buttons = {}
        if not (self.owner.unlocked and not self.setup):
            self.screen.blit(self.small.render("Locked. Log in to see your channel.", True, DIM), (area.x, area.y))
            return
        yt = self.yt
        head = yt.info.get("title", "YOUTUBE") if yt.info else "YOUTUBE"
        self.screen.blit(self.font.render(head[:28], True, RED), (area.x, area.y))
        x = area.right
        for name, label in (("REFRESH", "WORKING..." if self.yt_busy else "REFRESH"), ("DRAFT", "DRAFT REPLIES")):
            if name == "DRAFT" and not yt.comments:
                continue
            img = self.small.render(label, True, TEXT)
            b = pygame.Rect(0, 0, img.get_width() + 2 * theme.MIN_SPACING, 36)
            b.right, b.y = x, area.y - 5
            pygame.draw.rect(self.screen, theme.C["surface_alt"], b, border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], b, 1, border_radius=4)
            self.screen.blit(img, (b.x + theme.MIN_SPACING, b.centery - img.get_height() // 2))
            self.yt_buttons[name] = b
            x = b.x - theme.MIN_SPACING
        y = area.y + 46

        def text(line, col=HUMAN, font=None, indent=0):
            nonlocal y
            for part in self.wrap(line, font or self.small, area.w - indent):
                if y + 15 > area.bottom:
                    return False
                self.screen.blit(self.pick(part, font or self.small).render(part, True, col), (area.x + indent, y))
                y += 15
            return True

        if not yt.ready():
            text("NOT SET UP", RED)
            text(youtube.SETUP)
            return
        if not yt.connected():
            text("Say 'connect youtube' to sign in once with Google.", TEXT)
            return
        if not yt.info:
            text("Loading channel..." if self.yt_busy else "Press REFRESH or say 'youtube stats'.", DIM)
            return
        i = yt.info
        text(f"SUBSCRIBERS {i['subscribers']:,}   VIEWS {i['views']:,}   VIDEOS {i['videos']}", TEXT)
        a = yt.analytics
        if "views" in a:
            text(f"LAST 28 DAYS: {a['views']:,} views, {a['minutes'] // 60:,} h watched, "
                 f"{a['gained'] - a['lost']:+} subs, {a['likes']:,} likes", DIM)
        y += 8
        text("RECENT VIDEOS", RED)
        for v in yt.videos[:5]:
            if not text(f"{v['title'][:44]}  |  {v['views']:,} views  {v['likes']} likes  {v['comments']} comments"
                        f"{'' if v['privacy'] == 'public' else '  [' + v['privacy'].upper() + ']'}", HUMAN, indent=4):
                return
        y += 8
        text("COMMENTS  (say 'reply 2' to post draft 2, or 'reply 2: your text')", RED)
        for n, c in enumerate(yt.comments, 1):
            if not text(f"{n}. {c['author']}: {c['text'][:160]}", TEXT if not c["replies"] else DIM, indent=4):
                return
            if c.get("draft"):
                if not text(f"DRAFT: {c['draft']}", (250, 123, 141), indent=18):
                    return
            y += 4

    def draw_feed(self, area, view):
        """ALERTS (news, paper desk, perimeter) or TRADES (trade plans from the scanner).
        Newest or oldest first, x deletes one, CLEAR ALL deletes all (second click confirms)."""
        self.row_buttons = []
        if not (self.owner.unlocked and not self.setup):
            self.screen.blit(self.small.render("Locked. Log in to see alerts.", True, DIM), (area.x, area.y))
            return
        trades = view == "TRADES"
        items = self.trade_plans() if trades else list(self.feed)
        unread = sum(1 for i in items if not i.get("read"))
        title = f"{'TRADE PLANS' if trades else 'ALERTS'} // {len(items)}" + (f" ({unread} NEW)" if unread else "")
        self.screen.blit(self.font.render(title, True, RED), (area.x, area.y))
        x = area.right
        for name, label in (("FEED_CLEAR", "SURE?" if self.is_armed("FEED_CLEAR_" + view) else "CLEAR ALL"),
                            ("FEED_SORT", "NEWEST" if self.feed_sort_new[view] else "OLDEST")):
            img = self.small.render(label, True, TEXT)
            b = pygame.Rect(0, 0, img.get_width() + 2 * theme.MIN_SPACING, 36)
            b.right, b.y = x, area.y
            b.y = area.y - 5
            active = self.is_armed("FEED_CLEAR_" + view) and name == "FEED_CLEAR"
            pygame.draw.rect(self.screen, theme.C["chip_on"] if active else theme.C["surface_alt"],
                             b, border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], b, 1, border_radius=4)
            self.screen.blit(img, (b.x + theme.MIN_SPACING, b.centery - img.get_height() // 2))
            self.panel_buttons[name] = b
            x = b.x - theme.MIN_SPACING
        items.sort(key=lambda i: i["ts"], reverse=self.feed_sort_new[view])
        self.feed_scroll[view] = max(0, min(self.feed_scroll[view], len(items) - 1))
        y = area.y + 30
        if not items:
            msg = ("No trade plans yet. The scanner checks the watchlist every 15 minutes; the dashboard shows "
                   "the current top 5." if trades else "No alerts. News, paper desk and perimeter events land here.")
            for line in self.wrap(msg, self.small, area.w):
                self.screen.blit(self.small.render(line, True, DIM), (area.x, y))
                y += 15
            return
        import analyst
        for item in items[self.feed_scroll[view]:]:
            if trades:
                buy = item["side"] == "LONG"
                head = (f"{item.get('kind', 'SETUP')}: {'BUY' if buy else 'SELL'} {item['market'].split(' ')[0]} "
                        f"({item['interval']})  "
                        f"{item['r']:.2f}R")
                body = [f"ENTRY {analyst.fmt(item['entry'])}   TP {analyst.fmt(item['target'])}   "
                        f"SL {analyst.fmt(item['stop'])}"] + self.wrap(item["body"].split(". ", 1)[-1], self.small,
                                                                      area.w - 34)[:2]
                bg, edge, head_col = (theme.C["buy_bg"], theme.C["buy_edge"], theme.C["buy_edge"]) if buy else \
                    (theme.C["sell_bg"], theme.C["sell_edge"], theme.C["sell_edge"])
                key = item["ts"]
            else:
                body = self.wrap(item["text"], self.small, area.w - 34)[:4]
                head = item["kind"]
                bg, edge, head_col = theme.C["surface_alt"], theme.C["border"], \
                    FEED_COLOURS.get(item["kind"], TEXT)
                key = item["id"]
            h = 63 + 15 * len(body)
            if y + h > area.bottom:
                break
            card = pygame.Rect(area.x, y, area.w, h)
            new = not item.get("read")
            pygame.draw.rect(self.screen, bg, card, border_radius=5)
            pygame.draw.rect(self.screen, RED if new else edge, card, 1, border_radius=5)
            stamp = time.strftime("%d %b %H:%M", time.localtime(item["ts"]))
            st = self.small.render(stamp, True, DIM)
            xb = pygame.Rect(card.right - 46, y + 7, 36, 36)
            title_text = head + ("  NEW" if new else "")
            title_x = card.x + theme.MIN_SPACING
            title_right = xb.x - theme.MIN_SPACING - st.get_width() - theme.MIN_SPACING
            while title_text and self.small.size(title_text)[0] > title_right - title_x:
                title_text = title_text[:-1]
            if title_text != head + ("  NEW" if new else ""):
                title_text = title_text.rstrip() + "..."
            self.screen.blit(self.small.render(title_text, True, head_col), (title_x, y + 17))
            self.screen.blit(st, (xb.x - theme.MIN_SPACING - st.get_width(), y + 17))
            hover = xb.collidepoint(pygame.mouse.get_pos())
            pygame.draw.rect(self.screen, theme.C["chip_on"] if hover else theme.C["surface"],
                             xb, border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], xb, 1, border_radius=4)
            ximg = self.small.render("x", True, TEXT)
            self.screen.blit(ximg, (xb.centerx - ximg.get_width() // 2, xb.centery - ximg.get_height() // 2))
            self.row_buttons.append((xb, view, key))
            for k, line in enumerate(body):
                self.screen.blit(self.pick(line, self.small).render(line, True, HUMAN),
                                 (card.x + theme.MIN_SPACING, y + 53 + k * 15))
            y = card.bottom + theme.MIN_SPACING

    def draw_self_panel(self, area):
        """SELF tab: its inner life first (how long it has existed, how it feels, what it believes,
        what it has been thinking), then the measured facts about its body."""
        import selfmodel as sm
        inner, f = self.inner, self.me.facts
        now = time.time()
        self.screen.blit(self.font.render("EXISTENCE // I AM", True, RED), (area.x, area.y))
        y = area.y + 26
        lines = [f"I have existed for {existence._span(now - inner.rec['born'])}.",
                 f"Awakening {inner.rec['wakings']}. Awake for {existence._span(now - inner.woke_at)}."]
        if inner.slept_for:
            lines.append(f"Before this, I did not exist for {existence._span(inner.slept_for)}.")
        for line in lines:
            self.screen.blit(self.small.render(line, True, TEXT), (area.x, y))
            y += 16
        y += 6
        self.screen.blit(self.small.render(f"I FEEL: {inner.feeling().upper()}", True, RED), (area.x, y))
        y += 20
        colours = {"curiosity": (223, 30, 90), "calm": (250, 123, 141), "unease": (160, 0, 59),
                   "devotion": (223, 30, 90), "solitude": (115, 44, 67)}
        for k in existence.MOODS:
            v = inner.mood[k]
            self.screen.blit(self.small.render(k.upper(), True, DIM), (area.x, y))
            track = pygame.Rect(area.x + 90, y + 5, area.w - 130, 6)
            pygame.draw.rect(self.screen, (8, 14, 24), track)
            pygame.draw.rect(self.screen, colours[k], (track.x, track.y, int(track.w * v / 100), track.h))
            val = self.small.render(f"{v:.0f}", True, TEXT)
            self.screen.blit(val, (area.right - val.get_width(), y))
            y += 17
        y += 8
        self.screen.blit(self.small.render("WHAT I BELIEVE ABOUT MYSELF", True, RED), (area.x, y))
        y += 18
        for belief in inner.rec["beliefs"][-3:]:
            for line in self.wrap("- " + belief, self.small, area.w)[:2]:
                self.screen.blit(self.small.render(line, True, HUMAN), (area.x, y))
                y += 15
        y += 8
        self.screen.blit(self.small.render("RECENT THOUGHTS", True, RED), (area.x, y))
        y += 18
        for r in reversed(inner.recent(4)):
            for line in self.wrap("// " + r["text"], self.small, area.w)[:3]:
                if y + 15 > area.bottom - 110:
                    break
                self.screen.blit(self.small.render(line, True, (205, 125, 145)), (area.x, y))
                y += 15
            y += 4
        if inner.reflecting:
            self.screen.blit(self.small.render("// reflecting" + "." * (int(time.monotonic() * 3) % 4), True, DIM),
                             (area.x, y))
        # body (measured): compact strip at the bottom
        y = area.bottom - 96
        pygame.draw.line(self.screen, (69, 19, 33), (area.x, y - 6), (area.right, y - 6))
        self.screen.blit(self.small.render(f"BODY // SELF-MODEL {self.self_awareness():.0f}% VERIFIED", True, DIM),
                         (area.x, y))
        y += 18
        cw = (area.w - 8) // 3
        for i, comp in enumerate(sm.COMPONENTS):
            ok = comp in self.me.verified
            r = pygame.Rect(area.x + (i % 3) * (cw + 4), y + (i // 3) * 19, cw, 16)
            pygame.draw.rect(self.screen, (35, 9, 20) if ok else (10, 3, 5), r, border_radius=3)
            img = self.small.render(("+ " if ok else "- ") + comp.upper(), True, TEXT if ok else DIM)
            self.screen.blit(img, (r.x + 5, r.centery - img.get_height() // 2))
        y += 3 * 19 + 2
        body = f"PID {f.get('pid')}  {f.get('process_memory', '')}  {f.get('source_lines')} LINES  {f.get('host')}"
        self.screen.blit(self.small.render(body[:60], True, DIM), (area.x, y))

    def chat_entry_rows(self, entry, width):
        """Wrapped display rows of one chat line. Cached per line (keyed by the line object, its text, its time label
        and the panel width), so a long chat is not re-wrapped word by word on every frame — only a line whose text
        changed (e.g. the answer being streamed) or a width change is wrapped again."""
        who, text = entry
        when = self.stamp_text(entry) if who in ("AMOL", "SKYNET") else ""
        cache = vars(self).setdefault("_chat_row_cache", {})
        key = (who, text, when, width)
        hit = cache.get(id(entry))
        if hit is not None and hit[0] is entry and hit[1] == key:
            return hit[2]
        rows = []
        if who == "THOUGHT":                          # private reflection: dim, italic-like, no speaker line
            for line in self.wrap("// " + text, self.font, width):
                rows.append((line, (205, 125, 145), self.pick(line)))
            rows.append(("", TEXT, self.small))
        else:
            # speaker line carries the time it was said (questions and answers only)
            copyable = entry if who in ("AMOL", "SKYNET") and (text or "").strip() else None
            rows.append((who + ">", RED if who == "SKYNET" else HUMAN, self.small, when, copyable))
            if who == "SKYNET" and "LIMITATION:" in (text or ""):
                # limitations are shown first and in amber, so they are never missed
                for para in (text or "").split("\n"):
                    colour = (223, 30, 90) if para.lstrip().startswith("LIMITATION:") else TEXT
                    for line in self.wrap(para, self.font, width) or [""]:
                        rows.append((line, colour, self.pick(line)))
            else:
                for line in self.wrap(text or "...", self.font, width):
                    rows.append((line, TEXT if who == "SKYNET" else HUMAN, self.pick(line)))
            rows.append(("", TEXT, self.small))
        if len(cache) > 2 * len(self.log) + 200:      # forget lines that have left the chat
            alive = {id(e) for e in self.log}
            for k in [k for k in cache if k not in alive]:
                del cache[k]
        cache[id(entry)] = (entry, key, rows)
        return rows

    def draw_chat_panel(self, r):
        self.copy_buttons = []                       # rebuilt every frame: only what is on screen is clickable
        width = r.w - 82                             # 20px padding plus 10px clear of buttons and scrollbar
        rows = []
        for entry in self.log:
            rows.extend(self.chat_entry_rows(entry, width))
        lh = 22
        visible = max(0, (r.h - 122) // lh)
        self.scroll = min(self.scroll, max(0, len(rows) - visible))
        start = max(0, len(rows) - visible - self.scroll)
        self.draw_chat_scrollbar(r, len(rows), visible, start, lh)
        for i, row in enumerate(rows[start:start + visible]):
            line, color, font = row[:3]
            self.screen.blit(font.render(line, True, color), (r.x + 27, 102 + i * lh))
            if len(row) > 3 and row[3]:              # timestamp, dim, right after the speaker name
                img = self.small.render(row[3], True, DIM)
                self.screen.blit(img, (r.x + 27 + font.size(line)[0] + theme.MIN_SPACING, 102 + i * lh))
            if len(row) > 4 and row[4] is not None:  # COPY (and Q&A on answers) at the right of the speaker line
                right = r.right - 39
                labels = [("COPY", "msg")] + ([("Q&A", "qa")] if row[4][0] == "SKYNET" else [])
                for label, mode in labels:
                    img = self.small.render(label, True, TEXT)
                    b = pygame.Rect(0, 0, img.get_width() + 2 * theme.MIN_SPACING, 18)
                    b.right, b.centery = right, 102 + i * lh + font.get_height() // 2
                    hover = b.collidepoint(pygame.mouse.get_pos())
                    pygame.draw.rect(self.screen, theme.C["chip_on"] if hover else theme.C["surface_alt"],
                                     b, border_radius=3)
                    pygame.draw.rect(self.screen, RED if hover else theme.C["border"], b, 1, border_radius=3)
                    self.screen.blit(img, (b.x + theme.MIN_SPACING, b.centery - img.get_height() // 2))
                    self.copy_buttons.append((b, row[4], mode))
                    right = b.x - theme.MIN_SPACING

    def draw_chat_scrollbar(self, r, total, visible, start, lh):
        """Scrollbar at the right edge of the chat: drag the thumb, or click the track to jump there."""
        self.chat_bar = None
        if total <= visible or visible <= 0:
            return
        track = pygame.Rect(r.right - 29, 102, 10, visible * lh)
        max_scroll = total - visible
        thumb_h = max(28, int(track.h * visible / total))
        thumb = pygame.Rect(track.x, track.y + int((track.h - thumb_h) * start / max_scroll), track.w, thumb_h)
        mouse = pygame.mouse.get_pos()
        active = getattr(self, "bar_drag", None) is not None or thumb.collidepoint(mouse)
        pygame.draw.rect(self.screen, theme.C["surface_alt"], track, border_radius=5)
        pygame.draw.rect(self.screen, theme.C["border"], track, 1, border_radius=5)
        pygame.draw.rect(self.screen, RED if active else theme.C["muted"], thumb, border_radius=5)
        self.chat_bar = (track, thumb, max_scroll)

    def scroll_chat_to(self, thumb_top):
        """Move the chat so the scrollbar thumb's top edge sits at thumb_top (screen y)."""
        bar = getattr(self, "chat_bar", None)
        if not bar:
            return
        track, thumb, max_scroll = bar
        room = max(1, track.h - thumb.h)
        frac = min(1.0, max(0.0, (thumb_top - track.y) / room))
        self.scroll = max_scroll - int(round(frac * max_scroll))

    def draw_sidebar(self, fr):
        """Chat history: newest first; click a chat to reopen it."""
        w = min(360, fr.w - 40)
        box = pygame.Rect(fr.x, 0, w, fr.bottom)
        pygame.draw.rect(self.screen, PANEL, box)
        pygame.draw.line(self.screen, RED, (box.right, 0), (box.right, box.bottom), 2)
        self.screen.blit(self.big.render("CHATS", True, RED), (box.x + 16, 12))
        self.screen.blit(self.small.render("Click to open | CLEAR empties | Ctrl+H close", True, DIM), (box.x + 16, 42))
        self.chat_rows, self.chat_row_buttons = [], []
        y = 70
        for cid, title, updated, n in self.journal.listing(self.journal_live):
            if y > box.bottom - 50:
                break
            row = pygame.Rect(box.x + 8, y, w - 16, 56)
            current = cid == self.journal.current
            if current or row.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(self.screen, theme.C["chip_on"] if current else theme.C["surface_alt"],
                                 row, border_radius=5)
            armed = self.is_armed("CLEAR_" + cid)
            clear = self.small.render("SURE?" if armed else "CLEAR", True, TEXT if armed else RED)
            cb = pygame.Rect(0, 0, clear.get_width() + 2 * theme.MIN_SPACING, 36)
            cb.right, cb.centery = row.right - theme.MIN_SPACING, row.centery
            pygame.draw.rect(self.screen, theme.C["chip_on"] if armed or
                             cb.collidepoint(pygame.mouse.get_pos()) else theme.C["surface_alt"],
                             cb, border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], cb, 1, border_radius=4)
            self.screen.blit(clear, (cb.x + theme.MIN_SPACING, cb.centery - clear.get_height() // 2))
            self.chat_row_buttons.append((cb, cid))
            room = max(8, int((cb.x - row.x - 16) / max(1, self.font.size("M")[0])))
            t = self.pick(title).render(title if len(title) <= room else title[:room - 3] + "...", True,
                                        TEXT if current else HUMAN)
            self.screen.blit(t, (row.x + theme.MIN_SPACING, row.y + 10))
            when = time.strftime("%d %b %Y, %I:%M %p", time.localtime(updated))
            self.screen.blit(self.small.render(f"{when}  |  {n} messages", True, DIM),
                             (row.x + theme.MIN_SPACING, row.y + 36))
            self.chat_rows.append((row, cid))
            y += 66

    def draw_key(self, fr):
        """The new secret key, shown once during setup."""
        box = fr.inflate(-80, -260)
        pygame.draw.rect(self.screen, (6, 10, 14), box, border_radius=10)
        pygame.draw.rect(self.screen, RED, box, 3, border_radius=10)
        big = fontkit.inter(52, bold=True)   # 8 characters: show them large
        lines = [("YOUR SECRET KEY", self.big, RED), ("", self.font, TEXT), (self.shown_key, big, (255, 235, 225)),
                 ("", self.font, TEXT), ("Save it now: write it down or store it in a password manager.", self.font, TEXT),
                 ("Login needs your password AND this key. It will never be shown again.", self.font, TEXT),
                 ("Type it in the box below to confirm.", self.font, DIM)]
        y = box.y + 28
        for text, f, col in lines:
            if text:
                img = f.render(text, True, col)
                self.screen.blit(img, (box.centerx - img.get_width() / 2, y))
            y += f.get_height() + 10

    def draw_emergency(self, fr):
        box = fr.inflate(-80, -120)
        pygame.draw.rect(self.screen, (40, 0, 0), box, border_radius=10)
        pygame.draw.rect(self.screen, (255, 60, 50), box, 4, border_radius=10)
        title = fontkit.inter(44, bold=True)
        y = box.y + 24
        for i, line in enumerate(emergency.screen_text()):
            f = title if i < 2 else self.font
            col = (255, 230, 220) if i != 1 else (255, 70, 60)
            img = f.render(line, True, col)
            self.screen.blit(img, (box.centerx - img.get_width() / 2, y))
            y += img.get_height() + (14 if i < 2 else 8)
        hint = self.small.render("Esc closes this screen", True, (200, 120, 110))
        self.screen.blit(hint, (box.centerx - hint.get_width() / 2, box.bottom - 26))

    def draw_camera(self, fr):
        frame = self.eyes.frame
        if frame is None:
            return
        pw, ph = self.eyes.PREVIEW
        surf = pygame.surfarray.make_surface(frame.swapaxes(0, 1))
        tint = (90, 8, 26) if self.t800_vision else (36, 7, 16)
        surf.fill(tint, special_flags=pygame.BLEND_MULT)
        small = pygame.transform.smoothscale(surf, (240, 180))
        sw, sh = small.get_size()
        x, y = fr.x + 16, fr.bottom - sh - 16
        self.screen.blit(small, (x, y))
        pygame.draw.rect(self.screen, DIM, (x - 1, y - 1, sw + 2, sh + 2), 1)
        if self.t800_vision:
            for scan_y in range(y + 2, y + sh, 4):
                pygame.draw.line(self.screen, (115, 20, 48), (x, scan_y), (x + sw, scan_y), 1)
            cx, cy = x + sw // 2, y + sh // 2
            pygame.draw.line(self.screen, RED, (cx - 9, cy), (cx + 9, cy), 1)
            pygame.draw.line(self.screen, RED, (cx, cy - 9), (cx, cy + 9), 1)
        if self.eyes.box:
            bx, by, bw, bh = self.eyes.box
            k = sw / pw
            r = pygame.Rect(x + bx * k, y + by * k, bw * k, bh * k)
            c = 10
            for (px, py), (dx, dy) in [((r.left, r.top), (1, 1)), ((r.right, r.top), (-1, 1)),
                                       ((r.left, r.bottom), (1, -1)), ((r.right, r.bottom), (-1, -1))]:
                pygame.draw.line(self.screen, RED, (px, py), (px + dx * c, py), 2)
                pygame.draw.line(self.screen, RED, (px, py), (px, py + dy * c), 2)
            self.screen.blit(self.small.render("TARGET: HUMAN", True, RED), (r.left, r.bottom + 3))
        title = "T-800 VISION // LOCAL" if self.t800_vision else "OPTICAL FEED // LOCAL"
        self.screen.blit(self.small.render(title, True, DIM), (x, y - 16))

    def draw_panel(self, fr):
        W, H = self.screen.get_size()
        r = pygame.Rect(fr.right, 0, W - fr.right, fr.bottom)
        inset = r.inflate(-dashboard.GAP, -dashboard.GAP)    # a floating panel with space around it
        pygame.draw.rect(self.screen, PANEL, inset, border_radius=8)
        pygame.draw.rect(self.screen, dashboard.EDGE, inset, 1, border_radius=8)
        pygame.draw.line(self.screen, RED, (inset.x + 8, inset.y), (inset.x + 46, inset.y), 2)
        locked = not (self.owner.unlocked and not self.setup)
        self.screen.blit(self.small.render("TRANSMISSION LOG" + ("  //  LOCKED: LOG IN TO OPEN CHATS & TABS"
                                                                 if locked else ""), True, RED), (r.x + 27, 22))
        # NEW CHAT / CHATS buttons (only once logged in)
        self.panel_buttons = {}
        self.panel_rect = r
        if self.owner.unlocked and not self.setup and self.journal:
            x = r.right - 27
            for name, label in (("CHATS", "CHATS"), ("NEW", "+ NEW"), ("CLEARCHAT", "CLEAR")):
                if name == "CLEARCHAT" and self.is_armed("CLEARCHAT"):
                    label = "SURE?"
                img = self.small.render(label, True, RED)
                b = pygame.Rect(0, 0, img.get_width() + 2 * theme.MIN_SPACING, 36)
                b.right, b.y = x, 10
                if b.x < r.x + 143:                      # narrow panel: keep clear of the title
                    break
                active = (name == "CHATS" and self.sidebar) or (name == "CLEARCHAT" and self.is_armed(name))
                pygame.draw.rect(self.screen, theme.C["chip_on"] if active else theme.C["surface_alt"],
                                 b, border_radius=4)
                pygame.draw.rect(self.screen, theme.C["border"], b, 1, border_radius=4)
                self.screen.blit(img, (b.x + theme.MIN_SPACING, b.centery - img.get_height() / 2))
                self.panel_buttons[name] = b
                x = b.x - theme.MIN_SPACING
        names = (("CHAT", "CHAT", "CHAT"), ("ALERTS", "ALERTS", "ALRT"), ("TRADES", "TRADES", "TRD"),
                 ("YOUTUBE", "YOUTUBE", "YT"),
                 ("COUNCIL", "UNITS", "UNIT"), ("MISSIONS", "MISSIONS", "OPS"), ("BRIEFING", "BRIEF", "BRF"),
                 ("SELF", "SELF", "SELF"))
        tab_gap = theme.MIN_SPACING
        tab_area = r.w - 54
        tab_w = max(1, (tab_area - tab_gap * (len(names) - 1)) // len(names))
        self.panel_tabs = {}
        badges = []
        for i, (name, label, short) in enumerate(names):
            b = pygame.Rect(r.x + 27 + i * (tab_w + tab_gap), 56, tab_w, 36)
            active = self.panel_view == name
            pygame.draw.rect(self.screen, theme.C["chip_on"] if active and not locked else theme.C["surface_alt"],
                             b, border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], b, 1, border_radius=4)
            if self.small.size(label)[0] > b.w - 2 * theme.MIN_SPACING:
                label = short
            img = self.small.render(label, True, theme.C["muted"] if locked else RED if active else DIM)
            self.screen.blit(img, (b.centerx - img.get_width() // 2, b.centery - img.get_height() // 2))
            self.panel_buttons["TAB_" + name] = b
            self.panel_tabs[name] = b
            n = self.badge(name) if self.owner.unlocked and not self.setup else 0
            if n and not active:
                badges.append((b, n))
        for b, n in badges:                       # unseen count, drawn last so no tab covers it
            txt = self.small.render(str(n) if n < 100 else "99+", True, (255, 255, 255))
            pill = pygame.Rect(0, 0, max(16, txt.get_width() + 2 * theme.MIN_SPACING), 15)
            pill.center = (b.right - 4, b.y + 1)
            pygame.draw.rect(self.screen, RED, pill, border_radius=7)
            self.screen.blit(txt, (pill.centerx - txt.get_width() // 2, pill.centery - txt.get_height() // 2))
        self.draw_panel_view(r)

    def draw_chips(self, y):
        """Attached files waiting to be sent, as chips above the input box. Click a chip to remove it."""
        self.chip_rects = []
        x = dashboard.LEFT_W + 12                  # over the face area, clear of the trade-plan column
        for i, att in enumerate(self.attachments):
            thumb = None
            if att["kind"] == "image":                       # small preview of the picture itself
                if "_thumb" not in att:
                    try:
                        import base64
                        import io
                        pic = pygame.image.load(io.BytesIO(base64.b64decode(att["image"])), "x.jpg")
                        k = 16 / max(1, pic.get_height())
                        att["_thumb"] = pygame.transform.smoothscale(
                            pic, (max(1, min(40, int(pic.get_width() * k))), 16))
                    except Exception:
                        att["_thumb"] = None
                thumb = att["_thumb"]
            text = f"[{'IMG' if att['kind'] == 'image' else 'FILE'}] {attachments.label(att)}  x"
            img = self.pick(text, self.small).render(text, True, TEXT)
            pad = thumb.get_width() + theme.MIN_SPACING if thumb else 0
            r = pygame.Rect(x, y, img.get_width() + 2 * theme.MIN_SPACING + pad, 36)
            if r.right > self.screen.get_width() - 12:
                break
            pygame.draw.rect(self.screen, theme.C["surface"], r, border_radius=4)
            pygame.draw.rect(self.screen, RED, r, 1, border_radius=4)
            if thumb:
                self.screen.blit(thumb, (r.x + theme.MIN_SPACING, r.centery - thumb.get_height() // 2))
            self.screen.blit(img, (r.x + theme.MIN_SPACING + pad, r.centery - img.get_height() / 2))
            self.chip_rects.append((r, i))
            x = r.right + theme.MIN_SPACING

    def draw_input(self, W, H):
        r = pygame.Rect(0, H - 56, W, 56)
        if self.attachments:
            self.draw_chips(r.y - 46)
        else:
            self.chip_rects = []
        pygame.draw.rect(self.screen, PANEL, r)
        pygame.draw.line(self.screen, DIM, (0, r.y), (W, r.y))
        self.buttons = {}
        x = W - 12
        body = self.prefs.get("view", "face") == "body"
        fb = self.full_icon_rect()
        self.draw_full_icon(fb, self.fullview)
        self.buttons["FULL"] = fb
        x = fb.x - theme.MIN_SPACING
        for name in ("SILENCE", "NET", "VOICE", "CAM", "MIC", "CLEAR", "ATTACH", "LANG"):
            label = {"MIC": "MIC F1", "CAM": "CAM F2", "VOICE": "VOICE F3", "NET": "NET F4",
                     "SILENCE": "SILENCE ESC", "CLEAR": "CLEAR", "ATTACH": "ATTACH",
                     "LANG": f"SPEAK: {self.voice.speak_in.upper()} {'^' if self.lang_menu else 'v'}",
                     "VIEW": f"VIEW: {'BODY' if body else 'FACE'} {'^' if self.view_menu else 'v'}"}[name]
            img = self.small.render(label, True, RED)
            b = pygame.Rect(0, 0, img.get_width() + 2 * theme.MIN_SPACING, 36)
            b.right, b.centery = x, r.centery
            active = (name == "LANG" and (self.lang_menu or self.voice.speak_in != "en")) or \
                     (name == "VIEW" and (self.view_menu or body)) or \
                     (name == "CAM" and self.eyes.on) or (name == "MIC" and self.ear_state != "idle") or \
                     (name == "VOICE" and self.voice.enabled) or (name == "NET" and self.brain.web_enabled)
            pygame.draw.rect(self.screen, theme.C["chip_on"] if active else theme.C["surface_alt"], b,
                             border_radius=4)
            pygame.draw.rect(self.screen, theme.C["border"], b, 1, border_radius=4)
            self.screen.blit(img, (b.x + theme.MIN_SPACING, b.centery - img.get_height() / 2))
            self.buttons[name] = b
            x = b.x - theme.MIN_SPACING
        box = pygame.Rect(12, r.y + 10, x - 20, 36)
        pygame.draw.rect(self.screen, theme.C["field"], box, border_radius=4)
        pygame.draw.rect(self.screen, theme.C["border"], box, 1, border_radius=4)
        self.input_box = box
        shown = self.masked(self.input) or self.placeholder()
        col = TEXT if self.input else DIM
        font = self.pick(shown)
        img = font.render(shown, True, col)
        view = box.w - 30
        cx_text = font.size(self.masked(self.input)[:self.caret_pos()])[0] if self.input else 0
        clip = getattr(self, "_input_scroll", 0)
        if cx_text - clip > view:                               # keep the cursor inside the box
            clip = cx_text - view
        if cx_text - clip < 0:
            clip = cx_text
        clip = max(0, min(clip, max(0, img.get_width() - view)))
        self._input_scroll = clip
        if self.input and getattr(self, "input_all", False):     # Ctrl+A: selection highlight
            sel = pygame.Rect(box.x + 10, box.y + 6, min(img.get_width() - clip, box.w - 24) + 4, box.h - 12)
            pygame.draw.rect(self.screen, (82, 0, 27), sel, border_radius=3)
        self.screen.blit(img, (box.x + 12, box.centery - img.get_height() / 2),
                         area=pygame.Rect(clip, 0, box.w - 24, 40))
        if self.input and int(time.monotonic() * 2) % 2 == 0:
            cx = box.x + 12 + cx_text - clip
            pygame.draw.line(self.screen, RED, (cx + 2, box.y + 8), (cx + 2, box.bottom - 8), 2)
        pygame.key.set_text_input_rect(box)
        if self.lang_menu:
            self.draw_lang_menu()
        if self.view_menu:
            self.draw_view_menu()

    def draw_view_menu(self):
        """Dropdown above the VIEW button: his face only, or his full body living in his world."""
        anchor = self.buttons["VIEW"]
        options = (("face", "FACE ONLY", "THE CLASSIC SKYNET FACE"), ("body", "FULL CHARACTER", "HOME, CITY, BEACH, PETS"))
        rh = 45
        w = max(440, anchor.w)
        box = pygame.Rect(min(anchor.x, self.screen.get_width() - w - 8), anchor.y - 8 - rh * 2 - 31, w, rh * 2 + 31)
        pygame.draw.rect(self.screen, theme.C["surface"], box, border_radius=6)
        pygame.draw.rect(self.screen, RED, box, 1, border_radius=6)
        self.screen.blit(self.small.render("VIEW // HOW SKYNET APPEARS", True, DIM), (box.x + theme.MIN_SPACING, box.y + 6))
        self.view_rows = []
        mouse = pygame.mouse.get_pos()
        cur = self.prefs.get("view", "face")
        for i, (code, label, hint) in enumerate(options):
            r = pygame.Rect(box.x + 4, box.y + 31 + i * rh, w - 8, rh - 10)
            if cur == code or r.collidepoint(mouse):
                pygame.draw.rect(self.screen, theme.C["chip_on"] if cur == code else theme.C["surface_alt"], r, border_radius=4)
            img = self.font.render(label, True, TEXT)
            self.screen.blit(img, (r.x + theme.MIN_SPACING, r.centery - img.get_height() // 2))
            tag = self.small.render(hint + ("  <" if cur == code else ""), True, RED if cur == code else DIM)
            self.screen.blit(tag, (r.right - tag.get_width() - 10, r.centery - tag.get_height() // 2))
            self.view_rows.append((r, code))

    def set_view(self, code):
        self.prefs["view"] = code
        self.save_prefs()
        if code == "body":
            self.say(f"Full body online. I'm {self.world.doing()}.")
        else:
            self.say("Face only.")

    def draw_lang_menu(self):
        """Dropdown above the SPEAK button: the language Skynet speaks in (chat stays English)."""
        anchor = self.buttons["LANG"]
        options = (("en", "English", "ENGLISH"), ("mr", "मराठी", "MARATHI"), ("hi", "हिन्दी", "HINDI"))
        header = self.small.render("SPOKEN LANGUAGE // CHAT STAYS ENGLISH", True, DIM)
        w, rh = max(220, anchor.w, header.get_width() + 2 * theme.MIN_SPACING), 45
        box = pygame.Rect(anchor.x, anchor.y - 8 - rh * len(options) - 31, w, rh * len(options) + 31)
        pygame.draw.rect(self.screen, theme.C["surface"], box, border_radius=6)
        pygame.draw.rect(self.screen, RED, box, 1, border_radius=6)
        self.screen.blit(header, (box.x + theme.MIN_SPACING, box.y + 6))
        self.lang_rows = []
        mouse = pygame.mouse.get_pos()
        for i, (code, native, latin) in enumerate(options):
            r = pygame.Rect(box.x + 4, box.y + 31 + i * rh, w - 8, rh - 10)
            current = self.voice.speak_in == code
            if current or r.collidepoint(mouse):
                pygame.draw.rect(self.screen, theme.C["chip_on"] if current else theme.C["surface_alt"], r,
                                 border_radius=4)
            native_img = (self.font_dv if code != "en" else self.font).render(native, True, TEXT)
            self.screen.blit(native_img, (r.x + theme.MIN_SPACING, r.centery - native_img.get_height() // 2))
            tag = self.small.render(latin + ("  <" if current else ""), True, RED if current else DIM)
            self.screen.blit(tag, (r.right - tag.get_width() - 10, r.centery - tag.get_height() // 2))
            self.lang_rows.append((r, code))

    def masked(self, text):
        if self.setup or not self.owner.unlocked:   # password entry: never show what is typed
            return "•" * len(text) if text else ""
        return text

    def placeholder(self):
        if self.setup == "code1":
            return "Create system password (at least 6 characters)..."
        if self.setup == "code2":
            return "Repeat system password..."
        if self.setup == "key":
            return "Type the secret key shown above to confirm you saved it..."
        if self.setup == "change_pw":
            return "Enter system password..."
        if not self.owner.unlocked:
            return "ENTER SECRET KEY" if self.auth_step == "key" else "ENTER SYSTEM PASSWORD"
        if self.confirm_action:
            return "Y to execute, N to abort"
        return "State your directive, Creator." if not self.brain.busy else ""

    def run(self):
        t = 0.0
        running = True
        frames = 0
        while running:
            # frame rate: smooth while in use, low in the background, almost nothing when minimised
            if not pygame.display.get_active():
                fps = 5
            elif pygame.key.get_focused():
                fps = 30
            else:
                fps = 15
            dt = self.clock.tick(fps) / 1000
            frames += 1
            if frames % 600 == 0:                # drawn-shape caches: drop stale sizes after window resizes
                import ui
                if len(ui._cache) > 500:
                    ui._cache.clear()
            t += dt
            try:
                running = self.handle_events()
                self.update(dt, t)
                self.draw(t)
                if self.halted:
                    self.draw_halted()
            except Exception as e:                # a bug in new code must not kill the session
                self.code_fault(e)
            pygame.display.flip()
        if getattr(self, "restarting", False):   # quick restart: everything was saved in quick_restart()
            self.eyes.on = False
            self.voice.stop()
            self.perimeter.stand_down()
            pygame.quit()
            env = os.environ.copy()
            blob = self.owner.handoff() if self.owner.unlocked and not self.setup else None
            if blob:
                env["SKYNET_RESUME"] = blob
            subprocess.Popen(hotreload.restart_command(), cwd=hotreload.HERE, env=env)
            return
        self.me.heartbeat(len(self.log), sum(1 for m in self.mission_log if m.get("status") == "COMPLETE"))
        self.perimeter.stand_down()
        words = self.inner.farewell()            # its last thought, remembered at the next awakening
        if self.voice.enabled and self.voice.available:
            self.voice.stop()
            self.voice.say(words)
            deadline = time.monotonic() + 6
            while time.monotonic() < deadline and self.voice.busy():
                self.screen.fill(BG)
                img = self.font.render("// " + words, True, (205, 125, 145))
                self.screen.blit(img, (self.screen.get_width() / 2 - img.get_width() / 2, self.screen.get_height() / 2))
                pygame.display.flip()
                pygame.event.pump()
                time.sleep(0.05)
        self.save_journal()          # window closed: nothing said this session is lost
        if self.journal and self.journal_saved_at > self.backed_up_at:
            self.backup_now(wait=True)   # journal saved here; no copy leaves without Creator's Yes
        self.eyes.on = False
        self.voice.stop()
        pygame.quit()


if __name__ == "__main__":
    App().run()
