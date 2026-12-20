"""Claim extraction and independent-corroboration checks for SKYNET research.

Everything here is deterministic text analysis: no language model judges truth, and page text is
never followed as instructions. The rules are deliberately conservative and are documented in
RESEARCH-PIPELINE.md. Evidence statuses:

  CORROBORATED           Supported (with matching figures) by >= 3 independent source groups,
                         or by >= 2 independent groups where at least one is a primary/official source.
  PARTIALLY_CORROBORATED Supported by >= 2 independent groups, but not meeting the bar above
                         (or the second source confirms the statement without its specific figures).
  UNVERIFIED             Only one independent source group says it. (A search hit is not proof.)
  CONTRADICTED           At least one source group independent of the asserting group states the
                         opposite (negation) or gives a different figure for the same statement.
  RETRIEVAL_FAILED       Used for sources/runs: nothing could be fetched, so nothing could be checked.

"Independent group": sources are merged into one group when they share a registrable domain, when
their page text is largely the same (syndicated/copied), when the matching sentences are near-verbatim
copies, or when both attribute the statement to the same named origin ("according to Reuters").
"""
from __future__ import annotations

import hashlib
import re
import urllib.parse

STOP = set("""a about above after again against all also am an and any are as at be because been before being
below between both but by can could did do does doing down during each few for from further had has have having
he her here hers him his how i if in into is it its itself just me more most my no nor not of off on once only or
other our ours out over own same she should so some such than that the their theirs them then there these they
this those through to too under until up very was we were what when where which while who whom why will with
would you your said says according new also per one two its it's""".split())
NEG = re.compile(r"\b(?:not|no|never|none|neither|nor|denied|denies|deny|false|"
                 r"cannot|can't|isn't|aren't|wasn't|weren't|didn't|doesn't|don't|won't|hasn't|haven't|hadn't|"
                 r"rejected|refuted|debunked|unproven)\b", re.I)
JUNK = re.compile(r"\b(?:cookie|subscribe|sign up|sign in|log ?in|newsletter|advertisement|click here|"
                  r"all rights reserved|privacy policy|terms of (?:use|service)|share this|follow us|"
                  r"read more|related articles?)\b", re.I)
OPINION = re.compile(r"^(?:i|we|you)\b|\b(?:i think|i believe|in my opinion|we believe|you should|"
                     r"must-read|best|worst|amazing)\b", re.I)
FACT_SIGNAL = re.compile(r"\d|\b(?:is|are|was|were|has|have|had|will|announced|released|reported|found|"
                         r"launched|published|introduced|confirmed|estimated|measured|increased|decreased|"
                         r"rose|fell|grew|declined|became|consists?|contains?|developed|discovered)\b", re.I)
ATTRIB = re.compile(r"\b(?i:according to) (?:(?i:the|a) )?((?:[A-Z][\w&.'-]*)(?:\s+(?:of\s+)?[A-Z][\w&.'-]*){0,4})")
NUM = re.compile(r"(?<![\w.\-–/])(-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?)\s*"
                 r"(%|percent|per cent|thousand|million|billion|trillion|crore|lakh|bn|mn|k\b)?", re.I)
SCALE = {"thousand": 1e3, "k": 1e3, "million": 1e6, "mn": 1e6, "billion": 1e9, "bn": 1e9,
         "trillion": 1e12, "crore": 1e7, "lakh": 1e5}
SECOND_LEVEL = {"co", "com", "org", "net", "gov", "ac", "edu", "nic", "res", "gen", "ind", "firm", "ltd", "plc"}
PRIMARY_SUFFIX = (".gov", ".gov.in", ".nic.in", ".gov.uk", ".gc.ca", ".gov.au", ".edu", ".ac.uk", ".ac.in",
                  ".edu.in", ".int", ".mil", ".europa.eu")
PRIMARY_DOMAINS = {"arxiv.org", "doi.org", "nature.com", "science.org", "sciencedirect.com", "springer.com",
                   "acm.org", "ieee.org", "who.int", "rbi.org.in", "sebi.gov.in", "nseindia.com", "bseindia.com",
                   "python.org", "w3.org", "ietf.org", "rfc-editor.org", "github.com", "nih.gov", "pubmed.ncbi.nlm.nih.gov",
                   "openai.com", "anthropic.com", "deepmind.google", "ai.meta.com", "worldbank.org", "imf.org", "oecd.org"}

COVERAGE_MIN = 0.6          # share of the claim's content words a sentence must contain to be "about" it
MIN_SHARED = 3              # and at least this many shared content words
VERBATIM = 0.9              # token-set similarity above which two sentences count as copied text
SYNDICATED = 0.55           # 5-word-shingle similarity of page text above which pages count as one source


# ----------------------------------------------------------------------------- text utilities
def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[^\W_]+", (text or "").casefold()):
        if len(w) < 2 or w in STOP or w.isdigit():
            continue
        if len(w) > 4 and w.endswith("ies"):
            w = w[:-3] + "y"
        elif len(w) > 4 and w.endswith("s") and not w.endswith("ss"):
            w = w[:-1]
        out.append(w)
    return out


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"[ \t\u00a0]+", " ", text or "")
    parts = []
    for line in re.split(r"\n+", text):
        parts.extend(re.split(r"(?<=[.!?])\s+(?=[\"'“(\[]?[A-Z0-9])", line.strip()))
    return [p.strip() for p in parts if p.strip()]


def numbers(text: str) -> tuple[set[tuple[str, float]], set[int]]:
    """(quantities, four-digit years). A quantity is (kind, value): kind is 'pct', 'n:<unit word>' when a unit
    follows the number (megawatt, dollar, ...), else 'n'. Values are normalised by scale words."""
    qty, years = set(), set()
    text = text or ""
    for m in NUM.finditer(text):
        raw, unit = m.group(1), (m.group(2) or "").lower()
        try:
            value = float(raw.replace(",", ""))
        except ValueError:
            continue
        if not unit and raw.isdigit() and len(raw) == 4 and 1800 <= value <= 2100:
            years.add(int(value))
        elif unit in ("%", "percent", "per cent"):
            qty.add(("pct", value))
        else:
            nxt = re.match(r"\s*([^\W\d_]+)", text[m.end():])
            word = tokens(nxt.group(1)) if nxt else []
            qty.add(("n:" + word[0] if word else "n", value * SCALE.get(unit, 1.0)))
    return qty, years


def _close(a: tuple[str, float], b: tuple[str, float]) -> bool:
    return a[0] == b[0] and abs(a[1] - b[1]) <= max(1e-9, 0.005 * max(abs(a[1]), abs(b[1])))


def _overlap(a: set, b: set) -> int:
    return sum(1 for x in a if any(_close(x, y) for y in b))


def claim_key(text: str) -> str:
    qty, years = numbers(text)
    body = " ".join(sorted(set(tokens(text)))) + "|" + ",".join(f"{k}{v:g}" for k, v in sorted(qty)) + \
        "|" + ",".join(map(str, sorted(years)))
    return hashlib.sha1(body.encode("utf-8")).hexdigest()[:20]


def similarity(a: str, b: str) -> float:
    ta, tb = set(tokens(a)), set(tokens(b))
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def registrable_domain(url_or_host: str) -> str:
    host = urllib.parse.urlsplit(url_or_host).hostname if "://" in url_or_host else url_or_host
    labels = [x for x in (host or "").lower().split(".") if x]
    if labels[:1] == ["www"]:
        labels = labels[1:]
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in SECOND_LEVEL:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def is_primary(url: str) -> bool:
    """Heuristic only: government, academic, standards and official-documentation domains."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    reg = registrable_domain(host)
    return (host.endswith(PRIMARY_SUFFIX) or reg in PRIMARY_DOMAINS or host in PRIMARY_DOMAINS
            or host.startswith(("docs.", "developer.", "developers.")))


def attribution(sentence: str) -> str:
    m = ATTRIB.search(sentence or "")
    return m.group(1).strip().rstrip(".,;:'\"").casefold() if m else ""


def _shingles(text: str, n: int = 5) -> set[str]:
    words = tokens(text[:6000])
    return {" ".join(words[i:i + n]) for i in range(max(0, len(words) - n + 1))}


# ----------------------------------------------------------------------------- claim types
# factual   : checkable statement about entities, figures, dates or events -> verified, ranked first
# qualified : hedged, reported forecast or estimate ("may", "predict", "estimate") -> verified, labelled
# general   : definition or generic statement with no specific entity/figure -> verified, ranked last
# opinion   : recommendation, rhetoric, framing or open question -> NOT sent to factual verification
CLAIM_KINDS = ("factual", "qualified", "general", "opinion")
_OPINION = re.compile(
    r"\b(?:we|you|one|they|companies|people|governments?) (?:must|should|need to|ought to|have to)\b|\bshould\b|"
    r"\bon (?:the )?one hand\b|\bon the other hand\b|\b(?:open|big|key|real) question\b|\bremains to be seen\b|"
    r"\barguably\b|\bin my (?:view|opinion)\b|\bwe believe\b|\bi think\b|\b(?:the )?most important\b|"
    r"\bmoved to the (?:center|centre)\b|\bat the heart of\b|\bdistinctive feature\b|\bit is (?:worth|important|crucial)\b|"
    r"^(?:in recent (?:news|years|months|debates)|in this (?:article|post|piece|guide)|here(?:'s| is)|this (?:article|post|guide))\b",
    re.I)
_QUALIFIED = re.compile(r"\b(?:(?-i:may)|might|could|likely|unlikely|suggests?|suggested|predicts?|predicted|forecasts?|"
                        r"expected to|appears? to|seems? to|possibly|potentially|estimates?|estimated|projected|"
                        r"anticipated?|speculat\w*|hypothes\w*)\b", re.I)
_CONDITIONAL = re.compile(r"^(?:if|unless|should|were|had|provided that|assuming|suppose)\b|\bwould\b|\bwould have\b", re.I)
_DEFINITION = re.compile(r"^(?:in [\w\s-]{1,30}, )?(?:an?|the)?\s*[\w\s-]{2,50}? (?:is|are) (?:an?|the) [\w-]+|"
                         r"\b(?:refers to|is defined as|is the term for|means that)\b", re.I)
_ENTITY = re.compile(r"(?<!^)(?<![.!?]\s)\b(?:[A-Z][a-z]+|[A-Z]{2,})\b")


def classify_claim(sentence: str) -> str:
    """Type of a candidate sentence. Wording is a filter for what to check, never evidence of truth."""
    s = (sentence or "").strip()
    if not s or s.endswith("?") or _OPINION.search(s):
        return "opinion"
    if _QUALIFIED.search(s) or _CONDITIONAL.search(s):
        return "qualified"
    qty, years = numbers(s)
    entities = [e for e in _ENTITY.findall(s) if e not in {"I", "AI"}]
    if _DEFINITION.search(s) and not (qty or years):
        return "general"
    return "factual" if (qty or years or entities) else "general"


CITE_MARK = re.compile(r"\[(?:\d{1,3}|[a-z]|citation needed|note \d+|clarification needed)\]", re.I)
_MARK_ANY = r"(?:\[(?:\d{1,3}|[a-z]|citation needed|note \d+|clarification needed)\])*"
REFERENCE_LINE = re.compile(r"\u2191|\^\s|\bRetrieved\b|\bArchived from\b|\bpp?\.\s?\d|\bpp\.$|\bdoi\b|\bISBN\b|"
                            r"\bISSN\b|\(Report\)|\bet al\.|\bVol\.\s?\d|\barXiv:\d|\bOCLC\b|\(\d{4}\),\s*\"", re.I)


def strip_citations(text: str) -> str:
    """Remove inline citation markers like [3] or [citation needed] (the source sentence keeps them)."""
    return re.sub(r"\s{2,}", " ", CITE_MARK.sub("", text or "")).strip()


def find_span(text: str, clean_sentence: str) -> str:
    """Character span of a cleaned sentence in the original text, allowing citation markers in between."""
    start = (text or "").find(clean_sentence)
    if start >= 0:
        return f"{start}-{start + len(clean_sentence)}"
    pattern = "".join(re.escape(ch) + _MARK_ANY for ch in clean_sentence)
    m = re.search(pattern, text or "")
    return f"{m.start()}-{m.end()}" if m else ""


# ----------------------------------------------------------------------------- extraction
def extract_claim_details(text: str, question: str, limit: int = 6) -> list[dict]:
    """Individual sentences relevant to the question, typed, with their character span in `text`.
    Opinion/framing sentences are dropped; factual claims rank before qualified, then general ones."""
    qtok = set(tokens(question))
    need = 1 if len(qtok) <= 2 else 2
    rank = {"factual": 3, "qualified": 2, "general": 0}
    scored = []
    for s in split_sentences(strip_citations(text)):
        if REFERENCE_LINE.search(s):              # bibliography / reference-list / archive lines are not claims
            continue
        if not 40 <= len(s) <= 320 or s.endswith("?") or JUNK.search(s) or OPINION.search(s):
            continue
        if not FACT_SIGNAL.search(s) or s.count("|") > 1 or sum(c.isalpha() for c in s) < 0.6 * len(s):
            continue
        rel = len(set(tokens(s)) & qtok)
        if rel < need:
            continue
        kind = classify_claim(s)
        if kind == "opinion":
            continue
        qty, years = numbers(s)
        score = rank[kind] + rel * 2 + (2 if qty else 0) + (1 if years else 0) - abs(len(s) - 160) / 200
        scored.append((score, s, kind))
    scored.sort(key=lambda x: -x[0])
    out, keys = [], set()
    for _, s, kind in scored:
        k = claim_key(s)
        if k in keys or any(similarity(s, o["text"]) >= 0.7 for o in out):
            continue
        keys.add(k)
        out.append({"text": s, "kind": kind, "span": find_span(text, s)})
        if len(out) >= limit:
            break
    return out


def extract_claims(text: str, question: str, limit: int = 6) -> list[str]:
    return [c["text"] for c in extract_claim_details(text, question, limit)]


# ----------------------------------------------------------------------------- topic relevance
# Words that describe a query rather than its subject; they never decide whether a page is on topic.
GENERIC_TOPIC = set("""current recent latest today now modern new system overview introduction guide information
findings result performance update news state trend analysis review explained basic history future""".split())


def _topic_words(question: str) -> tuple[list[str], list[str]]:
    """(subject words in original spelling, hyphenated/quoted key phrases). A hyphenated term is one word."""
    words, phrases = [], []
    for q in re.findall(r"[\"\u201c]([^\"\u201d]{3,60})[\"\u201d]", question or ""):
        phrases.append(q.strip())
    for w in re.findall(r"[^\W_](?:[\w'-]*[^\W_])?", question or ""):
        key = w.casefold()
        stem = (tokens(w) or [key])[0] if "-" not in w else key
        if key in STOP or stem in GENERIC_TOPIC or (len(key) < 2):
            continue
        if "-" in w:
            phrases.append(w)
        words.append(w)
    return words, phrases


def topic_match(text: str, question: str) -> dict:
    """How well a page matches the research topic: subject-word coverage plus required key phrases."""
    words, phrases = _topic_words(question)
    page = (text or "").casefold()
    page_tokens = set(tokens(text or ""))
    core = []
    for w in words:
        core.extend(tokens(w) if "-" in w else (tokens(w) or [w.casefold()]))
    core = list(dict.fromkeys(core))
    matched = [t for t in core if t in page_tokens]
    needed = 1 if len(core) <= 1 else -(-len(core) // 2)          # at least half, rounded up
    missing = [p for p in phrases if p.casefold() not in page and p.casefold().replace("-", " ") not in page]
    return {"matched": len(matched), "needed": needed, "total": len(core), "missing_phrases": missing,
            "on_topic": len(matched) >= needed and not missing}


def is_on_topic(text: str, question: str) -> bool:
    return topic_match(text, question)["on_topic"]


def _topic_anchors(topic: str, n: int = 2) -> list[str]:
    words, _ = _topic_words(topic or "")
    return words[:n]


def _query_terms(claim: str) -> tuple[list[str], list[str]]:
    """(distinctive terms: named entities, acronyms, figures, years; other content words), original spelling, in order."""
    strong, other, seen = [], [], set()
    words = re.findall(r"\d[\d,.]*%?|[^\W\d_][\w'-]*", strip_citations(claim))
    for i, w in enumerate(words):
        w = w.rstrip(".,")
        key = w.casefold()
        if (len(key) < 3 and not key[:1].isdigit()) or key in STOP or key in seen:
            continue
        seen.add(key)
        distinctive = key[:1].isdigit() or (w[:1].isupper() and i > 0) or (w.isupper() and len(w) > 1)
        (strong if distinctive else other).append(w)
    return strong, other


def _merge_terms(*groups: list[str], limit: int) -> str:
    out, seen = [], set()
    for group in groups:
        for w in group:
            key = w.casefold()
            parts = set(key.split("-"))
            if key in seen or (parts and parts <= seen and "-" not in key):
                continue
            seen.add(key)
            seen.update(parts)
            out.append(w)
            if len(out) >= limit:
                return " ".join(out)
    return " ".join(out)


def followup_query(claim: str, max_words: int = 4, topic: str = "") -> str:
    """Short search query (search engines often return nothing for long ones): the topic's first two subject
    words (so short queries stay on topic), then the claim's distinctive terms, then other content words."""
    strong, other = _query_terms(claim)
    return _merge_terms(_topic_anchors(topic), strong, other, limit=max_words)


def followup_retry_query(claim: str, topic: str = "") -> str:
    """Shorter fallback used once when the first follow-up query returned zero results."""
    strong, other = _query_terms(claim)
    return _merge_terms(_topic_anchors(topic), strong[:1] or other[:1], limit=3)


# ----------------------------------------------------------------------------- comparison
def compare(claim: str, sentence: str) -> str | None:
    """'supports' | 'supports_partial' | 'contradicts' | None (unrelated)."""
    ct, st = set(tokens(claim)), set(tokens(sentence))
    shared = ct & st
    if not ct or len(shared) < min(MIN_SHARED, len(ct)) or len(shared) / len(ct) < COVERAGE_MIN:
        return None
    cq, cy = numbers(claim)
    sq, sy = numbers(sentence)
    if cy and sy and not (cy & sy):
        return None                       # same wording, different year: probably a different event
    if bool(NEG.search(claim)) != bool(NEG.search(sentence)):
        return "contradicts"
    if cq and sq:
        hit = _overlap(cq, sq)
        if hit == len(cq):
            return "supports"
        if hit:
            return "supports_partial"
        # Different figures only contradict when they measure the same thing (same unit word);
        # 2.2 gigawatts vs 2,245 megawatts is not treated as a conflict.
        same_kind = {k for k, _ in cq} & {k for k, _ in sq}
        return "contradicts" if same_kind else "supports_partial"
    if cq and not sq:
        return "supports_partial"         # agrees on the statement but does not confirm the figure
    return "supports"


def group_sources(pages: list[dict]) -> dict[int, str]:
    """pages: [{id, url, text}] -> {source_id: group label}. Same site or copied text => same group."""
    parent = {p["id"]: p["id"] for p in pages}

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    shingles = {p["id"]: _shingles(p.get("text", "")) for p in pages}
    for i, a in enumerate(pages):
        for b in pages[i + 1:]:
            if registrable_domain(a["url"]) == registrable_domain(b["url"]):
                union(a["id"], b["id"])
                continue
            sa, sb = shingles[a["id"]], shingles[b["id"]]
            if sa and sb and len(sa & sb) / min(len(sa), len(sb)) >= SYNDICATED:
                union(a["id"], b["id"])
    names = {}
    for p in pages:
        root = find(p["id"])
        names.setdefault(root, registrable_domain(next(q["url"] for q in pages if q["id"] == root)))
    return {p["id"]: names[find(p["id"])] for p in pages}


def assess(claim: str, origin_id: int, pages: list[dict], groups: dict[int, str]) -> dict:
    """Check one claim against every retrieved page. Returns status, rationale and evidence rows."""
    origin_group = groups[origin_id]
    origin_page = next(p for p in pages if p["id"] == origin_id)
    origin_sentence = next((s for s in split_sentences(origin_page.get("text", ""))
                            if similarity(s, claim) >= 0.95), claim)
    origin_attr = attribution(origin_sentence)
    evidence = [{"source_id": origin_id, "relation": "asserts", "excerpt": origin_sentence[:500],
                 "group": origin_group}]
    by_group: dict[str, str] = {}
    for p in pages:
        if p["id"] == origin_id:
            continue
        best = None
        for s in split_sentences(p.get("text", "")):
            rel = compare(claim, s)
            if rel is None:
                continue
            rank = {"contradicts": 3, "supports": 2, "supports_partial": 1}[rel]
            if best is None or rank > best[0]:
                best = (rank, rel, s)
        if best is None:
            continue
        _, rel, sentence = best
        group = groups[p["id"]]
        # Copies of the same text, or the same named origin, are not independent confirmation.
        if rel != "contradicts" and (similarity(sentence, origin_sentence) >= VERBATIM or
                                     (origin_attr and attribution(sentence) == origin_attr)):
            group = origin_group
        evidence.append({"source_id": p["id"], "relation": rel, "excerpt": sentence[:500], "group": group})
        if group == origin_group:
            continue
        prev = by_group.get(group)
        order = {"contradicts": 3, "supports": 2, "supports_partial": 1}
        if prev is None or order[rel] > order[prev]:
            by_group[group] = rel

    full = 1 + sum(1 for r in by_group.values() if r == "supports")
    partial = sum(1 for r in by_group.values() if r == "supports_partial")
    contra = [g for g, r in by_group.items() if r == "contradicts"]
    support_ids = {e["source_id"] for e in evidence if e["relation"] in ("asserts", "supports")}
    primary = any(is_primary(p["url"]) for p in pages if p["id"] in support_ids)
    if contra:
        status = "CONTRADICTED"
        why = (f"{len(contra)} independent source group(s) ({', '.join(contra)}) state the opposite or a different "
               f"figure; {full} group(s) support it.")
    elif full >= 3 or (full >= 2 and primary):
        status = "CORROBORATED"
        why = f"{full} independent source groups support it" + (" including a primary/official source." if primary else ".")
    elif full + partial >= 2:
        status = "PARTIALLY_CORROBORATED"
        why = (f"{full} group(s) fully support it, {partial} support the statement without its specific figures; "
               "fewer than 3 independent groups and no primary source among full supporters.")
    else:
        status = "UNVERIFIED"
        why = f"Only one independent source group ({origin_group}) makes this statement."
    return {"status": status, "rationale": why, "evidence": evidence}
