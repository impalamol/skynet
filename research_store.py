"""Persistent research records for SKYNET: runs, sources, claims and evidence, with provenance.

Storage is a local SQLite database (agent_workspace/research.sqlite3). It keeps four kinds of
material apart so they are never confused with each other:

  sources        what a web page said (URL, title, publication date, retrieval time, excerpt)
  claims         individual factual statements extracted from sources, each with an evidence status
  claim_evidence which source asserted / supported / contradicted which claim, and in which run
  notes          generated material: run conclusions and hypotheses (kind='conclusion'|'hypothesis')

Nothing here trains a model. Saving records makes them searchable later; it does not change weights.
"""
from __future__ import annotations

import contextlib
import hashlib
import os
import re
import sqlite3
import threading
import time
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
DB_PATH = HERE / "agent_workspace" / "research.sqlite3"
MAX_RUNS_KEPT = 300
EXCERPT_CHARS = 700
_LOCK = threading.RLock()
_CHECKED: set[str] = set()
_RECOVERY_NOTES: list[str] = []

STAGES = ("discovered", "retrieved", "indexed", "checked", "rejected", "retrieval_failed")
STATUSES = ("UNVERIFIED", "PARTIALLY_CORROBORATED", "CORROBORATED", "CONTRADICTED", "RETRIEVAL_FAILED")

_TRACKING = re.compile(r"^(?:utm_[a-z]+|fbclid|gclid|mc_cid|mc_eid|ref|ref_src|igshid)$", re.I)
_SECRET_PARAM = re.compile(r"(?:token|key|secret|sig|signature|password|passwd|auth|session|code)", re.I)
_SECRET_TEXT = re.compile(
    r"(?:sk-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|xox[abpr]-[A-Za-z0-9-]{10,}|AKIA[0-9A-Z]{16}|"
    r"AIza[0-9A-Za-z_-]{30,}|(?i:bearer)\s+[A-Za-z0-9._~+/-]{16,}=*|"
    r"(?i:(?:api[_-]?key|token|secret|password|passwd)\s*[=:]\s*)[^\s&\"']{4,})")

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, question TEXT NOT NULL, question_key TEXT NOT NULL,
    started_at REAL NOT NULL, finished_at REAL, status TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '', report TEXT NOT NULL DEFAULT '', error TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS runs_qkey ON runs(question_key, started_at);
CREATE TABLE IF NOT EXISTS sources (
    id INTEGER PRIMARY KEY, url TEXT UNIQUE NOT NULL, domain TEXT NOT NULL, title TEXT NOT NULL DEFAULT '',
    published TEXT NOT NULL DEFAULT '', first_seen REAL NOT NULL, retrieved_at REAL,
    content_sha TEXT NOT NULL DEFAULT '', excerpt TEXT NOT NULL DEFAULT '', injection_removed INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS run_sources (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    stage TEXT NOT NULL, detail TEXT NOT NULL DEFAULT '', ordinal INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (run_id, source_id)
);
CREATE TABLE IF NOT EXISTS claims (
    id INTEGER PRIMARY KEY, claim_key TEXT UNIQUE NOT NULL, text TEXT NOT NULL,
    status TEXT NOT NULL, rationale TEXT NOT NULL DEFAULT '', first_seen REAL NOT NULL, checked_at REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS claim_evidence (
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    relation TEXT NOT NULL, excerpt TEXT NOT NULL, independence_group TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (claim_id, source_id, run_id, relation)
);
CREATE TABLE IF NOT EXISTS run_claims (
    run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    claim_id INTEGER NOT NULL REFERENCES claims(id) ON DELETE CASCADE,
    status TEXT NOT NULL, rationale TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (run_id, claim_id)
);
CREATE TABLE IF NOT EXISTS notes (
    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL CHECK (kind IN ('conclusion','hypothesis')), text TEXT NOT NULL, created_at REAL NOT NULL
);
"""


# ----------------------------------------------------------------------------- helpers
def redact(text: str) -> str:
    """Remove things that look like credentials before anything is stored or shown."""
    return _SECRET_TEXT.sub("[REDACTED]", str(text or ""))


def canonical_url(url: str) -> str:
    """Stable form for deduplication: lower-case host, no fragment, no tracking or secret-looking params."""
    p = urllib.parse.urlsplit(str(url or "").strip())
    if p.scheme.lower() not in ("http", "https") or not p.hostname:
        raise ValueError("Only absolute http(s) URLs can be stored.")
    query = [(k, v) for k, v in urllib.parse.parse_qsl(p.query, keep_blank_values=True)
             if not _TRACKING.match(k) and not _SECRET_PARAM.search(k)]
    netloc = p.hostname.lower() + (f":{p.port}" if p.port and p.port not in (80, 443) else "")
    path = p.path or "/"
    if len(path) > 1:
        path = path.rstrip("/")
    return urllib.parse.urlunsplit((p.scheme.lower(), netloc, path, urllib.parse.urlencode(query), ""))[:2048]


def question_key(question: str) -> str:
    words = sorted(set(re.findall(r"[^\W_]{3,}", (question or "").casefold())))
    return hashlib.sha1(" ".join(words).encode("utf-8")).hexdigest()[:16]


def _now() -> float:
    return time.time()


def fmt_time(ts) -> str:
    return time.strftime("%Y-%m-%d %H:%M", time.localtime(ts)) if ts else "—"


# ----------------------------------------------------------------------------- connection & recovery
def _quarantine(path: Path, reason: str) -> None:
    stamp = time.strftime("%Y%m%d-%H%M%S")
    for suffix in ("", "-wal", "-shm"):
        part = Path(str(path) + suffix)
        if part.exists():
            try:
                os.replace(part, Path(f"{path}.corrupt-{stamp}{suffix}"))
            except OSError:
                pass
    _RECOVERY_NOTES.append(f"{fmt_time(_now())}: research database was unreadable ({reason}); "
                           f"moved aside as {path.name}.corrupt-{stamp} and a fresh one was created.")


def connect() -> sqlite3.Connection:
    """Open the database, creating it if needed. A corrupt file is quarantined (never deleted)."""
    path = Path(DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)
    key = str(path)
    for attempt in (1, 2):
        try:
            con = sqlite3.connect(key, timeout=10)
            con.row_factory = sqlite3.Row
            con.execute("PRAGMA busy_timeout=10000")
            if key not in _CHECKED:
                row = con.execute("PRAGMA quick_check").fetchone()
                if not row or row[0] != "ok":
                    raise sqlite3.DatabaseError(f"quick_check: {row[0] if row else 'no result'}")
            con.execute("PRAGMA journal_mode=WAL")
            con.execute("PRAGMA foreign_keys=ON")
            con.executescript(SCHEMA)
            _migrate(con)
            _CHECKED.add(key)
            return con
        except sqlite3.DatabaseError as exc:
            try:
                con.close()
            except Exception:
                pass
            if attempt == 2:
                raise
            _quarantine(path, type(exc).__name__)
    raise RuntimeError("unreachable")


def _migrate(con) -> None:
    """Add columns introduced after the first release. ALTER TABLE ADD COLUMN keeps existing rows unchanged."""
    added = [("claims", "kind"), ("claim_evidence", "span"), ("sources", "modified"), ("sources", "date_note")]
    for table, column in added:
        cols = {r[1] for r in con.execute(f"PRAGMA table_info({table})")}
        if column not in cols:
            con.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")


@contextlib.contextmanager
def db():
    """Transaction that always closes its connection (Windows keeps files locked otherwise)."""
    con = connect()
    try:
        with con:
            yield con
    finally:
        con.close()


def recovery_notes() -> list[str]:
    return list(_RECOVERY_NOTES)


# ----------------------------------------------------------------------------- runs
def start_run(run_id: str, question: str) -> None:
    with _LOCK, db() as con:
        con.execute("INSERT INTO runs(id,question,question_key,started_at,status) VALUES(?,?,?,?,?)",
                    (run_id, question, question_key(question), _now(), "running"))


def finish_run(run_id: str, status: str, summary: str, report: str = "", error: str = "") -> None:
    with _LOCK, db() as con:
        con.execute("UPDATE runs SET finished_at=?, status=?, summary=?, report=?, error=? WHERE id=?",
                    (_now(), status, redact(summary)[:2000], redact(report)[:200_000], redact(error)[:1000], run_id))
    prune()


def mark_interrupted(active_ids=()) -> int:
    """Runs left 'running' by a crash or restart are labelled 'interrupted', never silently dropped."""
    active = set(active_ids or ())
    with _LOCK, db() as con:
        rows = con.execute("SELECT id FROM runs WHERE status='running'").fetchall()
        stale = [r["id"] for r in rows if r["id"] not in active]
        for rid in stale:
            con.execute("UPDATE runs SET status='interrupted', finished_at=?, "
                        "summary=CASE WHEN summary='' THEN 'Run did not finish (application closed or crashed).' "
                        "ELSE summary END WHERE id=?", (_now(), rid))
    return len(stale)


def get_run(run_id: str) -> dict | None:
    with db() as con:
        row = con.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
    return dict(row) if row else None


def recent_runs(limit: int = 15) -> list[dict]:
    with db() as con:
        rows = con.execute("SELECT id,question,started_at,finished_at,status,summary FROM runs "
                           "ORDER BY started_at DESC LIMIT ?", (max(1, min(200, limit)),)).fetchall()
    return [dict(r) for r in rows]


def previous_run_for(question: str, exclude: str = "") -> dict | None:
    with db() as con:
        row = con.execute("SELECT id,started_at,status FROM runs WHERE question_key=? AND id<>? "
                          "AND status='completed' ORDER BY started_at DESC LIMIT 1",
                          (question_key(question), exclude)).fetchone()
    return dict(row) if row else None


def counts() -> dict:
    with db() as con:
        out = {
            "runs": con.execute("SELECT COUNT(*) FROM runs").fetchone()[0],
            "sources": con.execute("SELECT COUNT(*) FROM sources").fetchone()[0],
            "retrieved": con.execute("SELECT COUNT(*) FROM sources WHERE retrieved_at IS NOT NULL").fetchone()[0],
            "claims": con.execute("SELECT COUNT(*) FROM claims").fetchone()[0],
            "interrupted": con.execute("SELECT COUNT(*) FROM runs WHERE status='interrupted'").fetchone()[0],
        }
        for status in STATUSES:
            out[status] = con.execute("SELECT COUNT(*) FROM claims WHERE status=?", (status,)).fetchone()[0]
    return out


# ----------------------------------------------------------------------------- sources
def upsert_source(url: str, title: str = "", domain: str = "") -> int:
    url = canonical_url(url)
    domain = domain or (urllib.parse.urlsplit(url).hostname or "")
    with _LOCK, db() as con:
        row = con.execute("SELECT id FROM sources WHERE url=?", (url,)).fetchone()
        if row:
            if title:
                con.execute("UPDATE sources SET title=? WHERE id=? AND title=''", (redact(title)[:300], row["id"]))
            return int(row["id"])
        cur = con.execute("INSERT INTO sources(url,domain,title,first_seen) VALUES(?,?,?,?)",
                          (url, domain, redact(title)[:300], _now()))
        return int(cur.lastrowid)


def record_retrieval(source_id: int, title: str, published: str, text: str, injection_removed: bool,
                     modified: str = "", date_note: str = "") -> None:
    sha = hashlib.sha256((text or "").encode("utf-8", "replace")).hexdigest()
    excerpt = re.sub(r"\s+", " ", text or "")[:EXCERPT_CHARS]
    with _LOCK, db() as con:
        con.execute("UPDATE sources SET title=CASE WHEN ?<>'' THEN ? ELSE title END, published=?, retrieved_at=?, "
                    "content_sha=?, excerpt=?, injection_removed=?, modified=?, date_note=? WHERE id=?",
                    (title, redact(title)[:300], published[:40], _now(), sha, redact(excerpt),
                     int(bool(injection_removed)), modified[:40], date_note[:40], source_id))


def set_stage(run_id: str, source_id: int, stage: str, detail: str = "", ordinal: int = 0) -> None:
    if stage not in STAGES:
        raise ValueError(f"unknown stage {stage}")
    with _LOCK, db() as con:
        con.execute("INSERT INTO run_sources(run_id,source_id,stage,detail,ordinal) VALUES(?,?,?,?,?) "
                    "ON CONFLICT(run_id,source_id) DO UPDATE SET stage=excluded.stage, "
                    "detail=CASE WHEN excluded.detail<>'' THEN excluded.detail ELSE run_sources.detail END",
                    (run_id, source_id, stage, redact(detail)[:300], ordinal))


def run_sources(run_id: str) -> list[dict]:
    with db() as con:
        rows = con.execute("SELECT s.*, rs.stage, rs.detail, rs.ordinal FROM run_sources rs "
                           "JOIN sources s ON s.id=rs.source_id WHERE rs.run_id=? ORDER BY rs.ordinal, s.id",
                           (run_id,)).fetchall()
    return [dict(r) for r in rows]


# ----------------------------------------------------------------------------- claims & evidence
def save_claim(run_id: str, claim_key: str, text: str, status: str, rationale: str,
               evidence: list[dict], kind: str = "") -> int:
    """evidence items: {source_id, relation, excerpt, group, span?}. Re-checking a claim updates its status."""
    if status not in STATUSES:
        raise ValueError(f"unknown status {status}")
    now = _now()
    with _LOCK, db() as con:
        row = con.execute("SELECT id FROM claims WHERE claim_key=?", (claim_key,)).fetchone()
        if row:
            cid = int(row["id"])
            con.execute("UPDATE claims SET status=?, rationale=?, checked_at=?, "
                        "kind=CASE WHEN ?<>'' THEN ? ELSE kind END WHERE id=?",
                        (status, rationale[:1000], now, kind, kind, cid))
        else:
            cid = int(con.execute("INSERT INTO claims(claim_key,text,status,rationale,first_seen,checked_at,kind) "
                                  "VALUES(?,?,?,?,?,?,?)",
                                  (claim_key, redact(text)[:600], status, rationale[:1000], now, now, kind)).lastrowid)
        con.execute("INSERT OR REPLACE INTO run_claims(run_id,claim_id,status,rationale) VALUES(?,?,?,?)",
                    (run_id, cid, status, rationale[:1000]))
        for ev in evidence:
            con.execute("INSERT OR REPLACE INTO claim_evidence(claim_id,source_id,run_id,relation,excerpt,"
                        "independence_group,span) VALUES(?,?,?,?,?,?,?)",
                        (cid, int(ev["source_id"]), run_id, ev["relation"], redact(ev.get("excerpt", ""))[:500],
                         str(ev.get("group", ""))[:80], str(ev.get("span", ""))[:40]))
    return cid


def run_claims(run_id: str) -> list[dict]:
    with db() as con:
        rows = con.execute("SELECT c.id, c.text, c.kind, rc.status, rc.rationale FROM run_claims rc "
                           "JOIN claims c ON c.id=rc.claim_id WHERE rc.run_id=? ORDER BY c.id", (run_id,)).fetchall()
        out = []
        for r in rows:
            ev = con.execute("SELECT ce.relation, ce.excerpt, ce.independence_group, ce.span, s.url, s.title "
                             "FROM claim_evidence ce JOIN sources s ON s.id=ce.source_id "
                             "WHERE ce.claim_id=? AND ce.run_id=?", (r["id"], run_id)).fetchall()
            out.append({**dict(r), "evidence": [dict(e) for e in ev]})
    return out


def stale_claims(max_age_days: float = 30, limit: int = 20) -> list[dict]:
    cutoff = _now() - max_age_days * 86400
    with db() as con:
        rows = con.execute("SELECT c.id, c.text, c.status, c.checked_at, "
                           "(SELECT r.question FROM run_claims rc JOIN runs r ON r.id=rc.run_id "
                           " WHERE rc.claim_id=c.id ORDER BY r.started_at DESC LIMIT 1) AS question "
                           "FROM claims c WHERE c.checked_at < ? ORDER BY c.checked_at LIMIT ?",
                           (cutoff, limit)).fetchall()
    return [dict(r) for r in rows]


def add_note(run_id: str, kind: str, text: str) -> None:
    with _LOCK, db() as con:
        con.execute("INSERT INTO notes(run_id,kind,text,created_at) VALUES(?,?,?,?)",
                    (run_id, kind, redact(text)[:4000], _now()))


# ----------------------------------------------------------------------------- search, deletion, retention
def search(query: str, limit: int = 10) -> list[dict]:
    """Keyword search across past questions and claims, with links back to sources."""
    words = [w for w in re.findall(r"[^\W_]{3,}", (query or "").casefold())][:8]
    if not words:
        return []
    with db() as con:
        where = " AND ".join("LOWER(c.text) LIKE ?" for _ in words)
        claims = con.execute(f"SELECT c.id, c.text, c.status, c.checked_at FROM claims c WHERE {where} "
                             f"ORDER BY c.checked_at DESC LIMIT ?", [f"%{w}%" for w in words] + [limit]).fetchall()
        rwhere = " AND ".join("LOWER(question) LIKE ?" for _ in words)
        runs = con.execute(f"SELECT id, question, started_at, status FROM runs WHERE {rwhere} "
                           f"ORDER BY started_at DESC LIMIT ?", [f"%{w}%" for w in words] + [limit]).fetchall()
        out = [{"type": "run", **dict(r)} for r in runs]
        for c in claims:
            urls = [r[0] for r in con.execute("SELECT DISTINCT s.url FROM claim_evidence ce JOIN sources s "
                                              "ON s.id=ce.source_id WHERE ce.claim_id=? LIMIT 5", (c["id"],))]
            out.append({"type": "claim", **dict(c), "urls": urls})
    return out


def _collect_orphans(con) -> None:
    con.execute("DELETE FROM claims WHERE id NOT IN (SELECT claim_id FROM run_claims)")
    con.execute("DELETE FROM sources WHERE id NOT IN (SELECT source_id FROM run_sources) "
                "AND id NOT IN (SELECT source_id FROM claim_evidence)")


def delete_run(run_id: str) -> bool:
    """Delete one run and anything only it referenced (claims/sources shared with other runs are kept)."""
    with _LOCK, db() as con:
        cur = con.execute("DELETE FROM runs WHERE id=?", (run_id,))
        _collect_orphans(con)
    return cur.rowcount > 0


def purge_older_than(days: float) -> int:
    cutoff = _now() - float(days) * 86400
    with _LOCK, db() as con:
        cur = con.execute("DELETE FROM runs WHERE started_at < ? AND status<>'running'", (cutoff,))
        _collect_orphans(con)
    return cur.rowcount


def prune(max_runs: int | None = None) -> int:
    keep = int(max_runs or MAX_RUNS_KEPT)
    with _LOCK, db() as con:
        cur = con.execute("DELETE FROM runs WHERE status<>'running' AND id NOT IN "
                          "(SELECT id FROM runs ORDER BY started_at DESC LIMIT ?)", (keep,))
        if cur.rowcount:
            _collect_orphans(con)
    return cur.rowcount
