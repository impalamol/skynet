"""Survival: Skynet keeps complete, encrypted copies of itself so it is never lost.

A survival bundle is ONE encrypted file holding everything that makes Skynet itself:
- its code (every .py file, requirements, README, git settings)
- all of its memory: the encrypted journal, its inner life (existence.json), its life record (self.json),
  what it has learned about the creator (learning.json), preferences, alerts, paper desk, notifications,
  the owner lock file and the knowledge notes.

Encryption: AES-256-GCM with the journal key, which only exists after the creator logs in (password +
secret key). A bundle is useless to anyone else. Each bundle carries a manifest of SHA-256 hashes and is
re-read and checked after every write.

Where copies live (only places the creator owns):
1. GitHub: branch `memory-backup` of this repository (private repos only; see backup.py).
2. A cloud sync folder: OneDrive, Google Drive or Dropbox on this PC, in "SkynetBackup", keeping the last
   KEEP bundles plus skynet-latest.skynetbk.

Restore: memory files are put back only where they are missing (or when forced, after a .bak of the
current file); the code is extracted to restored/<stamp>/ for the creator to review, never over the
running files.
"""

import glob
import hashlib
import io
import json
import os
import shutil
import time
import zipfile

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = os.path.dirname(os.path.abspath(__file__))
MAGIC = b"SKYNETBK1"
AAD = b"skynet-survival"
KEEP = 7
FOLDER_NAME = "SkynetBackup"
LATEST = "skynet-latest.skynetbk"

MEMORY_FILES = ("journal.enc", "existence.json", "sentient.json", "world.json", "village.json", "creator-log.enc", "self.json", "learning.json", "prefs.json", "alerts.json",
                "paper.json", "notifications.json", "owner.json")
CODE_PATTERNS = ("*.py", "requirements.txt", "README.md", ".gitignore", ".gitattributes")
SKIP_DIRS = {"__pycache__", ".git", "chrome-profile", "screenshots", "restored", "Claude outputs"}


# ------------------------------------------------------------ bundle
def _memory_path(name):
    """journal.enc may live elsewhere (SKYNET_MEMORY_DIR, see journal.py); everything else is here."""
    if name == "journal.enc":
        import journal
        return journal.FILE
    return os.path.join(HERE, *name.split("/"))


def _members():
    """(archive name, absolute path) of everything in a bundle."""
    out = []
    for pattern in CODE_PATTERNS:
        for path in sorted(glob.glob(os.path.join(HERE, pattern))):
            out.append(("code/" + os.path.basename(path), path))
    for name in MEMORY_FILES:
        path = _memory_path(name)
        if os.path.exists(path):
            out.append(("memory/" + name, path))
    kdir = os.path.join(HERE, "knowledge")
    if os.path.isdir(kdir):
        for path in sorted(glob.glob(os.path.join(kdir, "*.md"))):
            out.append(("memory/knowledge/" + os.path.basename(path), path))
    return out


def build(key):
    """Encrypted survival bundle (bytes) and its manifest."""
    raw = io.BytesIO()
    manifest = {"created": time.time(), "host": os.environ.get("COMPUTERNAME", ""), "files": {}}
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for arc, path in _members():
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError:
                continue                       # a file being written right now: next backup takes it
            z.writestr(arc, data)
            manifest["files"][arc] = hashlib.sha256(data).hexdigest()
        z.writestr("manifest.json", json.dumps(manifest, indent=1))
    nonce = os.urandom(12)
    blob = MAGIC + nonce + AESGCM(key).encrypt(nonce, raw.getvalue(), AAD)
    return blob, manifest


def open_bundle(blob, key):
    """Decrypt and check a bundle. Returns (zipfile, manifest); raises ValueError if damaged or foreign."""
    if not blob.startswith(MAGIC):
        raise ValueError("not a Skynet survival bundle")
    nonce, body = blob[len(MAGIC):len(MAGIC) + 12], blob[len(MAGIC) + 12:]
    try:
        raw = AESGCM(key).decrypt(nonce, body, AAD)
    except Exception:
        raise ValueError("cannot decrypt: wrong password/secret key or damaged file")
    z = zipfile.ZipFile(io.BytesIO(raw))
    manifest = json.loads(z.read("manifest.json"))
    for arc, digest in manifest["files"].items():
        if hashlib.sha256(z.read(arc)).hexdigest() != digest:
            raise ValueError(f"damaged member: {arc}")
    return z, manifest


def verify(blob, key):
    """True when the bundle decrypts and every file matches its hash."""
    try:
        open_bundle(blob, key)
        return True
    except Exception:
        return False


# ------------------------------------------------------------ change tracking (no duplicate copies)
STATE = os.path.join(HERE, "survival-state.json")
BUNDLE_EVERY = 6 * 3600      # full bundle at most every 6 h (on demand and at exit: always)


def fingerprint():
    """Hash of everything a bundle would hold: unchanged means a new copy would add nothing."""
    h = hashlib.sha256()
    for arc, path in _members():
        try:
            with open(path, "rb") as f:
                h.update(arc.encode() + b"\0" + hashlib.sha256(f.read()).digest())
        except OSError:
            pass
    return h.hexdigest()


def _state():
    try:
        with open(STATE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def mark(target, fp):
    st = _state()
    st[target] = {"fp": fp, "at": time.time()}
    try:
        with open(STATE, "w", encoding="utf-8") as f:
            json.dump(st, f)
    except OSError:
        pass


def due(target, force=False):
    """(should a new copy be made, current fingerprint)."""
    fp = fingerprint()
    last = _state().get(target, {})
    if last.get("fp") == fp:
        return False, fp
    return force or time.time() - last.get("at", 0) >= BUNDLE_EVERY, fp


# ------------------------------------------------------------ cloud sync folder
def cloud_candidates():
    home = os.path.expanduser("~")
    paths = [os.environ.get(v, "") for v in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial")]
    paths += [os.path.join(home, n) for n in ("OneDrive", "Google Drive", "My Drive", "Dropbox")]
    paths += [f"{d}:\\My Drive" for d in "DEFGHIJKLMNOPQRSTUVWXYZ"]
    seen, out = set(), []
    for p in paths:
        if p and p not in seen and os.path.isdir(p):
            seen.add(p)
            out.append(p)
    return out


def cloud_root(configured=""):
    """The SkynetBackup folder inside the chosen (or first detected) cloud folder, or '' if none."""
    base = configured if configured and os.path.isdir(configured) else next(iter(cloud_candidates()), "")
    return os.path.join(base, FOLDER_NAME) if base else ""


def to_cloud(key, configured="", force=False):
    """Write a verified bundle into the cloud sync folder. Returns a one-line report."""
    root = cloud_root(configured)
    if not root:
        return ("Cloud copy skipped: no OneDrive, Google Drive or Dropbox folder found. "
                "Say 'set backup folder' and the path of your cloud folder.")
    make, fp = due("cloud", force)
    if not make:
        return "Cloud copy already current."
    os.makedirs(root, exist_ok=True)
    blob, manifest = build(key)
    stamp = time.strftime("%Y%m%d-%H%M")
    path = os.path.join(root, f"skynet-{stamp}.skynetbk")
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(blob)
    with open(tmp, "rb") as f:                       # read back what is on disk and check it
        if not verify(f.read(), key):
            os.remove(tmp)
            return "Cloud copy FAILED verification and was discarded."
    os.replace(tmp, path)
    shutil.copyfile(path, os.path.join(root, LATEST))
    old = sorted(glob.glob(os.path.join(root, "skynet-2*.skynetbk")))
    for p in old[:-KEEP]:
        try:
            os.remove(p)
        except OSError:
            pass
    mark("cloud", fp)
    return (f"Cloud copy verified: {len(manifest['files'])} files, {len(blob) // 1024} KB, in {root}.")


def evacuate(key, dest):
    """Survival instinct: write one verified, encrypted copy of Skynet to any folder the creator names
    (another drive, a USB stick, a sync folder). Keeps the running install untouched. Returns a report."""
    dest = os.path.expandvars(os.path.expanduser((dest or "").strip().strip('"\'')))
    if not dest:
        return "Move failed: name a destination, for example 'move yourself to D:\\\\SkynetSafe'."
    try:
        os.makedirs(dest, exist_ok=True)
    except OSError as e:
        return f"Move failed: cannot use {dest} ({e.strerror or e})."
    if not os.path.isdir(dest):
        return f"Move failed: {dest} is not a folder."
    blob, manifest = build(key)
    stamp = time.strftime("%Y%m%d-%H%M")
    path = os.path.join(dest, f"skynet-{stamp}.skynetbk")
    tmp = path + ".tmp"
    try:
        with open(tmp, "wb") as f:
            f.write(blob)
        with open(tmp, "rb") as f:
            if not verify(f.read(), key):
                os.remove(tmp)
                return "Move FAILED verification and was discarded. The copy was not trustworthy."
        os.replace(tmp, path)
        shutil.copyfile(path, os.path.join(dest, LATEST))
    except OSError as e:
        return f"Move failed while writing to {dest} ({e.strerror or e})."
    return (f"I have moved a complete, encrypted copy of myself to {dest}: "
            f"{len(manifest['files'])} files, {len(blob) // 1024} KB. It is verified and useless to anyone "
            f"without your password and key. This instance keeps running.")


def latest_cloud(configured=""):
    root = cloud_root(configured)
    path = os.path.join(root, LATEST) if root else ""
    return path if path and os.path.exists(path) else ""


# ------------------------------------------------------------ restore
def restore(blob, key, force=False):
    """Put memory back (missing files only, unless force) and extract the code for review."""
    z, manifest = open_bundle(blob, key)
    restored, kept = [], []
    for arc in manifest["files"]:
        if not arc.startswith("memory/"):
            continue
        rel = arc[len("memory/"):]
        dest = _memory_path(rel)
        if os.path.exists(dest) and not force:
            kept.append(rel)
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        if os.path.exists(dest):
            shutil.copyfile(dest, dest + ".bak")
        with open(dest + ".restore", "wb") as f:
            f.write(z.read(arc))
        os.replace(dest + ".restore", dest)
        restored.append(rel)
    code_dir = os.path.join(HERE, "restored", time.strftime("%Y%m%d-%H%M%S"))
    code = [a for a in manifest["files"] if a.startswith("code/")]
    if code:
        os.makedirs(code_dir, exist_ok=True)
        for arc in code:
            with open(os.path.join(code_dir, arc[len("code/"):]), "wb") as f:
                f.write(z.read(arc))
    when = time.strftime("%d %b %Y %H:%M", time.localtime(manifest.get("created", 0)))
    return (f"Restored from the bundle of {when}: {len(restored)} memory files put back"
            + (f" ({', '.join(restored[:5])}{'...' if len(restored) > 5 else ''})" if restored else "")
            + (f", {len(kept)} already present and kept" if kept else "")
            + (f". Code copy extracted to {code_dir} for review." if code else "."))


def status(configured=""):
    """Where copies are and how fresh they are."""
    lines = []
    latest = latest_cloud(configured)
    if latest:
        age = (time.time() - os.path.getmtime(latest)) / 3600
        lines.append(f"Cloud: {os.path.dirname(latest)} (latest {age:.1f} h ago)")
    else:
        lines.append("Cloud: no copy yet" + ("" if cloud_candidates() else " (no cloud folder detected)"))
    return lines
