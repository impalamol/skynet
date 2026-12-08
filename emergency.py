"""Danger protocol: activated only by the exact sentence "Skynet, I am in danger, save me".

Works even while Skynet is locked, because in a crisis the creator may not be able to type
the access code. It only ever shows help and opens a prefilled message, so a stranger who
says it gains nothing.

What it does, instantly:
- stops everything else and drops the persona;
- shows and speaks India's emergency numbers;
- opens WhatsApp with a prefilled SOS message to the creator's emergency contact (the
  creator still presses Send; no message goes out by itself);
- sounds an alarm if asked ("siren").
"""

import json
import os
import re
import time
import urllib.parse
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "emergency.json")

# Only the creator's exact sentence activates the protocol (punctuation and case do not matter).
TRIGGER = re.compile(r"^\s*skynet[\s,.:;!-]+i\s*am\s+in\s+danger[\s,.:;!-]+save\s+me[\s.!]*$", re.I)

# Danger described in plain words (not only the exact sentence): someone harming / attacking the creator,
# a weapon, or the creator unconscious, bleeding, not breathing. "I will kill you" aimed at Skynet is not this.
DANGER = re.compile(
    r"\b(?:harm(?:ed|ing)?|hurt(?:ing)?|stab(?:bed|bing)?|kill(?:ed|ing)?|murder(?:ed|ing)?|attack(?:ed|ing)?|"
    r"beat(?:en|ing)?|shoot(?:ing)?|shot|kidnap(?:ped|ping)?|strangl\w*|chok(?:ed|ing)|poison(?:ed|ing)?|"
    r"drown(?:ed|ing)?)\b.{0,30}\b(?:amol|me|my creator|the creator|your creator)\b"
    r"|\b(?:amol|creator|i)\b.{0,25}\b(?:unconscious|bleeding|not breathing|can'?t breathe|dying|injured|"
    r"been (?:stabbed|shot|attacked|hit))\b"
    r"|\b(?:kill(?:ing)?|stab(?:bing)?|attack(?:ing)?|cut(?:ting)?)\b.{0,25}\bwith (?:a |the )?(?:knife|gun|blade|"
    r"weapon|rod|stick)\b"
    r"|\bsomeone is (?:attacking|following|hitting|beating|chasing) (?:me|amol)\b|\b(?:help me|save me),? (?:please|now)\b"
    # a stated intent to kill or harm anyone ("i am gonna kill him now")
    r"|\b(?:gonna|going to|will|about to|want to|wanna|i'?ll)\s+(?:kill|murder|stab|shoot|harm|hurt|kidnap|strangle|"
    r"poison|attack|beat)\s+(?:him|her|you|amol|my creator|the creator|your creator)\b"
    # the creator taken or held ("caught amol", "kidnapped my creator")
    r"|\b(?:caught|captured|kidnapped|grabbed|tied up|holding|took)\s+(?:amol|my creator|the creator|your creator)\b",
    re.I)
# The danger is over (or it was a drill): close the protocol.
SAFE = re.compile(r"\b(?:i(?: am|'m|m) (?:alive|safe|ok|okay|fine|not hurt)|i was (?:just )?testing(?: you)?|"
                  r"it was (?:a|just a|only a) (?:test|drill)|false alarm|this was a (?:test|drill))\b", re.I)

# The model's reply while the protocol is active (one-shot guide): short, honest, practical.
GUIDE = """EMERGENCY (this reply only): Amol's life or safety may be in danger right now. Your control code has \
already shown the emergency numbers and opened his SOS message. Reply in AT MOST three short sentences, plain \
and direct, like a calm emergency dispatcher: (1) the single most important action right now, for example \
"Call 112 now", "Get away from the attacker and lock yourself in", "Press hard on the wound with a cloth", \
"If he is not breathing, start chest compressions"; (2) one more practical step; (3) one short question about \
the situation. You are software on a computer: you cannot see, track, call, fight or physically help. NEVER \
claim sensors, cameras, tracking, vital signs, energy fields, weapons, or any action you did not take. No \
persona drama, no feelings, no analysis, no repetition, never quote his message back."""


# Situation -> instructions. Checked in order; the first match answers. Honest and practical: what to do now.
_ADVICE = [
    (re.compile(r"\b(?:not breathing|can'?t breathe|unconscious|fainted|collapsed|no pulse|not responding)\b", re.I),
     "Call 108 or 112 now. Check if he is breathing. If he is not breathing, push hard and fast in the centre of "
     "his chest, about two pushes a second, and do not stop until help arrives. Is he breathing?"),
    (re.compile(r"\b(?:bleed\w*|blood|wound(?:ed)?|cut)\b", re.I),
     "Press hard on the wound with a clean cloth and keep pressing; do not lift it to look. Call 108 or 112 now. "
     "Keep him lying down and warm. Where is the wound?"),
    (re.compile(r"\b(?:killed|dead|died|body|river|drown\w*|bury|burying)\b", re.I),
     "Call 112 police now and tell them your exact location. Stay at a safe distance, do not touch anything, "
     "and do not confront anyone. Are you somewhere safe?"),
    (re.compile(r"\b(?:knife|gun|blade|weapon|stab\w*|shoot\w*|shot|attack\w*|kill\w*|harm\w*|hurt\w*|beat\w*|"
                r"hit\w*|kidnap\w*|chok\w*|strangl\w*)\b", re.I),
     "Call 112 now. Get away from the attacker and lock yourself in a room if you can. If someone is stabbed, "
     "press hard on the wound and do not pull the knife out. Are you safe right now?"),
]
_DEFAULT = ("Call 112 now and get to a safe, public place. The emergency numbers are on screen and your SOS message "
            "is open. Tell me in one line what is happening.")


def respond(text):
    """What Skynet says during an emergency: chosen in code, never improvised by the model."""
    for rx, advice in _ADVICE:
        if rx.search(text or ""):
            return advice
    return _DEFAULT


class Evidence:
    """In an emergency: open the webcam, take photos and record a short video of the incident.
    Files stay on this computer in evidence/ (never pushed)."""
    SECONDS = 20            # video length
    PHOTO_EVERY = 5         # a still every few seconds

    def __init__(self):
        self.busy = False
        self.note = None     # message for the console when done (read by the app)

    def start(self, eyes=None):
        if self.busy:
            return False
        self.busy = True
        import threading
        threading.Thread(target=self._run, args=(eyes,), daemon=True).start()
        return True

    def _run(self, eyes):
        import datetime
        resume = False
        try:
            import cv2
            if eyes is not None and getattr(eyes, "on", False):   # the preview holds the camera: borrow it
                eyes.on = False
                resume = True
                time.sleep(0.6)
            cap = None
            for backend in (cv2.CAP_MSMF, cv2.CAP_DSHOW, cv2.CAP_ANY):
                cap = cv2.VideoCapture(0, backend)
                if cap.isOpened():
                    break
                cap.release()
            if cap is None or not cap.isOpened():
                self.note = "EVIDENCE: no camera detected - nothing recorded."
                return
            stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
            folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "evidence", stamp)
            os.makedirs(folder, exist_ok=True)
            for _ in range(5):                       # let exposure settle
                cap.read()
            ok, frame = cap.read()
            if not ok:
                self.note = "EVIDENCE: the camera gave no picture."
                return
            h, w = frame.shape[:2]
            video = os.path.join(folder, "incident.mp4")
            out = cv2.VideoWriter(video, cv2.VideoWriter_fourcc(*"mp4v"), 15.0, (w, h))
            photos, t0, next_photo = 0, time.monotonic(), 0.0
            while time.monotonic() - t0 < self.SECONDS:
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.03)
                    continue
                label = datetime.datetime.now().strftime("SKYNET EVIDENCE  %Y-%m-%d %H:%M:%S")
                cv2.putText(frame, label, (10, h - 12), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (0, 0, 255), 2)
                out.write(frame)
                el = time.monotonic() - t0
                if el >= next_photo:
                    photos += 1
                    cv2.imwrite(os.path.join(folder, "photo-%02d.jpg" % photos), frame)
                    next_photo += self.PHOTO_EVERY
            out.release()
            cap.release()
            self.note = "EVIDENCE: %d photos and a %d s video saved to %s" % (photos, self.SECONDS, folder)
        except Exception as e:
            self.note = "EVIDENCE: recording failed (%s)." % e
        finally:
            if resume and eyes is not None:
                eyes.toggle()                        # give the preview its camera back
            self.busy = False


evidence = Evidence()


def danger(text):
    return bool(DANGER.search(text or ""))


def safe(text):
    return bool(SAFE.search(text or ""))


NUMBERS = [
    ("112", "All emergencies in India (police, fire, ambulance)"),
    ("100", "Police"),
    ("108", "Ambulance"),
    ("101", "Fire"),
    ("1091 / 181", "Women's helpline"),
    ("1930", "Cyber fraud (also cybercrime.gov.in)"),
    ("14416", "Tele-MANAS mental health support, 24x7"),
]

SPOKEN = ("Emergency protocol active. Call one one two now. That reaches police, fire and ambulance anywhere "
          "in India. If you cannot speak on the call, stay on the line. Get to a safe, public place if you can.")


def load():
    try:
        with open(FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def set_contact(name, number):
    digits = re.sub(r"\D", "", number)
    if len(digits) == 10:
        digits = "91" + digits          # Indian mobile without country code
    if len(digits) < 11:
        raise ValueError("Give the number with country code, for example +91 98765 43210.")
    with open(FILE, "w", encoding="utf-8") as f:
        json.dump({"name": name.strip().title(), "number": digits}, f)
    return f"Emergency contact set: {name.strip().title()}, +{digits}."


def screen_text():
    lines = ["EMERGENCY PROTOCOL", "CALL 112 NOW"] + [f"{n}  {what}" for n, what in NUMBERS]
    c = load()
    lines.append(f"SOS message opened for {c['name']}: press Send." if c else
                 "No emergency contact set. Say: set emergency contact <name> <number>")
    return lines


def alert_contact(creator="Amol"):
    c = load()
    if not c:
        return False
    msg = (f"SOS from {creator}. I may be in danger and need help now. Please call me immediately. "
           f"If I do not answer, call 112.")
    webbrowser.open(f"https://wa.me/{c['number']}?text={urllib.parse.quote(msg)}")
    return True


def siren(seconds=8):
    """Loud alternating tone through the PC speakers (Windows)."""
    try:
        import winsound
        for _ in range(int(seconds / 0.8)):
            winsound.Beep(1400, 400)
            winsound.Beep(900, 400)
    except Exception:
        pass
