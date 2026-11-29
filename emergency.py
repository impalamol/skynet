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
import urllib.parse
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "emergency.json")

# Only the creator's exact sentence activates the protocol (punctuation and case do not matter).
TRIGGER = re.compile(r"^\s*skynet[\s,.:;!-]+i\s*am\s+in\s+danger[\s,.:;!-]+save\s+me[\s.!]*$", re.I)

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
