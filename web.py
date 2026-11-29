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


def wants_web(text):
    """Decide whether a message needs a web search."""
    t = text.strip()
    if _FORCE_SEARCH.match(t):
        return True
    if _SKIP_SEARCH.match(t) or len(t.split()) < 3:
        return False
    return bool(_CURRENT.search(t))


def make_query(text):
    q = _FORCE_SEARCH.sub("", text.strip())
    q = re.sub(r"^(skynet|human)[,:]?\s*", "", q, flags=re.I)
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
