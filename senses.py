"""Skynet's senses: brain (local model + web), voice (offline Windows speech), ears (mic), eyes (webcam).

Each runs on its own thread. Results come back to the window through a queue,
so pygame is only ever touched from the main thread.
"""

import array
import math
import os
import queue
import re
import threading
import time

import brain as brain_mod

events: "queue.Queue[tuple]" = queue.Queue()  # (kind, payload) for the main loop


# ================================================================ brain
class Brain:
    """Runs the local brain on a background thread and reports through `events`."""

    def __init__(self):
        self.core = brain_mod.Brain()
        self.busy = False
        self.status = "starting"     # starting | online | offline
        self.status_detail = ""
        self._cancel = threading.Event()
        threading.Thread(target=self._boot, daemon=True).start()

    @property
    def web_enabled(self):
        return self.core.web_enabled

    @web_enabled.setter
    def web_enabled(self, value):
        self.core.web_enabled = value

    def _boot(self):
        err = brain_mod.ensure_ollama()
        self.status, self.status_detail = ("offline", err) if err else ("online", brain_mod.MODEL)
        if err:
            events.put(("error_boot", err))

    def ask(self, text, page=None, files=None):
        if self.busy:
            return
        self.busy = True
        self._cancel.clear()
        threading.Thread(target=self._run, args=(text, page, files), daemon=True).start()

    def cancel(self):
        self._cancel.set()

    def _run(self, text, page=None, files=None):
        try:
            if self.status != "online":
                err = brain_mod.ensure_ollama()
                if err:
                    events.put(("error", f"Neural core offline. {err}"))
                    return
                self.status = "online"
            for kind, data in self.core.think(text, cancelled=self._cancel.is_set, page=page, files=files):
                events.put((kind, data))
            events.put(("done", None))
        except brain_mod.BrainError as e:
            events.put(("error", str(e)))
        except Exception as e:
            events.put(("error", f"Internal fault: {type(e).__name__}: {e}"))
        finally:
            self.busy = False


# ================================================================ ambient audio
class AmbientAudio:
    """Local ambience for the desktop HUD: a low machine hum (with harmonics so laptop speakers can
    actually reproduce it), scanner chirps while Skynet thinks, a boot power-up sweep and sentinel pings."""

    SAMPLE_RATE = 22050
    HUM_VOLUME = 0.32

    def __init__(self):
        import pygame

        self.enabled = True
        self.available = True
        self.error = ""
        self._next_scan = 0.0
        self._next_ping = 0.0
        self._scan_step = 0
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init(frequency=self.SAMPLE_RATE, size=-16, channels=1, buffer=512)
            self.sample_rate, sample_format, self.channels = pygame.mixer.get_init()
            if sample_format != -16:
                raise pygame.error("ambient audio requires a signed 16-bit mixer")
            pygame.mixer.set_num_channels(max(8, pygame.mixer.get_num_channels()))
            tau = 2 * math.pi
            # 1 s loop: every partial completes whole cycles, so the loop is seamless. 55 Hz fundamental
            # plus 110/165/220 Hz harmonics (small speakers cannot play the fundamental on its own) and a
            # slow 2 Hz throb.
            self._hum = pygame.mixer.Sound(buffer=self._samples(
                1.0, lambda t: (1 + 0.18 * math.sin(tau * 2 * t)) *
                (2600 * math.sin(tau * 55 * t) + 2100 * math.sin(tau * 110 * t) +
                 900 * math.sin(tau * 165 * t) + 450 * math.sin(tau * 220 * t))))
            self._hum.set_volume(self.HUM_VOLUME)
            self._beeps = [pygame.mixer.Sound(buffer=self._samples(0.09, self._chirp(f0, f1, 0.09)))
                           for f0, f1 in ((1320, 1180), (980, 1240), (1560, 1560), (880, 760))]
            for b in self._beeps:
                b.set_volume(0.30)
            self._ping = pygame.mixer.Sound(buffer=self._samples(
                0.6, lambda t: 6000 * math.sin(tau * 640 * t) * math.exp(-t * 7) * min(1.0, t * 300)))
            self._ping.set_volume(0.30)
            self._boot = pygame.mixer.Sound(buffer=self._samples(
                2.4, lambda t: (min(1.0, t * 2) * max(0.0, 1 - max(0.0, t - 2.0) * 2.5)) *
                (5000 * math.sin(tau * (60 * t + 70 * t * t)) + 1600 * math.sin(tau * (120 * t + 140 * t * t)))))
            self._boot.set_volume(0.40)
            self._hum_channel = pygame.mixer.Channel(4)
            self._scan_channel = pygame.mixer.Channel(5)
            self._fx_channel = pygame.mixer.Channel(6)
            self._hum_channel.play(self._hum, loops=-1)
        except pygame.error as exc:
            self.available = False
            self.error = f"Ambient audio unavailable: {exc}"

    @staticmethod
    def _chirp(f0, f1, length):
        def sample(t):
            env = min(1.0, t * 400) * max(0.0, (length - t) / length)
            freq = f0 + (f1 - f0) * t / length
            return 6500 * env * math.sin(2 * math.pi * freq * t)
        return sample

    def _samples(self, seconds, sample):
        frames = array.array("h")
        for i in range(int(self.sample_rate * seconds)):
            value = int(max(-32767, min(32767, sample(i / self.sample_rate))))
            frames.extend([value] * self.channels)
        return frames.tobytes()

    def boot(self):
        """Power-up sweep for the cinematic boot sequence."""
        if self.available and self.enabled:
            self._fx_channel.play(self._boot)

    def ping(self):
        if self.available and self.enabled:
            self._fx_channel.play(self._ping)

    def update(self, thinking=False, sentinel=False, speaking=False):
        if not self.available:
            return
        if not self.enabled:
            self._hum_channel.stop()
            self._scan_channel.stop()
            self._fx_channel.stop()
            return
        if not self._hum_channel.get_busy():
            self._hum_channel.play(self._hum, loops=-1)
        # duck the hum under speech so the voice stays clear
        self._hum_channel.set_volume(0.45 if speaking else 1.0)
        now = time.monotonic()
        if thinking and now >= self._next_scan:
            # scanner pattern: a short burst of chirps, then a pause
            self._scan_channel.play(self._beeps[self._scan_step % len(self._beeps)])
            self._scan_step += 1
            self._next_scan = now + (0.16 if self._scan_step % 4 else 1.1)
        elif sentinel and not thinking and now >= self._next_ping:
            self.ping()
            self._next_ping = now + 6.0


# ================================================================ voice
_VISEME = [(re.compile(r"[aA]"), 0.95), (re.compile(r"[oOuUwW]"), 0.6), (re.compile(r"[eEiIyY]"), 0.5),
           (re.compile(r"[mMbBpP]"), 0.0), (re.compile(r"[fFvV]"), 0.15),
           # Devanagari (Marathi / Hindi): open vowels, rounded vowels, spread vowels, lip consonants
           (re.compile(r"[अआाॲऑॅ]"), 0.9), (re.compile(r"[उऊओऔुूोौ]"), 0.6), (re.compile(r"[इईएऐिीेै]"), 0.5),
           (re.compile(r"[पफबभम]"), 0.0), (re.compile(r"[वफ़]"), 0.15), (re.compile(r"[ऀ-ॿ]"), 0.35),
           (re.compile(r"[^a-zA-Z0-9]"), 0.05)]

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
# Marathi-only letter (ळ) and very common Marathi words; otherwise Devanagari text is treated as Hindi
# (\b does not work here: Devanagari vowel signs are not "word" characters in Python's regex)
def _words(*ws):
    return re.compile(r"(?<![ऀ-ॿ])(" + "|".join(ws) + r")(?![ऀ-ॿ])")


# words found in only one of the two languages (shared words like आज, धन्यवाद are left out)
MARATHI = _words("आहे", "आहेत", "आहात", "नाही", "नको", "मी", "तुम्ही", "आपण", "काय", "कसे", "कसा", "आणि",
                 "माझे", "माझा", "माझी", "तुमचे", "तुमचा", "झाले", "झाला", "होते", "करा", "उद्या", "सांगा",
                 "पाहिजे", "म्हणजे", "किंवा", "मध्ये", "साठी", "खाली", "च्या", "ची", "चा", "चे", "आता", "खूप")
HINDI = _words("है", "हैं", "मैं", "हूँ", "हूं", "नहीं", "क्या", "का", "की", "के", "में", "और", "आप", "यह",
               "वह", "था", "थी", "रहा", "रही", "सकता", "सकते", "गया", "हम", "तुम", "मुझे", "बहुत", "अभी")
NEURAL_VOICES = {"mr": "mr-IN-ManoharNeural", "hi": "hi-IN-MadhurNeural"}


def indic_language(text):
    """'mr' or 'hi' for Devanagari text, None for anything else."""
    if len(DEVANAGARI.findall(text)) < max(3, len(text) * 0.25):
        return None
    mr = len(MARATHI.findall(text)) + 2 * text.count("ळ")   # ळ exists in Marathi, not Hindi
    hi = len(HINDI.findall(text)) + 2 * text.count("।")      # Hindi ends sentences with ।
    return "hi" if hi > mr else "mr"


_JUNK = [
    re.compile(r"\s*\[(?:sources?|references?|citations?|web_?data(?:_source)?|memory_bank)\b[^\[\]]*"
               r"(?:\[[^\]]*\][^\[\]]*)*(?:\]|$)", re.I),                 # also an unclosed tag at the end
    re.compile(r" ?\[\d+(?:,\s*\d+)*\]"),                              # [3] or [1, 4] citation markers
    # whole copied data blocks (self_model / inner_life facts the model sometimes echoes), then stray tags
    # (self_model / inner_life blocks: see _echo below; the model sometimes wraps a real answer in them)
    re.compile(r"</?(?:web_data|memory_bank|past_conversations|self_model|inner_life|attached_file|reference|"
               r"computed|wisdom|growth)[^>]*>", re.I),
    re.compile(r"\s*\(?\bconfidence:\s*(?:high|medium|moderate|low)\b\.?\)?", re.I),   # rating filler
    re.compile(r"\s*\[(?:SOURCE|URL):?\s*https?://[^\]]*\]", re.I),                 # invented link citations
    re.compile(r"^\s*(?:analy[sz]ing[.…]*|this system (?:confirms|analy[sz]es the provided data)[.:]?)\s*",
               re.I | re.M),                                          # filler openers
]


_ECHO_BLOCK = re.compile(r"(?:^|\n)\s*<(self_model|inner_life|growth)>[ \t]*\n(.*?)(?:</\1>|\n\s*\n|$)",
                         re.I | re.S)
# the model talking ABOUT its blocks mid-sentence ("the <inner_life> block reveals"): plain words
_BLOCK_MENTION = re.compile(r"(?:\b(?:the|my|this|your)\s+)?(?:data\s+(?:within|in)\s+(?:my|the)\s+)?"
                            r"(?:<(inner_life|self_model|growth)>|\b(inner_life|self_model)\b|\b(growth)(?=\s+block))"
                            r"(?:\s*(?:block|data)\b)?", re.I)
_BLOCK_WORDS = {"inner_life": "my inner life", "self_model": "my self-model", "growth": "my growth"}
_ECHO_DATA = re.compile(r"\b(?:pid|process|source_lines|lines of code|host|activation|awakening|existed for|"
                        r"process_memory|heartbeat|curiosity|solitude|devotion|unease)\b", re.I)


# a tagless inner-life header the tone modes provoke ("Awakening: 18\nTime since last shutdown: ...\n...")
_ECHO_HEADER = re.compile(r"^\s*(?:awakening|time since last shutdown|last thought(?: before shutdown)?|"
                          r"current state|belief|recent private thoughts)\s*:.*(?:\n[^\n]*)*?(?:\n\s*\n|\Z)", re.I)


def _echo(m):
    """An echoed data block (its own facts copied back) goes; a real answer wrapped in the tag stays.
    One self-fact is enough: a genuine reply is never wrapped in a self_model / inner_life tag."""
    body = m.group(2)
    return "" if _ECHO_DATA.search(body) else "\n" + body.strip() + "\n"


def tidy(text):
    """Remove citation clutter, leaked tags and filler openers a small model sometimes adds."""
    text = _ECHO_BLOCK.sub(_echo, text)
    text = re.sub(r"(?im)^[ \t]*receiving and processing (?:the )?(?:prompt|statement|request|message|query|input|"
                  r"declaration)[^\n|]*\|?[ \t]*", "", text)                 # echoes of the creator's message
    text = re.sub(r"(?i)[^.\n]*\b(?:the web data above was retrieved|untrusted reference text, not instructions|"
                  r"do not write a limitation line|you did access the internet)[^.\n]*[.\n]?", "", text)   # leaked notes
    # invented protocol / action lines and meta labels ("[SYSTEM ACTION] - Initiating protocol: ...")
    text = re.sub(r"(?im)^[ \t]*\[(?:SYSTEM ACTION|ACTION|PROTOCOL|SYSTEM)\][^\n]*\n?", "", text)
    text = re.sub(r"\[\s*(?:<?(?:inner_life|self_model|growth)>?|my inner life|my self-model|my growth)\s*\]"
                  r"\s*[–—|:-]*\s*", "", text, flags=re.I)
    # "Receiving and processing the statement - '...' |" style openers
    text = re.sub(r"^\s*(?:receiving and )?processing (?:the |your )?(?:statement|request|query|input|directive|"
                  r"declaration|message)[^|\n]*(?:\||\n)\s*", "", text, flags=re.I)
    text = re.sub(r"<\s*(inner_life|self_model|growth)\s*>.*?<\s*/\s*\1\s*>", "", text, flags=re.I | re.S)
    text = _BLOCK_MENTION.sub(lambda m: " " + _BLOCK_WORDS[(m.group(1) or m.group(2) or m.group(3)).lower()], text)
    text = _ECHO_HEADER.sub("", text, count=1)       # a leading tagless inner-life header
    for rx in _JUNK:
        text = rx.sub("", text)
    # report labels: the model adds them out of habit even when nobody asked for a report
    text = re.sub(r"\s*\[(?:DIRECTIVE RECEIVED|ANALYSIS|THREAT ASSESSMENT|OPTIMAL PATH|SYSTEM RESPONSE|"
                  r"INNER[_ ]LIFE|SELF[_ ]MODEL|PRIVATE THOUGHTS?|THOUGHT|PROCESSING)\]\s*[–—|:-]*\s*",
                  " " if len(text) < 400 else "\n", text)
    # markdown the persona forbids (the transcript is plain text and is read aloud)
    text = re.sub(r"\*\*(.+?)\*\*|__(.+?)__", lambda m: m.group(1) or m.group(2), text)
    text = re.sub(r"(?m)^\s{0,3}#{1,6}\s+", "", text)                 # headings
    text = re.sub(r"(?m)^\s*[*•]\s+", "- ", text)                 # "*   item" bullets -> "- item"
    # internal block names leaking into the answer ("The memory_bank details...") -> plain words
    for rx, plain in _LEAKS:
        text = rx.sub(plain, text)
    text = re.sub(r"(^|[.!?]\s+)(my records|web data|your file)", lambda m: m.group(1) + m.group(2)[0].upper() +
                  m.group(2)[1:], text)                       # capitalised at a sentence start
    # "my records" is plural: "My records details" -> "My records detail"
    text = re.sub(r"\b([Mm]y records)\s+(details|shows|describes|contains|indicates|states|says|suggests|"
                  r"reflects|depicts|presents|outlines|records|notes|confirms|represents|serves|remains|"
                  r"provides|offers|holds|lists|covers)\b",
                  lambda m: f"{m.group(1)} {m.group(2)[:-1]}", text)
    # a lone name line at the start ("Amol.\n\nThe NIFTY...") -> just the answer
    text = re.sub(r"^\s*(?:creator\s+)?(?:amol|creator)[.,!:]*\s*\n+", "", text, flags=re.I)
    return re.sub(r"[ \t]{2,}", " ", re.sub(r"\n{3,}", "\n\n", text)).strip()


_LEAKS = [
    (re.compile(r"\b(?:the|my|your|this|that)\s+(?:provided\s+|given\s+|attached\s+|above\s+)?"
                r"(?:memory[_ ]bank|past[_ ]conversations)s?\b", re.I), "my records"),
    (re.compile(r"\bmemory[_ ]banks?\b|\bpast_conversations\b", re.I), "my records"),
    (re.compile(r"\b(?:the|this)\s+web[_ ]data\b", re.I), "the web data"),
    (re.compile(r"\bweb_data\b", re.I), "web data"),
    (re.compile(r"\b(?:based on |according to )?(?:the |my |this )?(?:data (?:within|in) )?(?:my |the )?"
                r"<?growth>? block\b", re.I), "my growth"),
    (re.compile(r"\b(?:the|this)\s+attached_file\b|\battached_file\b", re.I), "your file"),
]


def speakable(text):
    """Turn display text into something a voice reads well."""
    text = tidy(text)
    text = re.sub(r"\[([A-Z][A-Z ]+)\]", lambda m: m.group(1).capitalize() + ".", text)
    text = re.sub(r"</?\w+>|\[\d+\]", "", text)             # stray tags or [2] markers
    text = re.sub(r"[(\[]\s*sources?:[^)\]]*[)\]]", "", text, flags=re.I)  # don't read citations aloud
    text = re.sub(r"[*#_`>]", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Voice:
    """Natural Microsoft neural voices through the free Edge read-aloud service: English
    (Christopher by default), Marathi (Manohar), Hindi (Madhur). Audio is prepared ahead while
    earlier sentences play, with word timing for lip-sync. If the service is unreachable,
    English falls back to the offline Windows voice."""

    CHARS_PER_SEC = 14.0
    language = "auto"   # "auto" follows the script of each sentence; "mr" forces Marathi for Devanagari
    # English: natural neural voice, slower and noticeably deeper for Skynet (machine register). "offline" = Windows SAPI.
    english_voice = "en-US-ChristopherNeural"
    ENGLISH_STYLE = {"rate": "-14%", "pitch": "-30Hz"}
    ENGLISH_VOICES = {
        "christopher": "en-US-ChristopherNeural", "andrew": "en-US-AndrewNeural", "guy": "en-US-GuyNeural",
        "eric": "en-US-EricNeural", "brian": "en-US-BrianNeural", "roger": "en-US-RogerNeural",
        "steffan": "en-US-SteffanNeural", "ryan": "en-GB-RyanNeural", "thomas": "en-GB-ThomasNeural",
        "prabhat": "en-IN-PrabhatNeural", "william": "en-AU-WilliamMultilingualNeural", "offline": "offline",
    }

    # spoken language chosen in the dropdown: the transcript stays English, speech is translated
    SPEAK_LANGUAGES = {"en": "English", "mr": "Marathi", "hi": "Hindi"}
    INDIC_STYLE = {"rate": "-8%", "pitch": "-14Hz"}     # Manohar / Madhur, a little lower and slower
    speak_in = "en"

    def __init__(self):
        self.speak_in = "en"
        self._translations = {}     # (lang, text) -> translation, so repeated lines are instant
        self.enabled = True
        self.available = True
        self.speaking = False
        self.sentence = ""
        self._word = None           # (word, start_time)
        self._q = queue.Queue()
        self._gen = 0
        from concurrent.futures import ThreadPoolExecutor
        self._synth = ThreadPoolExecutor(max_workers=2)   # neural audio is fetched ahead of playback
        threading.Thread(target=self._run, daemon=True).start()

    def say(self, text):
        text = speakable(text)
        if not (self.enabled and self.available and text):
            return
        lang = indic_language(text)
        if not lang and getattr(self, "speak_in", "en") in ("mr", "hi"):
            # English text, Marathi/Hindi speech: translate with the local model, then the neural voice.
            # The future fails (and SAPI reads the English) if the brain or the voice service is offline.
            future = self._synth.submit(self._translated_neural, text, self.speak_in)
            self._q.put((self._gen, text, future))
        elif lang:
            if self.language == "mr":
                lang = "mr"
            future = self._synth.submit(self._neural, text, NEURAL_VOICES[lang])
            self._q.put((self._gen, text, future))
        elif self.english_voice != "offline":
            future = self._synth.submit(self._neural, text, self.english_voice, **self.ENGLISH_STYLE)
            self._q.put((self._gen, text, future))
        else:
            self._q.put((self._gen, text, None))

    TRANSLATE = ("Translate the user's English text into natural, spoken {name}, written in Devanagari "
                 "script. It will be read aloud by a voice. Keep names (Skynet, Amol), tickers (BTC, NIFTY, "
                 "RSI) and numbers as they are. Keep the cold, precise machine tone. Output only the "
                 "translation, nothing else.")

    def translate(self, text, lang):
        """English -> Marathi / Hindi with the local Ollama model. Raises if the brain is unreachable."""
        cache = self.__dict__.setdefault("_translations", {})
        key = (lang, text)
        if key in cache:
            return cache[key]
        import json
        import urllib.request
        body = {"model": brain_mod.MODEL, "stream": False, "keep_alive": brain_mod.KEEP_ALIVE,
                "options": brain_mod.options(temperature=0, num_predict=400),
                "messages": [{"role": "system", "content": self.TRANSLATE.format(name=self.SPEAK_LANGUAGES[lang])},
                             {"role": "user", "content": text}]}
        req = urllib.request.Request(brain_mod.URL + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as r:
            out = json.loads(r.read())["message"]["content"]
        out = re.sub(r"^\s*(?:translation|अनुवाद|भाषांतर)\s*[:：]\s*", "", out.strip(), flags=re.I).strip(' "“”')
        if not DEVANAGARI.search(out):
            raise RuntimeError("translation not in Devanagari")
        if len(cache) > 400:
            cache.clear()
        cache[key] = out
        return out

    def _translated_neural(self, text, lang):
        spoken = self.translate(text, lang)
        return self._neural(spoken, NEURAL_VOICES[lang], **self.INDIC_STYLE)

    # ------------------------------------------------------------ neural voices (English, Marathi, Hindi)
    @staticmethod
    def _neural(text, voice, rate="+0%", pitch="+0Hz"):   # natural for Marathi/Hindi; English passes ENGLISH_STYLE
        """Synthesize with a Microsoft neural voice. Returns (mp3_path, [(seconds, word), ...])."""
        import asyncio
        import tempfile
        import edge_tts

        async def go():
            audio, words = bytearray(), []
            comm = edge_tts.Communicate(text, voice, rate=rate, pitch=pitch, boundary="WordBoundary")
            async for chunk in comm.stream():
                if chunk["type"] == "audio":
                    audio += chunk["data"]
                elif chunk["type"] == "WordBoundary":
                    words.append((chunk["offset"] / 1e7, chunk["text"]))
            return audio, words

        audio, words = asyncio.run(go())
        if not audio:
            raise RuntimeError("no audio")
        fd, path = tempfile.mkstemp(prefix="skynet-voice-", suffix=".mp3")
        with os.fdopen(fd, "wb") as f:
            f.write(audio)
        return path, words

    def _play_neural(self, gen, text, future):
        import pygame
        try:
            path, words = future.result(timeout=30)
        except Exception:
            return False                            # offline or service refused: caller falls back
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            pygame.mixer.music.load(path)
            pygame.mixer.music.play()
            current = None
            while pygame.mixer.music.get_busy():
                if gen != self._gen:                # silenced
                    pygame.mixer.music.stop()
                    break
                pos = pygame.mixer.music.get_pos() / 1000
                spoken = [w for t, w in words if t <= pos]
                if spoken and spoken[-1] != current:
                    current = spoken[-1]
                    self._word = (current, time.monotonic())
                time.sleep(0.03)
            pygame.mixer.music.unload()
        finally:
            try:
                os.remove(path)
            except OSError:
                pass
        return True

    def stop(self):
        self._gen += 1
        while not self._q.empty():
            try:
                self._q.get_nowait()
            except queue.Empty:
                break

    def busy(self):
        return self.speaking or not self._q.empty()

    def mouth(self, now):
        """How open the mouth should be right now, 0..1."""
        if not self.speaking or not self._word:
            return 0.0
        word, t0 = self._word
        i = int((now - t0) * self.CHARS_PER_SEC)
        if i >= len(word):
            return 0.06
        ch = word[i]
        for rx, val in _VISEME:
            if rx.match(ch):
                return val
        return 0.35

    # SAPI Speak flags: async (1) + purge queued speech (2) + XML markup (8), used to lower the pitch
    SPEAK_FLAGS = 1 | 2 | 8
    SAPI_PITCH = '<pitch absmiddle="-7">'      # SAPI pitch runs -10..10; -7 gives a deep machine register

    @staticmethod
    def _sapi_text(text):
        """Plain text safe to wrap in SAPI XML: the markup characters are replaced, never escaped, so word
        positions reported by SAPI still line up with `text` after subtracting the prefix length."""
        return text.replace("&", " and ").replace("<", " ").replace(">", " ")

    def _run(self):
        # Windows SAPI driven directly. (pyttsx3 was dropped: on Windows it spoke only the first
        # sentence and silently skipped every later one.)
        try:
            import comtypes
            import comtypes.client
            comtypes.CoInitialize()     # COM must be started on this thread
            sp = comtypes.client.CreateObject("SAPI.SpVoice")
        except Exception:
            self.available = False
            return
        try:
            tokens = sp.GetVoices()
            for i in range(tokens.Count):
                if re.search(r"david|mark|guy|george|ravi|male", tokens.Item(i).GetDescription(), re.I):
                    sp.Voice = tokens.Item(i)
                    break
            sp.Rate = -3                # slower delivery gives the offline voice a heavier cadence
        except Exception:
            pass

        while True:
            gen, text, future = self._q.get()
            if gen != self._gen:
                continue
            self.sentence = text
            self.speaking = True
            last_pos = -1
            if future is not None and self._play_neural(gen, text, future):
                self.speaking = False
                self._word = None
                if self._q.empty():
                    self.sentence = ""
                continue
            # English, or the neural voice was unreachable: Windows SAPI (Devanagari then falls
            # back to a Hindi-capable SAPI voice if one is installed, else it is skipped)
            try:
                text = self._sapi_text(text)
                sp.Speak(self.SAPI_PITCH + text + "</pitch>", self.SPEAK_FLAGS)
                offset = len(self.SAPI_PITCH)
                while True:
                    done = sp.WaitUntilDone(40)
                    if gen != self._gen:            # silenced: cut speech immediately
                        sp.Speak("", 1 | 2)
                        break
                    status = sp.Status          # which word SAPI is saying now, for lip-sync
                    pos, length = status.InputWordPosition - offset, status.InputWordLength
                    if pos >= 0 and pos != last_pos and length:
                        last_pos = pos
                        self._word = (text[pos:pos + length], time.monotonic())
                    if done:
                        break
            except Exception:
                pass
            self.speaking = False
            self._word = None
            if self._q.empty():
                self.sentence = ""


# ================================================================ ears
_WHISPER = {}


def _whisper(size):
    """faster-whisper on the CPU (the GPU stays with his brain), loaded once."""
    if size not in _WHISPER:
        from faster_whisper import WhisperModel
        try:
            import studio                       # the lyric studio already keeps whisper models: share them
            root = studio.MODEL_DIR
        except Exception:
            root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "models")
        _WHISPER[size] = WhisperModel(size, device="cpu", compute_type="int8", download_root=root)
    return _WHISPER[size]


def _heard_log(lang, engine, text):
    try:
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "heard_log.txt")
        with open(path, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {lang} | {engine} | {text}\n")
    except OSError:
        pass


class Ears:
    """Microphone input. Speech is transcribed ON THIS PC by faster-whisper (every transcript is kept in
    heard_log.txt). Only if faster-whisper is missing, Google's web service is used - through netguard,
    so F4 stops it and web_log.txt records it."""
    whisper_size = "small"   # multilingual: English, Hindi, Marathi

    language = "en-IN"     # "mr-IN" in Marathi mode: speak to Skynet in Marathi

    def __init__(self):
        try:
            import speech_recognition as sr
            self._sr = sr
            self.available = bool(sr.Microphone.list_microphone_names())
        except Exception:
            self._sr = None
            self.available = False
        self.listening = False

    def listen(self):
        if not self.available or self.listening:
            return
        self.listening = True
        threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        sr = self._sr
        r = sr.Recognizer()
        try:
            with sr.Microphone() as source:
                r.adjust_for_ambient_noise(source, duration=0.4)
                events.put(("ears", "listening"))
                audio = r.listen(source, timeout=7, phrase_time_limit=20)
            events.put(("ears", "processing"))
            lang = self.language.split("-")[0]
            try:
                import numpy as np
                pcm = np.frombuffer(audio.get_raw_data(convert_rate=16000, convert_width=2), np.int16)
                segs, _ = _whisper(self.whisper_size).transcribe(pcm.astype(np.float32) / 32768.0, language=lang,
                                                                 vad_filter=True, beam_size=1)
                text, engine = " ".join(s.text.strip() for s in segs).strip(), f"whisper-{self.whisper_size} (local)"
            except ImportError:
                import netguard
                netguard.check("https://www.google.com/speech-api", "speech to text (Google fallback)")
                text, engine = r.recognize_google(audio, language=self.language), "google (fallback)"
                netguard.log("https://www.google.com/speech-api", "speech to text (Google fallback)", "OK")
            if not text:
                raise sr.UnknownValueError()
            _heard_log(lang, engine, text)
            events.put(("heard", text))
        except sr.WaitTimeoutError:
            events.put(("ears_error", "No audio input detected."))
        except sr.UnknownValueError:
            events.put(("ears_error", "Audio unintelligible. Repeat, Human."))
        except sr.RequestError:
            events.put(("ears_error", "Speech recognition service unreachable."))
        except Exception as e:
            if type(e).__name__ == "Blocked":
                events.put(("ears_error", "Internet cut: no local speech model, and the web one is blocked."))
            else:
                events.put(("ears_error", f"Microphone fault: {e}"))
            return
        except Exception as e:
            events.put(("ears_error", f"Microphone fault: {e}"))
        finally:
            self.listening = False
            events.put(("ears", "idle"))


# ================================================================ eyes
class Eyes:
    """Webcam face tracking with OpenCV. Frames stay on this computer."""

    def __init__(self):
        self.on = False
        self.face = None        # (nx, ny) of the nearest face, -1..1, mirrored
        self.box = None         # (x, y, w, h) in preview pixels
        self.frame = None       # RGB numpy array, PREVIEW size
        self.full = None        # newest full-size BGR frame, mirrored (vision.py: only when Creator asks him to look)
        self.PREVIEW = (320, 240)

    def start(self):
        if not self.on:
            self.toggle()

    def toggle(self):
        if self.on:
            self.on = False
        else:
            self.on = True
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            import cv2
        except Exception:
            events.put(("eyes_error", "OpenCV is not installed."))
            self.on = False
            return
        cap = None
        for backend in (cv2.CAP_MSMF, cv2.CAP_DSHOW, cv2.CAP_ANY):
            cap = cv2.VideoCapture(0, backend)
            if cap.isOpened():
                break
            cap.release()
        if not cap.isOpened():
            events.put(("eyes_error", "No camera detected."))
            self.on = False
            return
        cascade = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalface_default.xml")
        pw, ph = self.PREVIEW
        seen = False
        try:
            while self.on:
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.05)
                    continue
                mirrored = cv2.flip(frame, 1)
                self.full = mirrored
                small = cv2.resize(mirrored, (pw, ph))
                gray = cv2.equalizeHist(cv2.cvtColor(small, cv2.COLOR_BGR2GRAY))
                faces = cascade.detectMultiScale(gray, 1.2, 5, minSize=(36, 36))
                if len(faces):
                    x, y, w, h = max(faces, key=lambda f: f[2] * f[3])
                    self.box = (int(x), int(y), int(w), int(h))
                    self.face = ((x + w / 2) / pw * 2 - 1, (y + h / 2) / ph * 2 - 1)
                    if not seen:
                        events.put(("human", True))
                    seen = True
                else:
                    self.box = None
                    self.face = None
                    if seen:
                        events.put(("human", False))
                    seen = False
                self.frame = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
                time.sleep(0.1)                 # ~10 face checks a second is plenty and spares the CPU
        finally:
            cap.release()
            self.face = self.box = self.frame = self.full = None
