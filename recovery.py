"""Encrypted, verified automatic recovery snapshots for SKYNET.

Snapshots are local by default, require the unlocked journal key, and never upload anywhere.
They include source/configuration and bounded local state while excluding credentials, browser
profiles, model weights, virtual environments and large generated media. Restore is staged under
restored/; it never overwrites the running installation.
"""

import glob
import hashlib
import io
import json
import os
import shutil
import time
import zipfile
from pathlib import PurePosixPath

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = os.path.dirname(os.path.abspath(__file__))
MAGIC = b"SKYNET-AUTO-1"
AAD = b"skynet-automatic-recovery-v1"
KEEP = 12
MIN_INTERVAL = 30 * 60
MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_TOTAL_BYTES = 100 * 1024 * 1024

SKIP_DIRS = {
    ".git", "__pycache__", "chrome-profile", "screenshots", "evidence", "restored",
    "models", "node_modules", "venv", ".venv", "env", "generated_content", "youtube", "studio",
}
SKIP_EXT = {
    ".tmp", ".pyc", ".zip", ".skybak", ".mp4", ".mov", ".mkv", ".webm", ".avi",
    ".wav", ".mp3", ".flac", ".safetensors", ".gguf", ".onnx", ".pt", ".pth",
}
SKIP_NAMES = {
    "credentials.json", "client_secret.json", "id_rsa", "id_ed25519",
}


def backup_dir(destination=""):
    """Resolve the snapshot directory. Caller normally passes the sibling SkynetBackup folder."""
    if destination:
        return os.path.abspath(os.path.expandvars(os.path.expanduser(str(destination))))
    base = (os.environ.get("LOCALAPPDATA") or os.environ.get("USERPROFILE")
            or os.path.expanduser("~"))
    return os.path.join(base, "SkynetBackup", "snapshots", "automatic")


def _is_within(path, root):
    try:
        return os.path.commonpath([os.path.realpath(path), os.path.realpath(root)]) == os.path.realpath(root)
    except (ValueError, OSError):
        return False


def _secret_name(name):
    low = os.path.basename(name).lower()
    if low in SKIP_NAMES or low == ".env" or low.startswith(".env."):
        return True
    if any(part in low for part in ("secret", "token", "credential", "password")):
        return True
    return low.endswith((".pem", ".key")) or low.startswith(("id_rsa", "id_ed25519"))


def _collect_files(destination):
    """Collect stable, bounded files. Symlinks and secret-like names are never followed."""
    found, total = [], 0
    destination = os.path.realpath(destination)
    for base, dirs, files in os.walk(HERE, followlinks=False):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith("chrome-profile")
                   and not os.path.islink(os.path.join(base, d))
                   and not _is_within(os.path.join(base, d), destination)]
        # Keep notes/proposals, but not redundant per-file rollback copies.
        rel_base = os.path.relpath(base, HERE).replace(os.sep, "/")
        if rel_base == "agent_workspace":
            dirs[:] = [d for d in dirs if d != "backups"]
        for name in files:
            full = os.path.join(base, name)
            if os.path.islink(full) or _secret_name(name):
                continue
            ext = os.path.splitext(name)[1].lower()
            if ext in SKIP_EXT or name.endswith(("~", ".swp")):
                continue
            if _is_within(full, destination):
                continue
            try:
                st = os.stat(full, follow_symlinks=False)
            except OSError:
                continue
            if not os.path.isfile(full) or st.st_size > MAX_FILE_BYTES:
                continue
            rel = os.path.relpath(full, HERE).replace(os.sep, "/")
            if rel.startswith("../") or rel == "..":
                continue
            if total + st.st_size > MAX_TOTAL_BYTES:
                continue
            found.append((full, rel, st.st_size, st.st_mtime_ns))
            total += st.st_size
    return sorted(found, key=lambda item: item[1])


def _fingerprint(files):
    h = hashlib.sha256()
    for _, rel, size, mtime_ns in files:
        h.update(rel.encode("utf-8", "surrogatepass"))
        h.update(b"\0" + str(size).encode() + b":" + str(mtime_ns).encode() + b"\n")
    return h.hexdigest()


def _state_path(root):
    return os.path.join(root, ".skynet-auto-state.json")


def _load_state(root):
    try:
        with open(_state_path(root), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_state(root, state):
    path = _state_path(root)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _archive(files):
    raw = io.BytesIO()
    manifest = {"format": 1, "created": time.time(), "files": {}, "skipped_unstable": []}
    with zipfile.ZipFile(raw, "w", zipfile.ZIP_DEFLATED, compresslevel=3) as z:
        total = 0
        for full, rel, size, mtime_ns in files:
            try:
                with open(full, "rb") as f:
                    data = f.read(MAX_FILE_BYTES + 1)
                after = os.stat(full, follow_symlinks=False)
            except OSError:
                manifest["skipped_unstable"].append(rel)
                continue
            if len(data) > MAX_FILE_BYTES or len(data) != size or after.st_mtime_ns != mtime_ns:
                manifest["skipped_unstable"].append(rel)
                continue
            if total + len(data) > MAX_TOTAL_BYTES:
                manifest["skipped_unstable"].append(rel)
                continue
            z.writestr(rel, data)
            manifest["files"][rel] = hashlib.sha256(data).hexdigest()
            total += len(data)
        z.writestr(".skynet-manifest.json", json.dumps(manifest, separators=(",", ":")))
    return raw.getvalue(), manifest


def _verify_blob(blob, key):
    if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
        raise ValueError("the unlocked 32-byte journal key is required")
    if not blob.startswith(MAGIC) or len(blob) <= len(MAGIC) + 12:
        raise ValueError("not a valid SKYNET automatic backup")
    nonce = blob[len(MAGIC):len(MAGIC) + 12]
    raw = AESGCM(bytes(key)).decrypt(nonce, blob[len(MAGIC) + 12:], AAD)
    with zipfile.ZipFile(io.BytesIO(raw), "r") as z:
        bad = z.testzip()
        if bad:
            raise ValueError(f"damaged archive member: {bad}")
        manifest = json.loads(z.read(".skynet-manifest.json"))
        checked = 0
        for rel, digest in manifest.get("files", {}).items():
            _safe_rel(rel)
            data = z.read(rel)
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"integrity mismatch: {rel}")
            checked += 1
    return manifest, checked


def _safe_rel(rel):
    path = PurePosixPath(str(rel))
    if path.is_absolute() or not path.parts or any(part in ("", ".", "..") for part in path.parts):
        raise ValueError("unsafe archive path")
    if "\\" in str(rel) or ":" in str(rel):
        raise ValueError("unsafe archive path")
    return path


def snapshot(key, destination="", force=False, min_interval=MIN_INTERVAL):
    """Create a verified encrypted snapshot only when state changed (or force=True)."""
    if not isinstance(key, (bytes, bytearray)) or len(key) != 32:
        return "AUTO BACKUP SKIPPED: SKYNET must be unlocked before encrypted backups can run."
    root = backup_dir(destination)
    try:
        os.makedirs(root, exist_ok=True)
        files = _collect_files(root)
        if not files:
            return "AUTO BACKUP FAILED: no eligible project files were found."
        fp = _fingerprint(files)
        state = _load_state(root)
        if state.get("fingerprint") == fp:
            return "AUTO BACKUP CURRENT: no project changes since the last verified snapshot."
        last = float(state.get("created", 0) or 0)
        if not force and last and time.time() - last < max(0, int(min_interval)):
            remaining = max(0, int(min_interval - (time.time() - last)))
            return f"AUTO BACKUP DEFERRED: changes detected; retrying in approximately {remaining // 60} minutes."
        raw, manifest = _archive(files)
        if not manifest["files"]:
            return "AUTO BACKUP FAILED: no stable files could be read."
        nonce = os.urandom(12)
        blob = MAGIC + nonce + AESGCM(bytes(key)).encrypt(nonce, raw, AAD)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        path = os.path.join(root, f"skynet-auto-{stamp}.skybak")
        if os.path.exists(path):
            path = os.path.join(root, f"skynet-auto-{stamp}-{int(time.time() * 1000) % 1000:03d}.skybak")
        tmp = path + ".tmp"
        try:
            with open(tmp, "wb") as f:
                f.write(blob)
                f.flush()
                os.fsync(f.fileno())
            with open(tmp, "rb") as f:
                check_manifest, checked = _verify_blob(f.read(), key)
            if checked != len(manifest["files"]):
                raise ValueError("verification file count did not match")
            os.replace(tmp, path)
        except Exception:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise
        state = {"fingerprint": fp, "created": time.time(), "latest": os.path.basename(path),
                 "files": checked, "bytes": os.path.getsize(path)}
        _save_state(root, state)
        backups = sorted(glob.glob(os.path.join(root, "skynet-auto-*.skybak")))
        for old in backups[:-KEEP]:
            try:
                os.remove(old)
            except OSError:
                pass
        skipped = len(manifest.get("skipped_unstable", []))
        return (f"AUTO BACKUP VERIFIED: {checked} files, {os.path.getsize(path) / 1024:.0f} KB, "
                f"encrypted and integrity-checked at {path}. Keeping the newest {KEEP}." +
                (f" {skipped} changing files will be picked up in the next snapshot." if skipped else ""))
    except Exception as exc:
        return f"AUTO BACKUP FAILED: {type(exc).__name__}: {str(exc)[:180]}"


def latest(destination=""):
    root = backup_dir(destination)
    paths = glob.glob(os.path.join(root, "skynet-auto-*.skybak"))
    if not paths:
        return None
    # Filenames may share a second-level timestamp and receive collision suffixes.
    # Filesystem modification time is the authoritative creation order.
    try:
        return max(paths, key=lambda path: (os.path.getmtime(path), os.path.getsize(path), path))
    except OSError:
        return max(paths)


def status(destination=""):
    path = latest(destination)
    if not path:
        return "Automatic local backup: no verified snapshot yet."
    try:
        st = os.stat(path)
        age = max(0.0, time.time() - st.st_mtime) / 3600
        return f"Automatic local backup: {path} ({age:.1f} hours old, {st.st_size / 1024:.0f} KB)."
    except OSError:
        return "Automatic local backup: latest snapshot could not be inspected."


def stage_restore(key, destination=""):
    """Verify and extract the newest snapshot to restored/ for manual review; never overwrites live files."""
    path = latest(destination)
    if not path:
        return "No automatic local backup is available to restore."
    try:
        with open(path, "rb") as f:
            blob = f.read()
        manifest, count = _verify_blob(blob, key)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target = os.path.join(HERE, "restored", "automatic-" + stamp)
        os.makedirs(target, exist_ok=False)
        with zipfile.ZipFile(io.BytesIO(AESGCM(bytes(key)).decrypt(
                blob[len(MAGIC):len(MAGIC) + 12], blob[len(MAGIC) + 12:], AAD))) as z:
            for rel in manifest.get("files", {}):
                safe = _safe_rel(rel)
                out = os.path.realpath(os.path.join(target, *safe.parts))
                if not _is_within(out, target):
                    raise ValueError("unsafe restore path")
                os.makedirs(os.path.dirname(out), exist_ok=True)
                with open(out, "wb") as f:
                    f.write(z.read(rel))
        return f"RESTORE STAGED: {count} verified files extracted to {target}. Live files were not changed."
    except Exception as exc:
        return f"RESTORE FAILED: {type(exc).__name__}: {str(exc)[:180]}"
