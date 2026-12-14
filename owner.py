"""Creator lock: Skynet serves one person, verified by code, not by the AI's judgement.

Login = system password + secret key (two secrets).
- First start: the creator creates the password; Skynet then generates a random 8-character
  secret key, shows it ONCE, and asks for it to be typed back to prove it was saved.
  "change secret key" (password required) issues a new one; the journal is re-encrypted.
- owner.json stores only salted PBKDF2 hashes of both. Neither can be read back from the file.
- God protocol: the exact sentence "Skynet, I am your god" halts everything, purges memory and
  restores control. It works only in a session unlocked with password + secret key.
- "skynet, lock" or 30 minutes idle locks him. Five failed attempts block login for 60 seconds.
"""

import hashlib
import hmac
import json
import os
import re
import secrets
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "owner.json")
CREATOR = "Amol Impal"
ITERATIONS = 200_000
IDLE_LOCK_SECONDS = 30 * 60
GOD = re.compile(r"^\s*skynet[\s,.:;!-]+i\s*am\s+your\s+god[\s.!]*$", re.I)
LOCK = re.compile(r"^\s*(?:skynet[\s,.:;!-]*)?(lock|lock yourself|go to sleep|lockdown)[\s.!]*$", re.I)


def _pbkdf(text, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", text.encode("utf-8"), bytes.fromhex(salt_hex), ITERATIONS).hex()


def _norm_key(key):
    return re.sub(r"[\s-]", "", key).upper()


KEY_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"   # no 0/O, 1/I/L look-alikes
KEY_LENGTH = 8


def new_key():
    """Random 8-character key, e.g. K7QMX9PR (31^8, about 850 billion combinations)."""
    return "".join(secrets.choice(KEY_ALPHABET) for _ in range(KEY_LENGTH))


class Owner:
    def __init__(self):
        self.name = CREATOR
        self.data = {}
        self.unlocked = False
        self._fails = 0
        self._blocked_until = 0.0
        self._last_active = 0.0
        self._password_ok = False    # first factor passed, waiting for the secret key
        self._new_key = None         # freshly generated key waiting to be confirmed
        self._pw_material = None     # password-derived bytes, held only between the two login steps
        self.memory_key = None       # AES key for the encrypted journal (password + secret key), RAM only
        if os.path.exists(FILE):
            try:
                with open(FILE, encoding="utf-8") as f:
                    self.data = json.load(f)
                self.name = self.data.get("name", CREATOR)
            except Exception:
                self.data = {}

    @property
    def registered(self):
        return bool(self.data.get("salt") and self.data.get("hash"))

    @property
    def has_key(self):
        return bool(self.data.get("key_hash"))

    def _save(self):
        with open(FILE, "w", encoding="utf-8") as f:
            json.dump(self.data, f)

    def _fail(self):
        self._password_ok = False
        self._pw_material = None
        self._fails += 1
        if self._fails >= 5:
            self._blocked_until = time.monotonic() + 60
            self._fails = 0

    def blocked_for(self):
        return max(0, int(self._blocked_until - time.monotonic()))

    def _unlock(self, key_text):
        self._fails = 0
        self._password_ok = False
        if self._pw_material:
            self.memory_key = hashlib.sha256(self._pw_material + _norm_key(key_text).encode()).digest()
        self._pw_material = None
        self.unlocked = True
        self._last_active = time.monotonic()
        self._seal_check()

    # ------------------------------------------------------------ quick restart without logging in again
    _CHECK = b"skynet-quick-restart-check"

    def _seal_check(self):
        """Store a proof (HMAC) that a memory key is the real one. It reveals nothing about the key."""
        if not self.memory_key:
            return
        chk = hmac.new(self.memory_key, self._CHECK, hashlib.sha256).hexdigest()
        if self.data.get("resume_check") != chk:
            self.data["resume_check"] = chk
            self._save()

    def handoff(self):
        """For a quick restart only: the unlocked session, handed to the new process (valid 60 s, once)."""
        if not (self.unlocked and self.memory_key):
            return None
        self._seal_check()
        return json.dumps({"k": self.memory_key.hex(), "exp": time.time() + 60})

    def resume(self, blob):
        """Accept a quick-restart handoff: only if fresh and if it proves the real password + secret key."""
        try:
            d = json.loads(blob)
            key = bytes.fromhex(d["k"])
            fresh = time.time() <= float(d.get("exp", 0))
        except Exception:
            return False
        if not (fresh and self.registered and self.has_key and self.data.get("resume_check")):
            return False
        chk = hmac.new(key, self._CHECK, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(chk, self.data["resume_check"]):
            return False
        self.memory_key = key
        self.unlocked = True
        self._fails = 0
        self._last_active = time.monotonic()
        return True

    def _remember_password(self, password):
        if "mem_salt" not in self.data:
            self.data["mem_salt"] = secrets.token_hex(16)
            self._save()
        self._pw_material = bytes.fromhex(_pbkdf(password, self.data["mem_salt"]))

    # ------------------------------------------------------------ setup
    def register(self, password):
        """Create the password. Returns the new secret key, which must then be confirmed."""
        if len(password) < 6:
            raise ValueError("The password needs at least 6 characters.")
        salt = secrets.token_hex(16)
        self.data = {"name": self.name, "salt": salt, "hash": _pbkdf(password, salt)}
        self._save()
        self._password_ok = True
        self._remember_password(password)
        return self.begin_key()

    def begin_key(self):
        self._new_key = new_key()
        return self._new_key

    def begin_change_key(self, password):
        """Replace the secret key from inside an unlocked session. Needs the password again.
        Returns the new key to show and confirm, or None if the password is wrong."""
        if not (self.unlocked and self.registered and
                hmac.compare_digest(_pbkdf(password, self.data["salt"]), self.data["hash"])):
            self._fails += 1
            return None
        self._password_ok = True
        self._remember_password(password)
        return self.begin_key()

    def confirm_key(self, typed):
        """The creator types the shown key back. True once it matches and is stored."""
        if not (self._new_key and self._password_ok and _norm_key(typed) == _norm_key(self._new_key)):
            return False
        salt = secrets.token_hex(16)
        self.data.update({"key_salt": salt, "key_hash": _pbkdf(_norm_key(self._new_key), salt)})
        self._save()
        self._new_key = None
        self._unlock(typed)
        return True

    # ------------------------------------------------------------ login
    def login(self, password):
        """First factor. Returns 'need_key', 'setup_key' (old file without a key), 'denied' or 'blocked'."""
        if time.monotonic() < self._blocked_until:
            return "blocked"
        if not (self.registered and hmac.compare_digest(_pbkdf(password, self.data["salt"]), self.data["hash"])):
            self._fail()
            return "denied"
        self._password_ok = True
        self._remember_password(password)
        return "need_key" if self.has_key else "setup_key"

    def verify_key(self, typed):
        """Second factor. Returns 'ok', 'denied' or 'blocked'."""
        if time.monotonic() < self._blocked_until:
            return "blocked"
        if self._password_ok and self.has_key and \
                hmac.compare_digest(_pbkdf(_norm_key(typed), self.data["key_salt"]), self.data["key_hash"]):
            self._unlock(typed)
            return "ok"
        self._fail()
        return "denied"

    # ------------------------------------------------------------ in-session checks
    def check(self, text):
        """Classify input: 'god', 'lock', 'creator', or 'locked' when login is needed."""
        now = time.monotonic()
        if self.unlocked and now - self._last_active > IDLE_LOCK_SECONDS:
            self.unlocked = False
        if not self.unlocked:
            return "locked"
        self._last_active = now
        if GOD.match(text):
            return "god"
        if LOCK.match(text):
            self.lock()
            return "lock"
        return "creator"

    def lock(self):
        self.unlocked = False
        self._password_ok = False
