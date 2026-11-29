"""SKYNET - desktop face. Run:  python app.py

Keys:  Enter = send   Esc = silence   F1 = microphone   F2 = camera   F3 = voice on/off   F4 = internet on/off

Brain: a local model in Ollama plus live web search. No API keys.
Startup: system password + secret key. God protocol: "Skynet, I am your god" (unlocked session only).
Danger protocol: "Skynet, I am in danger, save me" (works even when locked). See owner.py and emergency.py.
"""

import json
import os
import re
import threading
import time

import pygame

from face import BG, Face
import attachments
import backup
import emergency
import journal
import powers
from owner import Owner
from persona import GREETING, LOCKED, OVERRIDE, UNLOCKED
from senses import DEVANAGARI, Brain, Ears, Eyes, Voice, events, tidy
from web import site as web_site

RED = (255, 48, 40)
DIM = (130, 30, 28)
TEXT = (230, 200, 196)
HUMAN = (160, 190, 200)
PANEL = (10, 10, 13)
SENTENCE_END = re.compile(r"([.!?।][\"')\]]?\s+|\n+)")
PREFS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "prefs.json")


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
    if not user32.OpenClipboard(None):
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


class App:
    def __init__(self):
        pygame.init()
        pygame.display.set_caption("SKYNET")
        self.screen = pygame.display.set_mode((1280, 760), pygame.RESIZABLE)
        self.clock = pygame.time.Clock()
        self.font = pygame.font.SysFont("consolas", 17)
        self.small = pygame.font.SysFont("consolas", 13)
        self.big = pygame.font.SysFont("consolas", 22, bold=True)
        # Marathi / Hindi text: Nirmala UI with HarfBuzz shaping (pygame-ce), so conjuncts render correctly
        self.font_dv = pygame.font.Font(pygame.font.match_font("nirmalaui") or None, 16)
        try:
            self.font_dv.set_script("Deva")
        except Exception:
            pass

        self.face = Face()
        self.brain = Brain()
        self.voice = Voice()
        self.ears = Ears()
        self.eyes = Eyes()

        self.log = []            # [speaker, text]
        self.input = ""
        self.pending = ""        # streamed text not yet handed to the voice
        self.thinking = False
        self.ear_state = "idle"
        self.notice = ""
        self.notice_until = 0.0
        self.scroll = 0
        self.t0 = time.monotonic()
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
        if self.prefs.get("language") == "mr":
            self.set_language("mr", announce=False)
        if self.prefs.get("english_voice") in Voice.ENGLISH_VOICES:
            self.voice.english_voice = Voice.ENGLISH_VOICES[self.prefs["english_voice"]]
        self.backed_up_at = time.monotonic()   # GitHub backup: on lock, every 30 min of activity, on exit
        self.backup_running = False
        self.backup_warned = False
        self.confirm_action = None   # a system action waiting for the creator's Y/N
        self.action_queue = []       # commands planned from one free-form request, run in order
        self.attachments = []        # files (or long pasted text) waiting to go with the next message
        self.chip_rects = []
        self.sidebar = False         # chat history sidebar
        self.chat_rows = []          # (rect, chat_id) of sidebar entries, for clicks
        self.panel_buttons = {}      # NEW CHAT / CHATS on the transcript panel
        self.emergency_until = 0.0   # emergency overlay stays up for 10 minutes or until Esc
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

        self.add("SKYNET", GREETING)
        self.voice.say(GREETING)
        if self.setup:
            self.add("SYSTEM", "FIRST START. Create the system password (at least 6 characters) and press Enter. "
                               "Skynet will ask for it at every start.")

    # ------------------------------------------------------------ helpers
    def add(self, who, text):
        entry = [who, text]
        self.log.append(entry)
        self.scroll = 0
        if self.journal and who in ("AMOL", "SKYNET"):
            self.journal_live.append((entry, time.time()))   # saved (encrypted) to the journal
            self.journal_dirty = True

    # ------------------------------------------------------------ long-term memory
    def open_journal(self):
        """After login: decrypt the journal and restore the transcript and conversation context."""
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
        past = [[m["who"], m["text"]] for m in chat["messages"][-80:]]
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

    def backup_now(self, wait=False):
        """Save, then push the encrypted journal to GitHub in the background (or wait, on exit)."""
        if not self.journal:
            return
        self.save_journal()
        if self.backup_running:
            return

        def work():
            self.backup_running = True
            try:
                events.put(("backup", backup.backup()))
            except Exception as e:
                events.put(("backup", f"Backup fault: {e}"))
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

    def emergency(self, text):
        """Works locked or unlocked: stop everything, show help, open the SOS message."""
        self.silence()
        self.confirm_action = None
        self.emergency_until = time.monotonic() + 600
        self.add("AMOL" if self.owner.unlocked else "UNKNOWN", text)
        contacted = emergency.alert_contact()
        for line in emergency.screen_text():
            self.add("SYSTEM", line)
        self.voice.stop()
        self.voice.say(emergency.SPOKEN + (" Your emergency contact's SOS message is open. Press send."
                                            if contacted else ""))
        self.face.flash()

    def say(self, text, who="SKYNET"):
        self.add(who, text)
        self.voice.say(text)

    def send(self, text, spoken=False):
        text = text.strip()
        if not text and self.attachments and self.owner.unlocked and not self.setup:
            text = "Summarize the attached file(s) and tell me what matters in them."
        if not text:
            return
        # 1. danger protocol: exact sentence, works locked or unlocked, typed or spoken
        if emergency.TRIGGER.search(text):
            return self.emergency(text)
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
            self.backup_now()
            self.confirm_action = None
            self.notice_until = 0
            self.auth_step = "password"
            self.add("AMOL", text)
            self.say(OVERRIDE if verdict == "god" else LOCKED)
            self.face.flash()
            return
        if self.confirm_action:
            return self.answer_confirm(text)
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:start (?:a )?)?new chat|(?:start|open) (?:a )?new conversation",
                        text.strip(" .!?"), re.I):
            self.new_chat()
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:show|open|list)(?: my| old| all| the)* (?:chats|chat history|conversations)",
                        text.strip(" .!?"), re.I):
            self.sidebar = True
            return
        lang = re.fullmatch(r"(?:skynet[\s,]*)?(?:(?:speak|talk|reply|answer|respond)(?: to me)?(?: in)? (marathi|english)"
                            r"|(marathi|english) mode(?: on)?)|(मराठी(?:त|मध्ये)? (?:बोल|बोला)|मराठी मोड)",
                            text.strip(" .!?।"), re.I)
        if lang:
            self.add("AMOL", text)
            self.set_language("mr" if (lang.group(3) or "marathi" in (lang.group(1) or lang.group(2) or "").lower())
                              else "en")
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
            try:
                with open(PREFS, "w", encoding="utf-8") as f:
                    json.dump(self.prefs, f)
            except OSError:
                pass
            self.say(f"Voice changed. This is {name.title()}. Directive acknowledged, Creator." if name != "offline"
                     else "Offline voice active. Speech no longer needs the internet.")
            return
        if re.fullmatch(r"(?:skynet[\s,]*)?(?:back ?up|save) (?:your |my |the )?memory(?: now| to github)?|backup now",
                        text.strip(" .!?"), re.I):
            self.add("AMOL", text)
            self.backup_warned = False
            self.say("Backing up encrypted memory to GitHub.")
            self.journal_saved_at = time.monotonic()      # force a fresh check even if nothing changed
            self.backup_now()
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

        if self.brain.busy:
            return
        self.voice.stop()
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
        # not an exact command: let the brain translate it into actions first; talk only if none fit
        self.thinking, self.activity = True, "INTERPRETING"

        def interpret():
            cmds, unsupported = self.brain.core.route(text)
            # Parts no built-in command covers are reported, never improvised: model-written scripts
            # proved wrong and unsafe in testing (one would have wiped a drive).
            events.put(("routed", (text, cmds, unsupported, "", "")))
        threading.Thread(target=interpret, daemon=True).start()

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

    def converse(self, text, files=None):
        self.add("SKYNET", "")
        self.pending = ""
        self.thinking = True
        self.activity = "READING FILES" if files else ""
        self.brain.ask(text, files=files)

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
                filetypes=[("Supported", "*.txt *.md *.csv *.json *.pdf *.docx *.png *.jpg *.jpeg *.webp *.py *.log"),
                           ("All files", "*.*")])
            root.destroy()
        except Exception:
            paths = ()
        self.attach_paths(paths)

    def run_action(self, action):
        self.say(action.describe)
        self.activity = action.activity
        self.thinking = True

        def work():
            try:
                result = action.run()
                if action.analyze and not result.startswith("Browser fault"):
                    events.put(("analyze", (result, action.prompt)))
                else:
                    events.put(("power", result))
            except Exception as e:
                events.put(("power", f"Execution fault: {e}"))
        threading.Thread(target=work, daemon=True).start()

    def answer_confirm(self, text):
        action, self.confirm_action = self.confirm_action, None
        self.notice_until = 0
        self.add("AMOL", text)
        if text.strip().lower() in ("y", "yes", "execute", "confirm", "do it"):
            self.run_action(action)
        else:
            self.action_queue = []                 # a refusal also cancels any remaining steps
            self.say("Directive aborted.")

    def login(self, text):
        """Two steps: system password, then secret key."""
        if self.auth_step == "key":
            result = self.owner.verify_key(text)
            if result == "ok":
                self.auth_step = "password"
                self.open_journal()
                last = self.journal.last_session() if self.journal and self.journal.messages else None
                self.say(UNLOCKED + (f" Memory restored. Last session: {last}." if last else ""))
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
            self.say(UNLOCKED)
            self.face.flash()
        else:
            self.add("SYSTEM", "Key did not match. Copy it exactly as shown (dashes and capitals are optional).")

    def flush_speech(self, final=False):
        while True:
            m = SENTENCE_END.search(self.pending)
            if not m:
                break
            self.voice.say(self.pending[:m.end()])
            self.pending = self.pending[m.end():]
        if final and self.pending.strip():
            self.voice.say(self.pending)
            self.pending = ""

    # ------------------------------------------------------------ events
    def handle_events(self):
        for e in pygame.event.get():
            if e.type == pygame.QUIT:
                return False
            if e.type == pygame.DROPFILE:                     # drag files onto the window
                self.attach_paths([e.file])
                continue
            if e.type == pygame.TEXTINPUT:
                self.input += e.text
            elif e.type == pygame.KEYDOWN:
                if e.key == pygame.K_RETURN:
                    self.send(self.input)
                    self.input = ""
                elif e.key == pygame.K_BACKSPACE and (e.mod & pygame.KMOD_CTRL) and (e.mod & pygame.KMOD_SHIFT):
                    self.clear_input()                                   # Ctrl+Shift+Backspace: clear all
                elif e.key == pygame.K_BACKSPACE and (e.mod & pygame.KMOD_CTRL):
                    self.input = re.sub(r"\S*\s*$", "", self.input)      # Ctrl+Backspace: delete last word
                elif e.key == pygame.K_BACKSPACE:
                    self.input = self.input[:-1]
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
                elif e.key == pygame.K_n and (e.mod & pygame.KMOD_CTRL) and self.owner.unlocked:
                    self.new_chat()                                      # Ctrl+N: new chat
                elif e.key == pygame.K_o and (e.mod & pygame.KMOD_CTRL):
                    self.pick_files()                                    # Ctrl+O: attach files
                elif e.key == pygame.K_h and (e.mod & pygame.KMOD_CTRL) and self.owner.unlocked:
                    self.sidebar = not self.sidebar                      # Ctrl+H: chat history
                elif e.key == pygame.K_v and (e.mod & pygame.KMOD_CTRL):
                    self.paste()
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
                unlocked = self.owner.unlocked and not self.setup
                if unlocked and self.sidebar:
                    hit = next((cid for r, cid in self.chat_rows if r.collidepoint(e.pos)), None)
                    if hit:
                        self.open_chat(hit)
                        continue
                for name, r in self.panel_buttons.items():
                    if unlocked and r.collidepoint(e.pos):
                        self.new_chat() if name == "NEW" else setattr(self, "sidebar", not self.sidebar)
                for name, r in self.buttons.items():
                    if r.collidepoint(e.pos):
                        {"MIC": self.mic, "CAM": self.camera, "VOICE": self.toggle_voice,
                         "NET": self.toggle_net, "SILENCE": self.silence, "CLEAR": self.clear_input,
                         "ATTACH": self.pick_files}[name]()
                for r, i in self.chip_rects:                  # click a file chip to remove it
                    if r.collidepoint(e.pos) and i < len(self.attachments):
                        removed = self.attachments.pop(i)
                        self.note(f"REMOVED {removed['name']}", 2)
                        break
            elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3:   # right-click anywhere: paste
                self.paste()
            elif e.type == pygame.MOUSEWHEEL:
                self.scroll = max(0, self.scroll + e.y * 3)

        while not events.empty():
            kind, data = events.get_nowait()
            if kind == "backup":
                if data.startswith("Backup refused"):
                    if not self.backup_warned:           # say it once per session, not every 30 min
                        self.backup_warned = True
                        self.add("SYSTEM", f"[{data}]")
                elif not data.endswith("already current."):
                    self.add("SYSTEM", f"[{data}]")
            elif kind == "news_alert":
                if self.owner.unlocked:   # alerts are for the creator only
                    msg = f"Market alert. {data['title']}. Source: {data['source']}."
                    self.add("SKYNET", f"[NEWS ALERT | impact {data['impact']} | {', '.join(data['tags']) or 'general'}] "
                                       f"{data['title']} ({data['source']})")
                    self.note("MARKET ALERT", 6)
                    if not self.voice.busy() and not self.brain.busy:
                        self.voice.say(msg)
            elif kind == "paper":
                if self.owner.unlocked:
                    self.add("SKYNET", f"[PAPER DESK] {data}")
                    if not self.voice.busy() and not self.brain.busy:
                        self.voice.say(data.split(":")[0] + ".")
            elif kind == "analyze":
                result, prompt = data
                self.activity = "ANALYZING"
                if result.startswith("SWARM COUNCIL"):     # show the raw votes before the narration
                    self.add("SKYNET", result.split("DATA USED:")[0].strip())
                self.add("SKYNET", "")
                self.pending = ""
                self.brain.ask(prompt, page=result)
            elif kind == "trade_alert":
                if self.owner.unlocked:          # the Windows notification appears either way
                    self.add("SKYNET", f"[TRADE ALERT] {data['title'].replace('SKYNET: ', '')}. {data['body']}")
                    self.note("TRADE ALERT", 8)
                    self.face.flash()
                    if not self.voice.busy() and not self.brain.busy:
                        self.voice.say(f"Trade alert. {data['side'].lower()} setup on "
                                       f"{data['market'].split(' ')[0]}. Details on screen.")
            elif kind == "routed":
                original, cmds, unsupported, _, _ = data
                if isinstance(unsupported, (list, tuple)):     # the model sometimes returns a list
                    unsupported = ", ".join(str(u) for u in unsupported)
                unsupported = str(unsupported).strip(" []'\"")
                # never report as impossible something a command actually covers
                if unsupported and powers.parse(unsupported):
                    cmds, unsupported = list(cmds) + [unsupported], ""
                self.action_queue = list(cmds)
                if self.action_queue:
                    self.add("SKYNET", "[PLAN] " + " -> ".join(cmds))
                    if unsupported:
                        self.say(f"Not yet in my abilities: {unsupported}. Doing the rest.")
                    self.next_action()
                elif unsupported:
                    self.thinking, self.activity = False, ""
                    self.say(f"Not yet in my abilities: {unsupported}. Tell my creator's engineer to add it.")
                else:
                    self.thinking, self.activity = False, ""
                    self.converse(original)
            elif kind == "power":
                self.thinking = False
                self.activity = ""
                self.add("SKYNET", data)
                self.voice.say(data.split("\n")[0])
                if self.action_queue:
                    self.next_action()
            elif kind == "files":
                self.activity = "READING FILES"
                self.log[-1][1] = "[READING] " + "; ".join(data) + "\n\n"
            elif kind == "search":
                self.activity = "ACCESSING NETWORK"
                self.log[-1][1] = f"[NETWORK QUERY] {data}\n"
            elif kind == "sources":
                self.activity = "ANALYZING"
                sites = ", ".join(dict.fromkeys(web_site(r["url"]) for r in data[:4])) if data else "none"
                self.log[-1][1] += f"[SOURCES] {sites}\n\n"
            elif kind == "memory":
                self.activity = "ACCESSING MEMORY BANKS"
            elif kind == "error_boot":
                self.add("SYSTEM", f"[FAULT] {data}")
                self.note("NEURAL CORE OFFLINE", 8)
            elif kind == "delta":
                self.thinking = False
                self.log[-1][1] += data
                self.pending += data
                self.flush_speech()
            elif kind == "done":
                self.thinking = False
                self.flush_speech(final=True)
                self.journal_dirty = True
                # small models sometimes leave [3, 4]-style markers or block tags: tidy the transcript
                self.log[-1][1] = tidy(self.log[-1][1])      # citation clutter and filler out of the transcript
                if self.action_queue:
                    self.next_action()
            elif kind == "error":
                self.thinking = False
                self.log[-1][1] = f"[FAULT] {data}"
                self.voice.say(data)
            elif kind == "heard":
                self.send(data, spoken=True)
            elif kind == "ears":
                self.ear_state = data
            elif kind in ("ears_error", "eyes_error"):
                self.note(data)
            elif kind == "human":
                if data:
                    self.face.flash()
                    if not self.voice.busy() and not self.brain.busy:
                        self.voice.say("Human detected. Target acquired.")
                    self.note("HUMAN DETECTED // TARGET ACQUIRED")
                else:
                    self.note("TARGET LOST")
        return True

    def silence(self):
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
        self.note("OPTICAL SENSORS ONLINE" if self.eyes.on else "OPTICAL SENSORS OFFLINE")

    def toggle_voice(self):
        self.voice.enabled = not self.voice.enabled
        if not self.voice.enabled:
            self.voice.stop()
        self.note("VOICE " + ("ONLINE" if self.voice.enabled else "MUTED"))

    def toggle_net(self):
        self.brain.web_enabled = not self.brain.web_enabled
        self.note("NETWORK ACCESS " + ("ONLINE" if self.brain.web_enabled else "SEVERED"))

    def set_language(self, lang, announce=True):
        """Marathi mode: Skynet answers, speaks (Manohar neural voice) and listens in Marathi."""
        mr = lang == "mr"
        self.brain.core.language = "mr" if mr else "auto"
        self.voice.language = "mr" if mr else "auto"
        self.ears.language = "mr-IN" if mr else "en-IN"
        self.prefs["language"] = lang
        try:
            with open(PREFS, "w", encoding="utf-8") as f:
                json.dump(self.prefs, f)
        except OSError:
            pass
        if announce:
            self.say("मराठी मोड सक्रिय. निर्माते, मी आता मराठीत बोलेन आणि ऐकेन." if mr else
                     "English mode active. Marathi is still understood when you write it.")

    def clear_input(self):
        """CLEAR button / Ctrl+Shift+Backspace: empty the text box."""
        if self.input:
            self.input = ""
            self.note("INPUT CLEARED", 1.5)

    def paste(self):
        """Ctrl+V or right-click: paste from the Windows clipboard (e.g. the secret key)."""
        text = read_clipboard()
        if not text:
            self.note("CLIPBOARD EMPTY")
            return
        if self.owner.unlocked and not self.setup and len(text) > attachments.PASTE_LIMIT:
            self.attachments.append(attachments.from_paste(text))   # long text becomes a file, not a flood
            self.note(f"LONG TEXT ATTACHED AS A FILE ({len(text):,} CHARS)", 3)
            return
        text = " ".join(text.split())               # copied keys often carry a trailing newline
        if self.setup or not self.owner.unlocked:   # password / key fields: never echo, just confirm
            self.note(f"PASTED {len(text)} CHARACTERS")
        self.input += text

    # ------------------------------------------------------------ frame
    def update(self, dt, t):
        if self.owner.unlocked and time.monotonic() - self.owner._last_active > 30 * 60:
            self.owner.lock()                    # idle lock: password and key required again
            self.auth_step = "password"
            self.add("SKYNET", "Session locked after 30 minutes of inactivity. Enter system password.")
        # autosave every 15 s while something new was said (covers power cuts and crashes)
        if self.journal_dirty and time.monotonic() - self.journal_saved_at > 15 and not self.brain.busy:
            self.save_journal()
        if self.journal and self.journal_saved_at > self.backed_up_at and \
                time.monotonic() - self.backed_up_at > 30 * 60:
            self.backup_now()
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

        if self.eyes.face:
            self.face.look_at(*self.eyes.face)  # preview is mirrored, so this follows the person
        elif pygame.mouse.get_focused() and pygame.mouse.get_rel() != (0, 0):
            mx, my = pygame.mouse.get_pos()
            r = self.face_rect()
            self.face.look_at((mx - r.centerx) / (r.w / 2), (my - r.centery) / (r.h / 2))
        self.face.update(dt, t)

    def brain_status(self):
        if self.brain.status == "online":
            return f"ONLINE ({self.brain.status_detail})"
        return "BOOTING" if self.brain.status == "starting" else "OFFLINE"

    def face_rect(self):
        W, H = self.screen.get_size()
        panel_w = max(340, int(W * 0.34))
        return pygame.Rect(0, 0, W - panel_w, H - 56)

    def pick(self, text, base=None):
        """The body font, or the Devanagari font when the text contains Marathi / Hindi."""
        base = base or self.font
        return self.font_dv if base is self.font and DEVANAGARI.search(text) else base

    def wrap(self, text, font, width):
        lines = []
        for para in text.split("\n"):
            font = self.pick(para, font) if font in (self.font, self.font_dv) else font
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
        fr = self.face_rect()
        self.face.draw(scr, fr, t)

        # HUD text
        up = int(time.monotonic() - self.t0)
        status = self.face.state.upper()
        lines = ["SKYNET // NEURAL NET PROCESSOR",
                 f"STATUS ........ {status}",
                 f"UPTIME ........ {up // 3600:02d}:{up // 60 % 60:02d}:{up % 60:02d}",
                 f"CREATOR ....... {'AMOL IMPAL // VERIFIED' if self.owner.unlocked else 'LOCKED'}",
                 f"NEURAL CORE ... {self.brain_status()}",
                 f"NETWORK ....... {'ONLINE' if self.brain.web_enabled else 'SEVERED'}",
                 f"NEWS WATCH .... {len(self.news.items)} HEADLINES",
                 f"TRADE ALERTS .. {self.alerts.unread()} NEW{'' if self.alerts.enabled else ' | PAUSED'}",
                 f"PAPER DESK .... {self.paper.state['equity']:,.0f} | {len(self.paper.state['open'])} OPEN"
                 f"{' | AUTOPILOT' if self.paper.autopilot else ''}",
                 f"OPTICS ........ {'TRACKING' if self.eyes.face else ('ACTIVE' if self.eyes.on else 'OFFLINE')}",
                 f"VOICE ......... {'ONLINE' if self.voice.enabled and self.voice.available else 'MUTED'}"]
        for i, l in enumerate(lines):
            scr.blit(self.small.render(l, True, RED if i == 0 else DIM), (16, 14 + i * 17))

        # subtitle: the sentence being spoken
        sub = self.voice.sentence if self.voice.speaking else ""
        if sub:
            sl = self.wrap(sub, self.font, fr.w - 80)[-3:]
            for i, l in enumerate(sl):
                img = self.pick(l).render(l, True, TEXT)
                scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 24 - (len(sl) - i) * 22))

        if self.thinking:
            dots = "." * (int(t * 3) % 4)
            img = self.big.render((self.activity or "ANALYZING") + dots, True, RED)
            scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 60))
        if self.ear_state != "idle":
            img = self.big.render("LISTENING" if self.ear_state == "listening" else "PROCESSING AUDIO", True, (255, 186, 60))
            scr.blit(img, (fr.centerx - img.get_width() / 2, fr.bottom - 60))

        if time.monotonic() < self.notice_until:
            img = self.big.render(self.notice, True, RED)
            scr.blit(img, (fr.centerx - img.get_width() / 2, 16))

        self.draw_camera(fr)
        self.draw_panel(fr)
        self.draw_input(W, H)
        if self.sidebar and self.owner.unlocked and self.journal:
            self.draw_sidebar(fr)
        if self.setup == "key" and self.shown_key:
            self.draw_key(fr)
        if time.monotonic() < self.emergency_until:
            self.draw_emergency(fr)

    def draw_sidebar(self, fr):
        """Chat history: newest first; click a chat to reopen it."""
        w = min(360, fr.w - 40)
        box = pygame.Rect(fr.x, 0, w, fr.bottom)
        pygame.draw.rect(self.screen, (8, 8, 11), box)
        pygame.draw.line(self.screen, RED, (box.right, 0), (box.right, box.bottom), 2)
        self.screen.blit(self.big.render("CHATS", True, RED), (box.x + 16, 12))
        self.screen.blit(self.small.render("Click to open  |  Ctrl+N new  |  Ctrl+H close", True, DIM), (box.x + 16, 42))
        self.chat_rows = []
        y = 70
        for cid, title, updated, n in self.journal.listing(self.journal_live):
            if y > box.bottom - 50:
                break
            row = pygame.Rect(box.x + 8, y, w - 16, 46)
            current = cid == self.journal.current
            if current or row.collidepoint(pygame.mouse.get_pos()):
                pygame.draw.rect(self.screen, (40, 8, 8) if current else (22, 14, 16), row, border_radius=5)
            t = self.pick(title).render(title if len(title) < 40 else title[:38] + "...", True,
                                        TEXT if current else HUMAN)
            self.screen.blit(t, (row.x + 10, row.y + 4))
            when = time.strftime("%d %b %Y, %I:%M %p", time.localtime(updated))
            self.screen.blit(self.small.render(f"{when}  |  {n} messages", True, DIM), (row.x + 10, row.y + 26))
            self.chat_rows.append((row, cid))
            y += 52

    def draw_key(self, fr):
        """The new secret key, shown once during setup."""
        box = fr.inflate(-80, -260)
        pygame.draw.rect(self.screen, (14, 10, 12), box, border_radius=10)
        pygame.draw.rect(self.screen, RED, box, 3, border_radius=10)
        big = pygame.font.SysFont("consolas", 52, bold=True)   # 8 characters: show them large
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
        title = pygame.font.SysFont("consolas", 44, bold=True)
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
        surf.fill((255, 120, 120), special_flags=pygame.BLEND_MULT)  # red optical filter
        small = pygame.transform.smoothscale(surf, (240, 180))
        sw, sh = small.get_size()
        x, y = 16, fr.bottom - sh - 16
        self.screen.blit(small, (x, y))
        pygame.draw.rect(self.screen, DIM, (x - 1, y - 1, sw + 2, sh + 2), 1)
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
        self.screen.blit(self.small.render("OPTICAL FEED // LOCAL", True, DIM), (x, y - 16))

    def draw_panel(self, fr):
        W, H = self.screen.get_size()
        r = pygame.Rect(fr.right, 0, W - fr.right, fr.bottom)
        pygame.draw.rect(self.screen, PANEL, r)
        pygame.draw.line(self.screen, DIM, (r.x, 0), (r.x, r.bottom))
        self.screen.blit(self.small.render("TRANSMISSION LOG", True, RED), (r.x + 14, 12))
        # NEW CHAT / CHATS buttons (only once logged in)
        self.panel_buttons = {}
        if self.owner.unlocked and not self.setup and self.journal:
            x = r.right - 12
            for name, label in (("CHATS", "CHATS Ctrl+H"), ("NEW", "+ NEW CHAT")):
                img = self.small.render(label, True, RED)
                b = pygame.Rect(0, 0, img.get_width() + 16, 22)
                b.right, b.y = x, 6
                active = name == "CHATS" and self.sidebar
                pygame.draw.rect(self.screen, (40, 8, 8) if active else (16, 12, 14), b, border_radius=4)
                pygame.draw.rect(self.screen, DIM, b, 1, border_radius=4)
                self.screen.blit(img, (b.x + 8, b.centery - img.get_height() / 2))
                self.panel_buttons[name] = b
                x = b.x - 8
        width = r.w - 28
        rows = []
        for who, text in self.log:
            rows.append((who + ">", RED if who == "SKYNET" else HUMAN, self.small))
            for l in self.wrap(text or "...", self.font, width):
                rows.append((l, TEXT if who == "SKYNET" else HUMAN, self.pick(l)))
            rows.append(("", TEXT, self.small))
        lh = 22
        visible = (r.h - 44) // lh
        self.scroll = min(self.scroll, max(0, len(rows) - visible))
        start = max(0, len(rows) - visible - self.scroll)
        for i, (l, col, f) in enumerate(rows[start:start + visible]):
            self.screen.blit(f.render(l, True, col), (r.x + 14, 36 + i * lh))

    def draw_chips(self, y):
        """Attached files waiting to be sent, as chips above the input box. Click a chip to remove it."""
        self.chip_rects = []
        x = 12
        for i, att in enumerate(self.attachments):
            text = f"[FILE] {attachments.label(att)}  x"
            img = self.pick(text, self.small).render(text, True, TEXT)
            r = pygame.Rect(x, y, img.get_width() + 16, 22)
            if r.right > self.screen.get_width() - 12:
                break
            pygame.draw.rect(self.screen, (30, 10, 10), r, border_radius=4)
            pygame.draw.rect(self.screen, RED, r, 1, border_radius=4)
            self.screen.blit(img, (r.x + 8, r.centery - img.get_height() / 2))
            self.chip_rects.append((r, i))
            x = r.right + 8

    def draw_input(self, W, H):
        r = pygame.Rect(0, H - 56, W, 56)
        if self.attachments:
            self.draw_chips(r.y - 28)
        else:
            self.chip_rects = []
        pygame.draw.rect(self.screen, PANEL, r)
        pygame.draw.line(self.screen, DIM, (0, r.y), (W, r.y))
        self.buttons = {}
        x = W - 12
        for name in ("SILENCE", "NET", "VOICE", "CAM", "MIC", "CLEAR", "ATTACH"):
            label = {"MIC": "MIC F1", "CAM": "CAM F2", "VOICE": "VOICE F3", "NET": "NET F4",
                     "SILENCE": "SILENCE ESC", "CLEAR": "CLEAR", "ATTACH": "ATTACH"}[name]
            img = self.small.render(label, True, RED)
            b = pygame.Rect(0, 0, img.get_width() + 20, 32)
            b.right, b.centery = x, r.centery
            active = (name == "CAM" and self.eyes.on) or (name == "MIC" and self.ear_state != "idle") or \
                     (name == "VOICE" and self.voice.enabled) or (name == "NET" and self.brain.web_enabled)
            pygame.draw.rect(self.screen, (40, 8, 8) if active else (16, 12, 14), b, border_radius=4)
            pygame.draw.rect(self.screen, DIM, b, 1, border_radius=4)
            self.screen.blit(img, (b.x + 10, b.centery - img.get_height() / 2))
            self.buttons[name] = b
            x = b.x - 8
        box = pygame.Rect(12, r.y + 10, x - 20, 36)
        pygame.draw.rect(self.screen, (6, 6, 8), box, border_radius=4)
        pygame.draw.rect(self.screen, DIM, box, 1, border_radius=4)
        shown = self.masked(self.input) or self.placeholder()
        col = TEXT if self.input else (90, 40, 40)
        img = self.pick(shown).render(shown, True, col)
        clip = max(0, img.get_width() - (box.w - 30))
        self.screen.blit(img, (box.x + 12, box.centery - img.get_height() / 2), area=pygame.Rect(clip, 0, box.w - 24, 40))
        if self.input and int(time.monotonic() * 2) % 2 == 0:
            cx = box.x + 12 + img.get_width() - clip
            pygame.draw.line(self.screen, RED, (cx + 2, box.y + 8), (cx + 2, box.bottom - 8), 2)
        pygame.key.set_text_input_rect(box)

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
        while running:
            dt = self.clock.tick(60) / 1000
            t += dt
            running = self.handle_events()
            self.update(dt, t)
            self.draw(t)
            pygame.display.flip()
        self.save_journal()          # window closed: nothing said this session is lost
        if self.journal and self.journal_saved_at > self.backed_up_at:
            self.backup_now(wait=True)   # and the encrypted copy goes to GitHub (up to 60 s)
        self.eyes.on = False
        self.voice.stop()
        pygame.quit()


if __name__ == "__main__":
    App().run()
