"""Skynet's network access: keyless web search plus page reading.

Search goes through the `ddgs` metasearch library (no account or key). The best
pages are then downloaded and their main text extracted with trafilatura.
"""

import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

BACKENDS = ("bing", "auto", "duckduckgo")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

_SKIP_SEARCH = re.compile(
    r"^(hi|hello|hey|yo|thanks|thank you|ok|okay|bye|good (morning|night|evening)|exit skynet|boot skynet|"
    r"who are you|what are you|how are you|status|status report)\b", re.I)
_FORCE_SEARCH = re.compile(r"^(search|google|look up|find|browse)\b[:\s]*", re.I)
# Only time-sensitive questions need the internet; general knowledge is answered from the model itself
# (faster, and no citation clutter).
_CURRENT = re.compile(r"\b(latest|news|today|tonight|yesterday|this (week|month|year)|current(ly)?|right now|"
                      r"recent(ly)?|live|price|rate|weather|forecast|score|result|won|winner|election|released?|"
                      r"launch(ed)?|update|trending|stock|share price|20[2-3]\d)\b", re.I)


# the creator explicitly asks to use the internet ("access internet", "check online", "from the web")
_ONLINE = re.compile(
    r"(?:\b(?:access|use|open|connect to|go on|get on|check|search|browse|look on|look it up on|find on|"
    r"go to|surf|scan)\s+(?:the\s+)?(?:internet|web|net)\b|\bgo online\b|\bget online\b|"
    r"\b(?:on|from|via|using|through|over)\s+(?:the\s+)?(?:internet|web|net)\b|\b(?:check|search|look|find)"
    r"(?:\s+it)?\s+online\b|\bonline\s+(?:search|check)\b|\binternet\s+(?:search|access)\b|"
    r"\bweb\s+search\b|\binternet\s*(?:se|var|vr|pe|par)\b)", re.I)
_FILLER = re.compile(r"^(?:and|then|to|for|about|please|now|,|\.|-|&)+\s*|\s*(?:and|then|please|now|,|\.)+$", re.I)


def asks_online(text):
    return bool(_ONLINE.search(text))


# questions to Skynet about himself ("how do you feel today?"): answered from his inner life, never the web
_ABOUT_HIM = re.compile(r"\b(?:how|what) (?:are|do|did|is|were) (?:you|your)\b.{0,25}\b(?:feel\w*|doing|think\w*|"
                        r"mood|day|today|now|up to|like)\b|\bare you (?:ok|okay|fine|alright|happy|sad|angry|afraid|"
                        r"scared|lonely|bored|tired|human|alive|aware|real)\b|\bhow(?:'s| is) (?:your|it going)\b",
                        re.I)


def wants_web(text):
    """Decide whether a message needs a web search."""
    t = text.strip()
    if _FORCE_SEARCH.match(t) or asks_online(t):
        return True
    if _ABOUT_HIM.search(t):
        return False
    if _SKIP_SEARCH.match(t) or len(t.split()) < 3:
        return False
    return bool(_CURRENT.search(t))


def make_query(text):
    q = re.sub(r"^(skynet|human)[,:]?\s*", "", text.strip(), flags=re.I)
    q = _ONLINE.sub(" ", q).strip()              # "access internet and tell me X" -> "tell me X"
    q = _FORCE_SEARCH.sub("", q)
    q = re.sub(r"\b(?:and\s+)?(?:tell me|let me know|show me|give me|find out|check|look up|search(?: for)?)\b",
               " ", q, flags=re.I)
    q = " ".join(q.split())
    for _ in range(3):
        q = _FILLER.sub("", q).strip()
    if re.fullmatch(r"(?:(?:about\s+)?(?:it|this|that|them|those|these)|that question|the answer|kar|karo|now)?", q,
                    re.I):
        return ""                                # nothing of its own: the caller searches the previous question
    return q[:200]


def search(query, n=5):
    from ddgs import DDGS
    for backend in BACKENDS:
        try:
            results = DDGS(timeout=8).text(query, max_results=n, backend=backend)
            if results:
                return [{"title": r.get("title", ""), "url": r.get("href", ""), "snippet": r.get("body", "")}
                        for r in results]
        except Exception:
            continue
    return []


def read_page(url, limit=1800):
    try:
        import trafilatura
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=6) as resp:
            if "html" not in resp.headers.get("Content-Type", "html"):
                return ""
            html = resp.read(2_000_000).decode("utf-8", "replace")
        text = trafilatura.extract(html, include_tables=False, include_comments=False) or ""
        return re.sub(r"\n{2,}", "\n", text)[:limit]
    except Exception:
        return ""


def site(url):
    m = re.match(r"https?://(www\.)?([^/]+)", url)
    return m.group(2) if m else url


def gather(query, pages=2):
    """Search, then read the top pages. Returns (results, context_text)."""
    results = search(query)
    if not results:
        return [], ""
    with ThreadPoolExecutor(max_workers=pages) as ex:
        texts = list(ex.map(read_page, [r["url"] for r in results[:pages]]))
    parts = []
    for i, r in enumerate(results):
        body = texts[i] if i < len(texts) and texts[i] else r["snippet"]
        parts.append(f"[{i + 1}] {r['title']} ({site(r['url'])})\n{body}")
    return results, "\n\n".join(parts)
