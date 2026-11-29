"""Memory backup to GitHub: the ENCRYPTED journal only, on its own branch.

- Each backup is a commit on branch `memory-backup` of this repository's `origin`, holding a
  single file, journal.enc. The code branch (main) and the working folder are never touched.
- Safety gate: before every push, the repository's visibility is checked. If the repo is
  public, the backup is refused, even though the file is encrypted.
- Restore: on a new PC (no local journal), the latest backup is fetched at login.
- Uses the git credentials already on this PC; nothing else is needed.
"""

import os
import re
import subprocess
import time
import urllib.error
import urllib.request

import journal

REPO_DIR = os.path.dirname(os.path.abspath(__file__))
BRANCH = "memory-backup"
NAME = "journal.enc"


def _git(*args, data=None, text=True, timeout=90):
    env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    return subprocess.run(["git", "-C", REPO_DIR, *args], input=data, capture_output=True, text=text,
                          timeout=timeout, env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


def repo_slug():
    r = _git("remote", "get-url", "origin")
    m = re.search(r"github\.com[:/]([^/]+)/([^/.\s]+)", r.stdout or "")
    return f"{m.group(1)}/{m.group(2)}" if m else None


def visibility():
    """'public', 'private' or 'unknown', judged by whether the repo page loads without a login."""
    slug = repo_slug()
    if not slug:
        return "unknown"
    try:
        req = urllib.request.Request(f"https://github.com/{slug}", method="HEAD",
                                     headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(req, timeout=10) as r:
            return "public" if r.status == 200 else "unknown"
    except urllib.error.HTTPError as e:
        return "private" if e.code == 404 else "unknown"
    except Exception:
        return "unknown"


def backup():
    """Commit the current encrypted journal to the backup branch and push it. Returns a report."""
    path = journal.FILE
    if not os.path.exists(path):
        return "No memory to back up yet."
    slug = repo_slug()
    if not slug:
        return "Backup unavailable: this folder has no GitHub remote."
    vis = visibility()
    if vis == "public":
        return (f"Backup refused: github.com/{slug} is PUBLIC. Make the repository private "
                f"(Settings, General, Danger Zone, Change visibility), then say 'backup memory'.")
    if vis == "unknown":
        return "Backup postponed: could not confirm the repository is private (offline?)."

    blob = _git("hash-object", "-w", path).stdout.strip()
    # bytes, not text: on Windows text mode would turn "\n" into "\r\n" and corrupt the file name
    tree = _git("mktree", data=f"100644 blob {blob}\t{NAME}\n".encode(), text=False).stdout.decode().strip()
    parent = _git("rev-parse", "--verify", "-q", f"refs/heads/{BRANCH}").stdout.strip()
    if parent and _git("rev-parse", f"{parent}^{{tree}}").stdout.strip() == tree:
        pushed = _git("push", "-q", "origin", BRANCH)
        return "Memory backup already current." if pushed.returncode == 0 else \
            f"Backup push failed: {pushed.stderr.strip()[:160]}"
    stamp = time.strftime("%Y-%m-%d %H:%M")
    args = ["commit-tree", tree, "-m", f"Encrypted memory backup {stamp}"]
    if parent:
        args[2:2] = ["-p", parent]
    commit = _git(*args).stdout.strip()
    if not commit:
        return "Backup failed: could not create the commit."
    _git("update-ref", f"refs/heads/{BRANCH}", commit)
    pushed = _git("push", "-q", "origin", BRANCH)
    if pushed.returncode != 0:
        return f"Backup saved locally but the push failed: {pushed.stderr.strip()[:160]}"
    return f"Memory backed up to GitHub ({slug}, branch {BRANCH}) at {stamp}."


def restore(force=False):
    """Fetch the latest backup into the journal file. Without force, only when no local journal exists."""
    path = journal.FILE
    if os.path.exists(path) and not force:
        return "Local memory exists; nothing restored."
    if not repo_slug():
        return "Restore unavailable: no GitHub remote."
    fetched = _git("fetch", "-q", "origin", f"{BRANCH}:refs/remotes/origin/{BRANCH}")
    if fetched.returncode != 0:
        return "No memory backup found on GitHub."
    data = _git("show", f"origin/{BRANCH}:{NAME}", text=False)
    if data.returncode != 0 or not data.stdout:
        return "No memory backup found on GitHub."
    tmp = path + ".restore"
    with open(tmp, "wb") as f:
        f.write(data.stdout)
    os.replace(tmp, path)
    return "Memory restored from GitHub backup."
