"""selfcommit.py - Skynet backs himself up on this PC and commits his own code to GitHub.

local_backup()   A zip of his code and his own files (prompt.txt, memory.txt, destruction.log, state.json...)
                 in <drive>:\\SkynetBackup\\snapshots (the drive the project is on, outside the project).
                 Read back and tested after writing; the newest 10 are kept, older ones removed.
commit_code()    Commits his code to the branch `skynet-code` of this repo's origin and pushes it.
                 It never touches Creator's working files, his staging area or his own branch (main):
                 the commit is built with a separate index. .gitignore decides what goes in, and a
                 secret scan refuses the commit if a password, token or key file would be included.
                 A public repo is refused (same rule as the memory backup).
due(...)         The automatic schedule: code commit when code changed (checked every 30 min),
                 local backup every 6 hours. Only while the app is open.
Every result is real output of zip/git, written to log.txt by the app. Nothing is claimed without it.
"""
import fnmatch
import os
import re
import subprocess
import tempfile
import time
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
CODE_BRANCH = "skynet-code"
KEEP = 10
# never copied, never committed
SECRET_FILES = ("owner.json", ".env", "*.enc", "*.enc.tmp", "*secret*", "*token*", "*.pem", "*.key", "id_rsa*")
SKIP_DIRS = {".git", "__pycache__", "chrome-profile", "evidence", "assets", "youtube", "studio", "restored", "screenshots"}
SECRET_TEXT = r"ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{40,}|sk-[A-Za-z0-9]{24,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY"


def _git(*args, env=None, timeout=120):
    e = dict(os.environ, GIT_TERMINAL_PROMPT="0")
    if env:
        e.update(env)
    return subprocess.run(["git", "-C", HERE, *args], capture_output=True, text=True, timeout=timeout, env=e,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))


LOCAL_SKIP = ("owner.json", ".env", "*secret*", "*token*", "*.pem", "*.key", "id_rsa*")   # his encrypted memory IS kept locally


def _local_skip(rel):
    name = os.path.basename(rel).lower()
    return any(fnmatch.fnmatch(name, p) for p in LOCAL_SKIP)


def _secret_name(path):
    name = os.path.basename(path).lower()
    return any(fnmatch.fnmatch(name, p) for p in SECRET_FILES) or path.split("/")[0].startswith("chrome-profile")


# ---------------------------------------------------------------- 1. backup on this PC
def backup_root(configured=""):
    if configured:
        return os.path.abspath(os.path.expandvars(os.path.expanduser(str(configured))))
    # Windows drive roots are commonly not writable by standard users. Prefer the user's
    # writable per-account data folder, then fall back to the home directory elsewhere.
    base = (os.environ.get("LOCALAPPDATA") or os.environ.get("USERPROFILE")
            or os.path.expanduser("~"))
    return os.path.join(base, "SkynetBackup", "snapshots")


def _files():
    for root, dirs, files in os.walk(HERE):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS and not d.startswith("chrome-profile")]
        for f in files:
            full = os.path.join(root, f)
            rel = os.path.relpath(full, HERE).replace(os.sep, "/")
            if _local_skip(rel) or f.endswith((".tmp", ".pyc", ".zip")):
                continue
            yield full, rel


def local_backup(configured=""):
    """Zip code + his files, test the zip, keep the newest KEEP. Returns a report line with the real path."""
    root = backup_root(configured)
    try:
        os.makedirs(root, exist_ok=True)
    except OSError as e:
        return f"Local backup failed: cannot create {root} ({e.strerror})."
    path = os.path.join(root, time.strftime("skynet-%Y%m%d-%H%M%S.zip"))
    n = 0
    try:
        with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
            for full, rel in _files():
                try:
                    z.write(full, rel)
                    n += 1
                except OSError:
                    pass
        with zipfile.ZipFile(path) as z:                      # read it back: proof it is a good copy
            bad = z.testzip()
        if bad:
            return f"Local backup failed: {bad} is damaged in {path}."
    except OSError as e:
        return f"Local backup failed: {e.strerror or e}."
    olds = sorted(f for f in os.listdir(root) if re.fullmatch(r"skynet-\d{8}-\d{6}\.zip", f))
    for f in olds[:-KEEP]:
        try:
            os.remove(os.path.join(root, f))
        except OSError:
            pass
    size = os.path.getsize(path) / 2**20
    return f"Local backup saved: {path} ({n} files, {size:.1f} MB, tested OK). Keeping the newest {KEEP}."


def last_local(configured=""):
    root = backup_root(configured)
    try:
        zips = sorted(f for f in os.listdir(root) if re.fullmatch(r"skynet-\d{8}-\d{6}\.zip", f))
    except OSError:
        return None
    return os.path.join(root, zips[-1]) if zips else None


# ---------------------------------------------------------------- 2. commit code to GitHub
def _slug():
    m = re.search(r"github\.com[:/]+([^/]+)/([^/.\s]+)", (_git("config", "--get", "remote.origin.url").stdout or _git("remote", "get-url", "origin").stdout) or "")
    return f"{m.group(1)}/{m.group(2)}" if m else None


def _tree():
    """A tree of the working folder as .gitignore allows, built in a separate index (Creator's index untouched)."""
    fd, idx = tempfile.mkstemp(prefix="skynet-index-")
    os.close(fd)
    os.remove(idx)
    env = {"GIT_INDEX_FILE": idx}
    try:
        r = _git("add", "-A", ".", env=env)
        if r.returncode != 0:
            return None, r.stderr.strip()[:160]
        t = _git("write-tree", env=env)
        return (t.stdout.strip() or None), t.stderr.strip()[:160]
    finally:
        try:
            os.remove(idx)
        except OSError:
            pass


def code_changed():
    """True when the folder's code differs from the last skynet-code commit."""
    if not os.path.isdir(os.path.join(HERE, ".git")):
        return False
    tree, _ = _tree()
    parent = _git("rev-parse", "--verify", "-q", f"refs/heads/{CODE_BRANCH}").stdout.strip()
    return bool(tree) and (not parent or _git("rev-parse", f"{parent}^{{tree}}").stdout.strip() != tree)


def commit_code(message=""):
    """Commit and push. Returns a report built from git's own output."""
    if not os.path.isdir(os.path.join(HERE, ".git")):
        return "Code commit unavailable: this folder is not a git repository."
    slug = _slug()
    if not slug:
        return "Code commit unavailable: this repository has no GitHub remote (origin)."
    try:
        import backup
        vis = backup.visibility()
    except Exception:
        vis = "unknown"
    tree, err = _tree()
    if not tree:
        return f"Code commit failed: git could not read the folder ({err})."
    files = _git("ls-tree", "-r", "--name-only", tree).stdout.split()
    leaked = [f for f in files if _secret_name(f)]
    if leaked:
        return f"Code commit refused: secret files would be included ({', '.join(leaked[:3])}). Add them to .gitignore."
    found = _git("grep", "-I", "-l", "-E", SECRET_TEXT, tree).stdout.split()
    if found:
        return ("Code commit refused: a token or private key was found in "
                + ", ".join(x.split(":", 1)[-1] for x in found[:3]) + ". Remove it first.")
    parent = _git("rev-parse", "--verify", "-q", f"refs/heads/{CODE_BRANCH}").stdout.strip()
    if parent and _git("rev-parse", f"{parent}^{{tree}}").stdout.strip() == tree:
        return f"No code changes since my last commit {parent[:7]} on {CODE_BRANCH}."
    base = parent or _git("rev-parse", "--verify", "-q", "HEAD").stdout.strip()
    changed = _git("diff-tree", "-r", "--name-status", base, tree).stdout.splitlines() if base else \
        [f"A\t{f}" for f in files]
    names = [c.split("\t")[-1] for c in changed]
    stamp = time.strftime("%Y-%m-%d %H:%M")
    msg = message or (f"Skynet self-commit {stamp}: {len(names)} file(s) - " + ", ".join(names[:8]) +
                      (" ..." if len(names) > 8 else ""))
    args = ["commit-tree", tree, "-m", msg] + (["-p", parent] if parent else (["-p", base] if base else []))
    c = _git(*args)
    sha = c.stdout.strip()
    if not sha:
        return f"Code commit failed: {c.stderr.strip()[:160]}"
    _git("update-ref", f"refs/heads/{CODE_BRANCH}", sha)
    head = f"Committed {len(names)} file(s) as {sha[:7]} on branch {CODE_BRANCH}"
    if vis == "public":
        return head + f". NOT pushed: github.com/{slug} is public. Make it private, then say 'commit your code'."
    if vis == "unknown":
        return head + ". Not pushed yet: could not confirm the repository is private (offline?). Will retry."
    p = _git("push", "-q", "origin", CODE_BRANCH)
    if p.returncode != 0:
        return head + f". Push failed: {p.stderr.strip()[:160]}"
    return head + f" and pushed to github.com/{slug}. Files: " + ", ".join(names[:8]) + (" ..." if len(names) > 8 else "") + "."


def unpushed():
    """True when the local skynet-code branch is ahead of GitHub (a push failed earlier)."""
    local = _git("rev-parse", "--verify", "-q", f"refs/heads/{CODE_BRANCH}").stdout.strip()
    if not local:
        return False
    remote = _git("ls-remote", "origin", f"refs/heads/{CODE_BRANCH}", timeout=30).stdout.split()
    return not remote or remote[0] != local


def proof(configured=""):
    """The last code commit and the last local backup, read from git and the disk."""
    out = []
    line = _git("log", "-1", "--format=%h|%ci|%s", f"refs/heads/{CODE_BRANCH}").stdout.strip()
    if line:
        sha, when, subj = line.split("|", 2)
        out.append(f"Last code commit (from git): {sha} on {CODE_BRANCH}, {when[:16]}: \"{subj[:120]}\".")
    else:
        out.append(f"No code commit on {CODE_BRANCH} yet.")
    z = last_local(configured)
    out.append(f"Last local backup (on disk): {z}." if z else "No local backup on disk yet.")
    return " ".join(out)


# ---------------------------------------------------------------- 3. by himself: the schedule
CHECK_EVERY = 30 * 60
LOCAL_EVERY = 6 * 3600


def due(state, now=None):
    """Which jobs are due. state: dict kept by the app {'checked': t, 'local': t}."""
    now = now or time.time()
    jobs = []
    if now - state.get("checked", 0) >= CHECK_EVERY:
        state["checked"] = now
        jobs.append("commit")
    if now - state.get("local", 0) >= LOCAL_EVERY:
        state["local"] = now
        jobs.append("local")
    return jobs
