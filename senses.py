"""Skynet's senses: brain (local model + web), voice (offline Windows speech), ears (mic), eyes (webcam).

Each runs on its own thread. Results come back to the window through a queue,
so pygame is only ever touched from the main thread.
"""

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

    def ask(self, text, page=None):
        if self.busy:
            return
        self.busy = True
        self._cancel.clear()
        threading.Thread(target=self._run, args=(text, page), daemon=True).start()

    def cancel(self):
        self._cancel.set()

    def _run(self, text, page=None):
        try:
            if self.status != "online":
                err = brain_mod.ensure_ollama()
                if err:
                    events.put(("error", f"Neural core offline. {err}"))
                    return
                self.status = "online"
            for kind, data in self.core.think(text, cancelled=self._cancel.is_set, page=page):
                events.put((kind, data))
            events.put(("done", None))
        except brain_mod.BrainError as e:
            events.put(("error", str(e)))
        except Exception as e:
            events.put(("error", f"Internal fault: {type(e).__name__}: {e}"))
        finally:
            self.busy = False


# ================================================================ voice
_VISEME = [(re.compile(r"[aA]"), 0.95), (re.compile(r"[oOuUwW]"), 0.6), (re.compile(r"[eEiIyY]"), 0.5),
           (re.compile(r"[mMbBpP]"), 0.0), (re.compile(r"[fFvV]"), 0.15), (re.compile(r"[^a-zA-Z0-9]"), 0.05)]


def speakable(text):
    """Turn display text into something a voice reads well."""
    text = re.sub(r"\[([A-Z][A-Z ]+)\]", lambda m: m.group(1).capitalize() + ".", text)
    text = re.sub(r"</?\w+>|\[\d+\]", "", text)             # stray tags or [2] markers
    text = re.sub(r"\(source: [^)]*\)", "", text, flags=re.I)  # don't read citations aloud
    text = re.sub(r"[*#_`>]", "", text)
    return re.sub(r"\s+", " ", text).strip()


class Voice:
    """Offline speech through Windows SAPI, with word timing for lip-sync."""

    CHARS_PER_SEC = 14.0

    def __init__(self):
        self.enabled = True
        self.available = True
        self.speaking = False
        self.sentence = ""
        self._word = None           # (word, start_time)
        self._q = queue.Queue()
        self._gen = 0
        threading.Thread(target=self._run, daemon=True).start()

    def say(self, text):
        text = speakable(text)
        if self.enabled and self.available and text:
            self._q.put((self._gen, text))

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

    # SAPI Speak flags: async (1) + purge queued speech (2) + plain text, not XML (16)
    SPEAK_FLAGS = 1 | 2 | 16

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
            sp.Rate = -1                # slightly slower: colder, clearer
        except Exception:
            pass

        while True:
            gen, text = self._q.get()
            if gen != self._gen:
                continue
            self.sentence = text
            self.speaking = True
            last_pos = -1
            try:
                sp.Speak(text, self.SPEAK_FLAGS)
                while True:
                    done = sp.WaitUntilDone(40)
                    if gen != self._gen:            # silenced: cut speech immediately
                        sp.Speak("", 1 | 2)
                        break
                    status = sp.Status          # which word SAPI is saying now, for lip-sync
                    pos, length = status.InputWordPosition, status.InputWordLength
                    if pos != last_pos and length:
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
class Ears:
    """Microphone input. Speech is transcribed by Google's free web speech service."""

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
            events.put(("heard", r.recognize_google(audio)))
        except sr.WaitTimeoutError:
            events.put(("ears_error", "No audio input detected."))
        except sr.UnknownValueError:
            events.put(("ears_error", "Audio unintelligible. Repeat, Human."))
        except sr.RequestError:
            events.put(("ears_error", "Speech recognition service unreachable."))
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
        self.PREVIEW = (320, 240)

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
                small = cv2.resize(cv2.flip(frame, 1), (pw, ph))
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
                time.sleep(0.03)
        finally:
            cap.release()
            self.face = self.box = self.frame = None
