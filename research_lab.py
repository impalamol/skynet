"""Bounded research lab for SKYNET: evidence-first public research with claim-level verification.

Pipeline (run_research):
  question -> web.search (existing guarded search) -> fetch pages through netguard (allowlist, private-network/SSRF
  block, F4 kill switch, web_log.txt) -> extract text + title + publication date -> netguard.clean (prompt-injection
  filter) -> index in knowledge_library -> extract individual claims -> check each claim against every other
  retrieved page -> follow-up searches for unverified claims -> assign evidence status -> persist -> report.

Limits are fixed constants below (results, pages, bytes, time budget, retries, per-host rate). A user-visible
cancel exists (cancel()). Downloaded content is data only: it is never executed and never followed as an
instruction. This module does not train model weights; saved records are searchable reference material.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.parse
from pathlib import Path

import research_store as store
import research_verify as verify

HERE = Path(__file__).resolve().parent
WORK = HERE / "agent_workspace"
STATE = WORK / "research_lab.json"
LOCK = threading.Lock()

# ---- resource bounds ---------------------------------------------------------------------------------------
MAX_TOPIC_CHARS = 160
MAX_RESULTS_PER_TOPIC = 6          # first search
MAX_PAGES_PER_TOPIC = 4            # pages fetched from the first search
MAX_FOLLOWUP_SEARCHES = 3          # corroboration searches for unverified claims
MAX_FOLLOWUP_PAGES = 2             # pages fetched per follow-up search
MAX_CLAIMS = 8
MAX_CLAIMS_PER_PAGE = 4
MAX_PAGE_BYTES = 2_000_000
MAX_PAGE_CHARS = 60_000
FETCH_TIMEOUT_S = 12
RUN_BUDGET_S = 150                 # whole run, wall clock
FETCH_RETRIES = 1                  # retry once on network errors; never on a policy block
PER_HOST_INTERVAL_S = 1.5          # minimum gap between two requests to the same host
OUTDATED_DAYS = 730
# Backwards-compatible names used elsewhere.
MAX_TOPICS_PER_RUN = 1
ROLES = ("researcher", "critic", "experimenter", "verifier")

_CANCEL = threading.Event()
_START_LOCK = threading.Lock()
_ACTIVE: dict[str, float] = {}
_LAST_HIT: dict[str, float] = {}


class Cancelled(Exception):
    pass


# ---- experiment / curriculum records (JSON, unchanged format) -----------------------------------------------
def _load() -> dict:
    try:
        value = json.loads(STATE.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {"runs": [], "experiments": [], "curriculum": []}
    except FileNotFoundError:
        return {"runs": [], "experiments": [], "curriculum": []}
    except (OSError, ValueError):
        # Keep the damaged file for inspection instead of overwriting it on the next save.
        try:
            os.replace(STATE, STATE.with_name(f"{STATE.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}"))
        except OSError:
            pass
        return {"runs": [], "experiments": [], "curriculum": []}


def _save(state: dict) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    tmp = STATE.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, STATE)


def record_experiment(title: str, hypothesis: str, method: str, result: str,
                      verified: bool = False, evidence: list[str] | None = None) -> str:
    """Persist an experiment record; callers must only set verified=True after an actual check."""
    title = str(title).strip()[:200]
    if not title:
        raise ValueError("Experiment title is required.")
    item = {
        "id": f"exp-{int(time.time() * 1000)}",
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "title": title,
        "hypothesis": str(hypothesis)[:1000],
        "method": str(method)[:2000],
        "result": store.redact(str(result))[:3000],
        "verified": bool(verified),
        "evidence": [str(x)[:500] for x in (evidence or [])[:10]],
    }
    with LOCK:
        state = _load()
        state.setdefault("experiments", []).append(item)
        state["experiments"] = state["experiments"][-500:]
        if not item["verified"]:
            state.setdefault("curriculum", []).append({
                "created_at": item["created_at"], "source_id": item["id"],
                "task": "Find independent evidence or a reproducible validator for: " + title,
                "status": "pending",
            })
            state["curriculum"] = state["curriculum"][-500:]
        _save(state)
    return item["id"]


# ---- status / control --------------------------------------------------------------------------------------
def is_busy() -> bool:
    return bool(_ACTIVE)


def cancel() -> str:
    if not _ACTIVE:
        return "No research run is in progress."
    _CANCEL.set()
    return "Cancel requested. The run stops at its next checkpoint (within one page fetch) and is saved as 'cancelled'."


def status() -> str:
    store.mark_interrupted(_ACTIVE)
    c = store.counts()
    state = _load()
    runs = store.recent_runs(1)
    last = runs[0] if runs else {}
    lines = [
        "SKYNET RESEARCH LAB — STATUS",
        f"Research runs recorded: {c['runs']}" + (f" ({c['interrupted']} interrupted)" if c["interrupted"] else ""),
        f"Currently running: {', '.join(_ACTIVE) if _ACTIVE else 'nothing'}",
        f"Sources discovered: {c['sources']}; retrieved successfully: {c['retrieved']}",
        f"Claims tracked: {c['claims']} — CORROBORATED {c['CORROBORATED']}, PARTIALLY_CORROBORATED "
        f"{c['PARTIALLY_CORROBORATED']}, UNVERIFIED {c['UNVERIFIED']}, CONTRADICTED {c['CONTRADICTED']}",
        f"Experiment records: {len(state.get('experiments', []))}; curriculum items: {len(state.get('curriculum', []))}",
        f"Last run: {store.fmt_time(last.get('finished_at') or last.get('started_at'))} [{last.get('status', 'never')}] "
        f"{last.get('summary', 'not run')}",
        f"Limits: {MAX_RESULTS_PER_TOPIC} results, {MAX_PAGES_PER_TOPIC}+{MAX_FOLLOWUP_SEARCHES}x{MAX_FOLLOWUP_PAGES} pages, "
        f"{MAX_PAGE_BYTES // 1_000_000} MB/page, {FETCH_TIMEOUT_S}s/request, {RUN_BUDGET_S}s/run, {FETCH_RETRIES} retry.",
        "Execution policy: fetched content is data only; downloaded code is never executed.",
        "Learning policy: persistent evidence/experiment records, not model-weight retraining.",
        "Self-modification policy: algorithm changes are proposals only; tests and explicit approval are required.",
        "Commands: research topic: <q> | research history | show research <id> | search research <words> | "
        "cancel research | revalidate research | research eval | delete research <id>",
    ]
    lines += [f"Recovery: {n}" for n in store.recovery_notes()]
    return "\n".join(lines)


# ---- fetching ----------------------------------------------------------------------------------------------
def _checkpoint(deadline: float) -> None:
    if _CANCEL.is_set():
        raise Cancelled("cancelled by user")
    if time.monotonic() > deadline:
        raise Cancelled(f"time budget of {RUN_BUDGET_S}s reached")


def _rate_limit(host: str, deadline: float) -> None:
    wait = _LAST_HIT.get(host, 0) + PER_HOST_INTERVAL_S - time.monotonic()
    while wait > 0:
        _checkpoint(deadline)
        time.sleep(min(wait, 0.25))
        wait = _LAST_HIT.get(host, 0) + PER_HOST_INTERVAL_S - time.monotonic()
    _LAST_HIT[host] = time.monotonic()


_MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"


def _iso(value: str) -> str:
    """Normalise a date string to YYYY-MM-DD when it can be parsed; '' otherwise (never guessed)."""
    import datetime as dt
    import re
    value = (value or "").strip()
    m = re.match(r"(\d{4}-\d{2}-\d{2})", value)
    if m:
        return m.group(1)
    for fmt in ("%d %B %Y", "%B %d, %Y", "%d %b %Y", "%b %d, %Y"):
        try:
            return dt.datetime.strptime(value, fmt).strftime("%Y-%m-%d")
        except ValueError:
            pass
    return ""


def _page_dates(html: str, url: str = "") -> dict:
    """{'published', 'modified', 'note'}. A page's creation date is never used as its last-updated date."""
    import re
    published = ""
    try:
        import trafilatura
        meta = trafilatura.extract_metadata(html)
        published = _iso(str(getattr(meta, "date", "") or ""))
    except Exception:
        pass
    if not published:
        m = (re.search(r"<meta[^>]+(?:property|name|itemprop)=[\"'](?:article:published_time|datePublished|pubdate|"
                       r"publish-date|date|dc\.date)[\"'][^>]*content=[\"']([^\"']{8,40})", html, re.I)
             or re.search(r"\"datePublished\"\s*:\s*\"([^\"]{8,40})\"", html)
             or re.search(r"<time[^>]+datetime=[\"']([^\"']{8,40})", html, re.I))
        published = _iso(m.group(1)) if m else ""
    m = (re.search(r"<meta[^>]+(?:property|name|itemprop)=[\"'](?:article:modified_time|og:updated_time|dateModified|"
                   r"last-modified)[\"'][^>]*content=[\"']([^\"']{8,40})", html, re.I)
         or re.search(r"\"dateModified\"\s*:\s*\"([^\"]{8,40})\"", html)
         or re.search(r"last edited on (\d{1,2} (?:" + _MONTHS + r") \d{4})", html))
    modified = _iso(m.group(1)) if m else ""
    is_wiki = "wiki" in (urllib.parse.urlsplit(url).hostname or "")
    note = "page creation date" if (published and is_wiki) else ""
    return {"published": published, "modified": modified, "note": note}


def _title(html: str) -> str:
    import html as htmllib
    import re
    m = re.search(r"<title[^>]*>(.*?)</title>", html[:200_000], re.I | re.S)
    return " ".join(htmllib.unescape(m.group(1)).split())[:240] if m else ""


def _fetch_page(url: str, deadline: float) -> dict:
    """Fetch through netguard and extract readable text. Raises on failure (caller records it)."""
    import netguard
    import knowledge_library
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    last_exc = None
    for attempt in range(FETCH_RETRIES + 1):
        _checkpoint(deadline)
        if netguard.is_cut():
            raise Cancelled("network kill switch (F4) is on")
        _rate_limit(host, deadline)
        try:
            timeout = max(2, min(FETCH_TIMEOUT_S, deadline - time.monotonic()))
            raw, final = netguard.fetch(url, "research lab", timeout=timeout, limit=MAX_PAGE_BYTES)
            break
        except netguard.Blocked:
            raise
        except Exception as exc:
            last_exc = exc
            if attempt < FETCH_RETRIES:
                time.sleep(1.5)
    else:
        raise last_exc  # type: ignore[misc]
    if raw[:5] == b"%PDF-":
        text, title = knowledge_library._pdf_text(raw)
        dates = {"published": "", "modified": "", "note": ""}
    else:
        if b"\x00" in raw[:4096]:
            raise ValueError("binary or unsupported content")
        html = raw.decode("utf-8", "replace")
        text = knowledge_library._html_text(html)
        title, dates = _title(html), _page_dates(html, url)
    text, injected = netguard.clean(text or "")
    text = text[:MAX_PAGE_CHARS]
    if len(text.strip()) < 200:
        raise ValueError("too little readable text")
    return {"final_url": final, "text": text, "title": title, "published": dates["published"],
            "modified": dates["modified"], "date_note": dates["note"], "injected": injected}


def _age_days(published: str) -> float | None:
    import datetime as dt
    try:
        d = dt.datetime.fromisoformat(published[:10])
        return (dt.datetime.now() - d).days
    except ValueError:
        return None


# ---- pipeline ----------------------------------------------------------------------------------------------
def run_research(topic: str) -> str:
    """Research one question end to end. Returns the report text (also saved persistently)."""
    topic = " ".join(str(topic or "").split())[:MAX_TOPIC_CHARS]
    if len(topic) < 3:
        raise ValueError("Give a research topic of at least 3 characters.")
    run_id = f"research-{int(time.time() * 1000)}"
    with _START_LOCK:                       # check-and-claim is atomic: two commands cannot both start
        if _ACTIVE:
            return f"A research run is already in progress ({', '.join(_ACTIVE)}). Say 'cancel research' to stop it."
        _CANCEL.clear()
        _ACTIVE[run_id] = time.time()
    import netguard

    store.mark_interrupted(_ACTIVE)
    store.start_run(run_id, topic)
    deadline = time.monotonic() + RUN_BUDGET_S
    pages: list[dict] = []
    seen: set[str] = set()
    ordinal = [0]
    failures: list[str] = []
    stop_reason = ""

    def visit(results: list[dict], max_pages: int) -> dict:
        got = 0
        stats = {"considered": len(results), "invalid": 0, "already_seen": 0, "new_urls": 0, "retrieved": 0,
                 "failed": 0, "duplicate_content": 0, "not_tried": 0, "off_topic": 0}
        for item in results:
            if got >= max_pages:
                stats["not_tried"] += 1
                continue
            try:
                url = store.canonical_url(str(item.get("url", "")))
            except ValueError:
                stats["invalid"] += 1
                continue
            if url in seen:
                stats["already_seen"] += 1
                continue
            seen.add(url)
            stats["new_urls"] += 1
            ordinal[0] += 1
            sid = store.upsert_source(url, str(item.get("title", "")), verify.registrable_domain(url))
            store.set_stage(run_id, sid, "discovered", "search result", ordinal[0])
            try:
                page = _fetch_page(url, deadline)
            except Cancelled:
                raise
            except Exception as exc:
                reason = store.redact(f"{type(exc).__name__}: {str(exc)[:160]}")
                store.set_stage(run_id, sid, "retrieval_failed", reason)
                failures.append(f"{url} — {reason}")
                stats["failed"] += 1
                continue
            store.record_retrieval(sid, page["title"] or str(item.get("title", "")), page["published"],
                                   page["text"], page["injected"], modified=page["modified"],
                                   date_note=page["date_note"])
            store.set_stage(run_id, sid, "retrieved", "injection-like text removed" if page["injected"] else "")
            match = verify.topic_match(f"{page['title']} {item.get('title', '')}\n{page['text']}", topic)
            if not match["on_topic"]:            # e.g. SQL "recursive CTE" pages in a run about AI self-improvement
                why = f"off-topic: {match['matched']}/{match['total']} topic words"
                if match["missing_phrases"]:
                    why += f"; missing {', '.join(match['missing_phrases'])}"
                store.set_stage(run_id, sid, "rejected", why)
                stats["off_topic"] += 1
                continue
            dup = next((p for p in pages if p["sha"] == hash(page["text"])), None)
            if dup:
                store.set_stage(run_id, sid, "rejected", f"identical content to source [{dup['n']}]")
                stats["duplicate_content"] += 1
                continue
            try:
                import knowledge_library
                knowledge_library.add_text(page["title"] or url, url, page["text"], kind="webpage",
                                           canonical=f"url:{url}")
                store.set_stage(run_id, sid, "indexed")
            except Exception as exc:
                failures.append(f"{url} — indexing failed: {type(exc).__name__}")
            pages.append({"id": sid, "url": url, "text": page["text"], "title": page["title"] or item.get("title", ""),
                          "published": page["published"], "sha": hash(page["text"]), "n": ordinal[0],
                          "injected": page["injected"]})
            got += 1
            stats["retrieved"] += 1
        return stats

    claims: list[dict] = []
    assessed: list[dict] = []
    followup_log: list[dict] = []
    try:
        if netguard.is_cut():
            raise Cancelled("network kill switch (F4) is on")
        try:
            import web
            results = web.search(topic, n=MAX_RESULTS_PER_TOPIC)[:MAX_RESULTS_PER_TOPIC]
        except Exception as exc:
            results = []
            failures.append(f"search failed — {type(exc).__name__}")
        visit(results, MAX_PAGES_PER_TOPIC)

        # Extract individual claims; one origin page per claim.
        kind_rank = {"factual": 0, "qualified": 1, "general": 2}
        for p in pages:
            for d in verify.extract_claim_details(p["text"], topic, MAX_CLAIMS_PER_PAGE):
                key = verify.claim_key(d["text"])
                if any(c["key"] == key or verify.similarity(c["text"], d["text"]) >= 0.7 for c in claims):
                    continue
                claims.append({"key": key, "text": d["text"], "kind": d["kind"], "span": d["span"], "origin": p["id"]})
        claims = sorted(claims, key=lambda c: (kind_rank.get(c["kind"], 3),
                                               -len(verify.numbers(c["text"])[0])))[:MAX_CLAIMS]

        def check_all():
            groups = verify.group_sources(pages)
            return [{**c, **verify.assess(c["text"], c["origin"], pages, groups)} for c in claims]

        assessed = check_all()
        # Seek independent corroboration for claims only one source group makes. Every attempt is logged.
        for c in assessed:
            if len(followup_log) >= MAX_FOLLOWUP_SEARCHES:
                break
            if c["status"] != "UNVERIFIED" or c.get("kind") == "general":
                continue
            _checkpoint(deadline)
            entry = {"claim": c["text"][:90], "query": verify.followup_query(c["text"], topic=topic), "ran": False,
                     "results": 0, "origin_site_skipped": 0, "error": "", "retry_query": "", "retry_results": None}
            followup_log.append(entry)
            try:
                import web
                more = web.search(entry["query"], n=MAX_RESULTS_PER_TOPIC)
                entry["ran"] = True
            except Exception as exc:
                entry["error"] = store.redact(f"{type(exc).__name__}: {str(exc)[:120]}")
                failures.append(f"follow-up search failed — {type(exc).__name__}")
                continue
            entry["results"] = len(more)
            if not more:                        # zero results: retry once with a shorter query
                entry["retry_query"] = verify.followup_retry_query(c["text"], topic=topic)
                if entry["retry_query"] and entry["retry_query"] != entry["query"]:
                    _checkpoint(deadline)
                    try:
                        more = web.search(entry["retry_query"], n=MAX_RESULTS_PER_TOPIC)
                        entry["retry_results"] = len(more)
                    except Exception as exc:
                        entry["error"] = store.redact(f"retry {type(exc).__name__}: {str(exc)[:100]}")
                        more = []
            origin_domain = verify.registrable_domain(next(p["url"] for p in pages if p["id"] == c["origin"]))
            kept = [m for m in more if verify.registrable_domain(str(m.get("url", ""))) != origin_domain]
            entry["origin_site_skipped"] = len(more) - len(kept)
            groups_before = len(set(verify.group_sources(pages).values())) if pages else 0
            entry.update(visit(kept, MAX_FOLLOWUP_PAGES))
            groups_after = len(set(verify.group_sources(pages).values())) if pages else 0
            entry["new_independent_groups"] = groups_after - groups_before
        if any(e.get("retrieved") for e in followup_log):
            assessed = check_all()
        status = "completed"
    except Cancelled as exc:
        stop_reason = str(exc)
        status = "cancelled"
        if claims and not assessed:
            groups = verify.group_sources(pages)
            assessed = [{**c, **verify.assess(c["text"], c["origin"], pages, groups)} for c in claims]
    except Exception as exc:
        stop_reason = store.redact(f"{type(exc).__name__}: {str(exc)[:200]}")
        status = "failed"
    finally:
        _ACTIVE.pop(run_id, None)

    try:
        texts = {p["id"]: p["text"] for p in pages}
        for c in assessed:
            for ev in c["evidence"]:
                start = texts.get(ev["source_id"], "").find(ev["excerpt"])
                ev["span"] = f"{start}-{start + len(ev['excerpt'])}" if start >= 0 else ""
            store.save_claim(run_id, c["key"], c["text"], c["status"], c["rationale"], c["evidence"],
                             kind=c.get("kind", ""))
        for p in pages:
            store.set_stage(run_id, p["id"], "checked")
        report, summary = _build_report(run_id, topic, status, stop_reason, failures, followup_log)
        store.add_note(run_id, "conclusion", summary)
        store.finish_run(run_id, status, summary, report, stop_reason)
    except Exception as exc:
        store.finish_run(run_id, "failed", "Saving results failed.", "", f"{type(exc).__name__}: {exc}")
        raise
    record_experiment(
        title=f"Public research: {topic}",
        hypothesis="Independent public sources can corroborate the main claims on this topic.",
        method=f"research_lab pipeline run {run_id}",
        result=summary, verified=False,
        evidence=[p["url"] for p in pages])
    return report


# ---- reporting ---------------------------------------------------------------------------------------------
def _build_report(run_id: str, topic: str, status: str, stop_reason: str, failures: list[str],
                  followups: list[dict] | None = None) -> tuple[str, str]:
    sources = store.run_sources(run_id)
    claims = store.run_claims(run_id)
    num = {s["id"]: i for i, s in enumerate(sources, 1)}
    by_url = {s["url"]: num[s["id"]] for s in sources}
    # Retrieved IN THIS RUN (sources are shared across runs, so retrieved_at may come from an earlier run).
    retrieved = [s for s in sources if s["stage"] not in ("discovered", "retrieval_failed")]
    fetched_now = {s["id"] for s in retrieved}
    tally = {k: sum(1 for c in claims if c["status"] == k) for k in store.STATUSES}
    lines = [f"RESEARCH REPORT — {topic}", f"Run {run_id} · {status.upper()}" +
             (f" ({stop_reason})" if stop_reason else "")]
    if not retrieved:
        lines.append("Evidence status: RETRIEVAL_FAILED — no source could be retrieved, so no claim was checked.")
    lines.append(f"Sources: {len(sources)} discovered, {len(retrieved)} retrieved. Claims checked: {len(claims)} "
                 f"(CORROBORATED {tally['CORROBORATED']}, PARTIAL {tally['PARTIALLY_CORROBORATED']}, "
                 f"UNVERIFIED {tally['UNVERIFIED']}, CONTRADICTED {tally['CONTRADICTED']}).")
    order = {"CORROBORATED": 0, "PARTIALLY_CORROBORATED": 1, "CONTRADICTED": 2, "UNVERIFIED": 3}
    if claims:
        lines.append("\nFINDINGS (claims quoted from sources; status is evidence strength, not proof; type: factual / "
                 "qualified = hedged or forecast / general = definition; opinions are not verified):")
        for c in sorted(claims, key=lambda c: order.get(c["status"], 9)):
            cites = sorted({by_url.get(e["url"], 0) for e in c["evidence"] if e["relation"] in ("asserts", "supports",
                                                                                                "supports_partial")})
            kind = f" · {c['kind']}" if c.get("kind") else ""
            lines.append(f"- [{c['status']}{kind}] \"{c['text']}\" " + "".join(f"[{n}]" for n in cites if n))
            lines.append(f"    why: {c['rationale']}")
    disputes = [c for c in claims if c["status"] == "CONTRADICTED"]
    if disputes:
        lines.append("\nDISAGREEMENTS:")
        for c in disputes:
            for e in c["evidence"]:
                if e["relation"] == "contradicts":
                    lines.append(f"- [{by_url.get(e['url'], '?')}] says: \"{e['excerpt'][:240]}\"")
    def _dated(s):            # date that says how current the page is: last modified, else a real publication date
        if s.get("modified"):
            return s["modified"]
        return "" if s.get("date_note") == "page creation date" else s["published"]
    old = [s for s in retrieved if _dated(s) and (_age_days(_dated(s)) or 0) > OUTDATED_DAYS]
    injected = [s for s in retrieved if s["injection_removed"]]
    lines.append("\nCONFIDENCE RATIONALE:")
    if tally["CORROBORATED"]:
        lines.append("- Corroborated claims are backed by independent sites (copies and same-site pages counted once).")
    if not tally["CORROBORATED"] and claims:
        lines.append("- No claim reached CORROBORATED; treat findings as provisional.")
    if old:
        lines.append(f"- {len(old)} source(s) were published over {OUTDATED_DAYS // 365} years ago and may be outdated: "
                     + ", ".join(f"[{num[s['id']]}]" for s in old))
    if injected:
        lines.append("- Instruction-like text was removed from " + ", ".join(f"[{num[s['id']]}]" for s in injected)
                     + " and ignored.")
    lines.append("- Claim matching is word-overlap and figure comparison; paraphrased agreement can be missed "
                 "and similar wording about different events can be confused.")
    unanswered = [c["text"] for c in claims if c["status"] == "UNVERIFIED"]
    lines.append("\nUNANSWERED / NEEDS CHECKING:")
    if not claims:
        lines.append("- No specific factual claims relevant to the question were found in retrieved text.")
    lines += [f"- Independent confirmation still needed: \"{t[:200]}\"" for t in unanswered[:5]]
    lines += [f"- Retrieval failed: {f}" for f in failures[:6]]
    prev = store.previous_run_for(topic, exclude=run_id)
    if prev:
        lines.append(f"- Earlier run on this question: {prev['id']} ({store.fmt_time(prev['started_at'])}). "
                     f"Say 'show research {prev['id']}' to compare.")
    if followups:
        lines.append(f"\nFOLLOW-UP SEARCHES ({len(followups)}, for single-source claims):")
        for f in followups:
            if not f["ran"]:
                lines.append(f"- query \"{f['query']}\": did not run ({f['error'] or 'unknown error'})")
                continue
            lines.append(f"- query \"{f['query']}\": {f['results']} results; {f['origin_site_skipped']} from the claim's own "
                         f"site skipped; {f.get('already_seen', 0)} already seen; {f.get('new_urls', 0)} new URLs; "
                         f"{f.get('retrieved', 0)} retrieved; {f.get('failed', 0)} failed; "
                         f"{f.get('duplicate_content', 0)} duplicate content; {f.get('off_topic', 0)} off-topic rejected; "
                         f"{f.get('not_tried', 0)} not tried (page limit); "
                         f"{f.get('new_independent_groups', 0)} new independent source groups.")
            if f.get("retry_query"):
                r = f.get("retry_results")
                lines.append(f"    retry with shorter query \"{f['retry_query']}\": "
                             + (f"{r} results" if r is not None else f"did not run ({f.get('error') or 'same as first query'})"))
            if f["results"] == 0 and not f.get("retry_results"):
                lines.append("    (zero results returned — this does not mean no sources exist)")
    lines.append("\nSOURCES:")
    for s in sources:
        n = num[s["id"]]
        lines.append(f"[{n}] {s['title'] or s['domain']} — {s['url']}")
        stage = f"{s['stage']}{(' (' + s['detail'] + ')') if s['detail'] else ''}"
        if s["id"] in fetched_now:
            created = f" ({s['date_note']})" if s.get("date_note") else ""
            lines.append(f"     stage: {stage}; published: {s['published'] or 'unknown'}{created}; last modified: "
                         f"{s.get('modified') or 'unknown'}; retrieved: {store.fmt_time(s['retrieved_at'])}")
        else:                                  # metadata from an earlier run is not shown as if fetched now
            lines.append(f"     stage: {stage}; not retrieved in this run")
    lines.append("\nSaved permanently. Indexed pages are reference material; the model's weights are not changed.")
    summary = (f"'{topic}': {len(retrieved)}/{len(sources)} sources retrieved; {len(claims)} claims — "
               f"{tally['CORROBORATED']} corroborated, {tally['PARTIALLY_CORROBORATED']} partial, "
               f"{tally['UNVERIFIED']} unverified, {tally['CONTRADICTED']} contradicted" +
               (" (RETRIEVAL_FAILED)" if not retrieved else "") + f" [{status}]")
    return "\n".join(lines), summary


def history(limit: int = 15) -> str:
    store.mark_interrupted(_ACTIVE)
    runs = store.recent_runs(limit)
    if not runs:
        return "No research runs saved yet. Say 'research topic: <question>'."
    return "RESEARCH HISTORY (newest first)\n" + "\n".join(
        f"- {r['id']} · {store.fmt_time(r['started_at'])} · {r['status']} · {r['summary'] or r['question']}"
        for r in runs) + "\nSay 'show research <id>' for the full report."


def show(run_id: str) -> str:
    run = store.get_run(run_id.strip())
    if not run:
        return f"No saved research run with id {run_id}."
    return run["report"] or f"Run {run['id']} ({run['status']}): {run['summary'] or 'no report was saved.'}"


def search_records(query: str) -> str:
    hits = store.search(query)
    if not hits:
        return f"No saved research matches '{query}'."
    lines = [f"SAVED RESEARCH MATCHING '{query}':"]
    for h in hits:
        if h["type"] == "run":
            lines.append(f"- run {h['id']} · {store.fmt_time(h['started_at'])} · {h['status']} · {h['question']}")
        else:
            lines.append(f"- [{h['status']}] \"{h['text'][:200]}\" (checked {store.fmt_time(h['checked_at'])})")
            lines += [f"    {u}" for u in h["urls"]]
    return "\n".join(lines)


def delete(run_id: str) -> str:
    if run_id in _ACTIVE:
        return "That run is still in progress; cancel it first."
    return (f"Deleted research run {run_id} and any claims/sources only it referenced. Page copies indexed in the "
            "knowledge library are kept (they are shared with other features); remove them there if needed."
            if store.delete_run(run_id) else f"No saved research run with id {run_id}.")


def revalidate(max_age_days: float = 30) -> str:
    """Re-run the question behind the oldest stale claim (one question per call, to stay bounded)."""
    stale = [c for c in store.stale_claims(max_age_days) if c.get("question")]
    if not stale:
        return f"No claims older than {max_age_days:g} days need revalidation."
    question = stale[0]["question"]
    report = run_research(question)
    return (f"Revalidated '{question}' ({len(stale)} stale claim(s) found; one question per run).\n\n" + report)
