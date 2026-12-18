"""Local, source-aware knowledge library for books, documents, blogs and web pages.

Text is extracted and indexed on this PC. The library never executes embedded content and does
not upload imported books or documents to a third party. Web access goes through netguard.
"""
from __future__ import annotations

import hashlib
import html
import json
import os
import re
import sqlite3
import time
import urllib.parse
import zipfile
from collections import Counter
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from io import BytesIO

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "knowledge_library.sqlite3")
MAX_SOURCE_BYTES = 20 * 1024 * 1024
CHUNK_SIZE = 1_500
CHUNK_OVERLAP = 180
MAX_CONTEXT_CHARS = 12_000

TOKEN_RX = re.compile(r"[^\W_]{2,}", re.UNICODE)


class _TextHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.skip = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "footer", "header"}:
            self.skip += 1
        elif tag.lower() in {"p", "div", "section", "article", "li", "h1", "h2", "h3", "br"} and not self.skip:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "noscript", "svg", "nav", "footer", "header"} and self.skip:
            self.skip -= 1
        elif tag.lower() in {"p", "div", "section", "article", "li", "h1", "h2", "h3"} and not self.skip:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip and data.strip():
            self.parts.append(data.strip() + " ")


def _html_text(raw: bytes | str) -> str:
    source = raw.decode("utf-8", "replace") if isinstance(raw, bytes) else raw
    try:
        import trafilatura
        extracted = trafilatura.extract(source, include_tables=True, include_comments=False,
                                        favor_precision=False)
        if extracted and len(extracted.strip()) > 100:
            return extracted
    except Exception:
        pass
    parser = _TextHTML()
    parser.feed(source)
    return html.unescape("\n".join(parser.parts))


def _pdf_text(raw: bytes) -> tuple[str, str]:
    from pypdf import PdfReader
    reader = PdfReader(BytesIO(raw))
    pages = []
    for i, page in enumerate(reader.pages):
        text = (page.extract_text() or "").strip()
        if text:
            pages.append(f"[Page {i + 1}]\n{text}")
    meta = reader.metadata
    title = str(getattr(meta, "title", "") or "").strip()
    return "\n\n".join(pages), title


def _epub_text(raw: bytes) -> tuple[str, str]:
    from xml.etree import ElementTree as ET
    parts, title = [], ""
    with zipfile.ZipFile(BytesIO(raw)) as z:
        names = z.namelist()
        container = next((n for n in names if n.endswith("container.xml")), None)
        rootfile = ""
        if container:
            try:
                root = ET.fromstring(z.read(container))
                for el in root.iter():
                    if el.tag.endswith("rootfile"):
                        rootfile = el.attrib.get("full-path", "")
                        break
            except Exception:
                pass
        if rootfile and rootfile in names:
            try:
                opf = ET.fromstring(z.read(rootfile))
                for el in opf.iter():
                    if el.tag.endswith("title") and el.text and el.text.strip():
                        title = el.text.strip()
                        break
            except Exception:
                pass
        html_names = [n for n in names if n.lower().endswith((".xhtml", ".html", ".htm"))]
        for name in html_names:
            try:
                text = _html_text(z.read(name))
                if text.strip():
                    parts.append(text)
            except Exception:
                continue
    return "\n\n".join(parts), title


def _docx_text(raw: bytes) -> str:
    with zipfile.ZipFile(BytesIO(raw)) as z:
        xml = z.read("word/document.xml").decode("utf-8", "replace")
    paragraphs = re.findall(r"<w:p[ >].*?</w:p>", xml, flags=re.S)
    return "\n".join(html.unescape("".join(re.findall(r"<w:t[^>]*>(.*?)</w:t>", p, flags=re.S)))
                     for p in paragraphs)


def extract_bytes(name: str, raw: bytes) -> tuple[str, str]:
    if len(raw) > MAX_SOURCE_BYTES:
        raise ValueError(f"Source exceeds {MAX_SOURCE_BYTES // (1024 * 1024)} MB limit.")
    ext = os.path.splitext(name.lower())[1]
    if ext == ".pdf" or raw.startswith(b"%PDF-"):
        return _pdf_text(raw)
    if ext == ".epub" or (raw.startswith(b"PK") and name.lower().endswith(".epub")):
        return _epub_text(raw)
    if ext == ".docx":
        return _docx_text(raw), ""
    if ext in {".html", ".htm", ".xhtml"} or b"<html" in raw[:2048].lower():
        return _html_text(raw), ""
    if ext == ".rtf":
        text = raw.decode("utf-8", "replace")
        text = re.sub(r"\\'[0-9a-fA-F]{2}", " ", text)
        text = re.sub(r"\\[a-zA-Z]+-?\d* ?|[{}]", " ", text)
        return re.sub(r"\s+", " ", text), ""
    return raw.decode("utf-8-sig", "replace"), ""


def _connect():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA busy_timeout=10000")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS sources (
            id INTEGER PRIMARY KEY, canonical TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
            origin TEXT NOT NULL, kind TEXT NOT NULL, added_at REAL NOT NULL,
            updated_at REAL NOT NULL, chars INTEGER NOT NULL, sha256 TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chunks (
            id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
            ordinal INTEGER NOT NULL, text TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS chunks_source_idx ON chunks(source_id, ordinal);
        CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    """)
    con.execute("PRAGMA foreign_keys=ON")
    return con


def _normalise_url(url: str) -> str:
    value = (url or "").strip().strip("<>\"'")
    if not value.lower().startswith(("http://", "https://")):
        raise ValueError("Give a full http:// or https:// URL.")
    p = urllib.parse.urlsplit(value)
    if not p.hostname or p.username or p.password:
        raise ValueError("Invalid URL or embedded credentials.")
    clean = p._replace(fragment="").geturl()
    return clean[:2048]


def _split_chunks(text: str) -> list[str]:
    text = re.sub(r"\r\n?", "\n", text or "")
    text = re.sub(r"[\t\u00a0 ]+", " ", text)
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    if not text:
        return []
    chunks, pos, total = [], 0, len(text)
    while pos < total:
        end = min(total, pos + CHUNK_SIZE)
        if end < total:
            boundary = max(text.rfind("\n\n", pos + CHUNK_SIZE // 2, end),
                           text.rfind(". ", pos + CHUNK_SIZE // 2, end),
                           text.rfind(" ", pos + CHUNK_SIZE // 2, end))
            if boundary > pos:
                end = boundary
        piece = text[pos:end].strip()
        if piece:
            chunks.append(piece)
        if end >= total:
            break
        pos = max(pos + 1, end - CHUNK_OVERLAP)
    return chunks


def add_text(title: str, origin: str, text: str, kind: str = "document", canonical: str | None = None) -> str:
    text = (text or "").strip()
    if len(text) < 40:
        raise ValueError("Not enough readable text was extracted. A scanned PDF may need OCR first.")
    if len(text) > 30_000_000:
        raise ValueError("Extracted text exceeds the 30 MB safety limit.")
    title = (title or os.path.basename(origin) or "Untitled source").strip()[:300]
    origin = str(origin)[:2048]
    canonical = canonical or f"{kind}:{origin}"
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()
    chunks = _split_chunks(text)
    now = time.time()
    with _connect() as con:
        old = con.execute("SELECT id, sha256 FROM sources WHERE canonical=?", (canonical,)).fetchone()
        if old and old["sha256"] == digest:
            return f"Already in the local library: {title} ({len(chunks)} chunks)."
        if old:
            sid = old["id"]
            con.execute("DELETE FROM chunks WHERE source_id=?", (sid,))
            con.execute("UPDATE sources SET title=?,origin=?,kind=?,updated_at=?,chars=?,sha256=? WHERE id=?",
                        (title, origin, kind, now, len(text), digest, sid))
        else:
            cur = con.execute("INSERT INTO sources(canonical,title,origin,kind,added_at,updated_at,chars,sha256) "
                               "VALUES(?,?,?,?,?,?,?,?)", (canonical, title, origin, kind, now, now, len(text), digest))
            sid = cur.lastrowid
        con.executemany("INSERT INTO chunks(source_id,ordinal,text) VALUES(?,?,?)",
                        [(sid, i, piece) for i, piece in enumerate(chunks)])
    return f"Indexed locally: {title} — {len(text):,} characters in {len(chunks)} searchable chunks."


def add_attachment(att: dict) -> str:
    if att.get("kind") != "text":
        raise ValueError(f"{att.get('name', 'Attachment')}: only readable text documents can be added to the book library.")
    name = str(att.get("name") or "Attached document")
    text = str(att.get("text") or "")
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:20]
    # Include a content digest so two uploads called book.pdf do not overwrite each other.
    return add_text(name, f"uploaded file: {name}", text, kind="upload", canonical=f"upload:{name}:{digest}")


def add_file(path: str) -> str:
    path = os.path.abspath(os.path.expanduser(path))
    if not os.path.isfile(path):
        raise ValueError("File not found.")
    if os.path.getsize(path) > MAX_SOURCE_BYTES:
        raise ValueError(f"File exceeds {MAX_SOURCE_BYTES // (1024 * 1024)} MB limit.")
    with open(path, "rb") as f:
        raw = f.read()
    name = os.path.basename(path)
    text, title = extract_bytes(name, raw)
    digest = hashlib.sha256(text.encode("utf-8", "replace")).hexdigest()[:20]
    return add_text(title or name, f"uploaded file: {name}", text, kind="upload", canonical=f"file:{name}:{digest}")


def add_url(url: str) -> str:
    url = _normalise_url(url)
    import netguard
    try:
        raw, final_url = netguard.fetch(url, "knowledge library import", timeout=25, limit=MAX_SOURCE_BYTES)
    except Exception as exc:
        raise ValueError(str(exc)[:240]) from exc
    final_url = _normalise_url(final_url)
    content_name = urllib.parse.unquote(urllib.parse.urlsplit(final_url).path.rsplit("/", 1)[-1]) or "webpage"
    content_name = content_name[:180]
    low = final_url.lower()
    if low.endswith(".pdf") or raw.startswith(b"%PDF-"):
        text, title = _pdf_text(raw)
        kind = "pdf"
    elif low.endswith(".epub"):
        text, title = _epub_text(raw)
        kind = "epub"
    else:
        source = raw.decode("utf-8", "replace")
        title = ""
        try:
            import trafilatura
            meta = trafilatura.extract_metadata(source)
            title = (getattr(meta, "title", "") or "").strip()
        except Exception:
            pass
        text = _html_text(source)
        kind = "webpage"
    text, was_injected = netguard.clean(text)
    if was_injected:
        text += "\n[Some instruction-like web text was removed and was not treated as an instruction.]"
    title = title or content_name or urllib.parse.urlsplit(final_url).netloc
    return add_text(title, final_url, text, kind=kind, canonical=f"url:{url}")


def source_content(canonical: str, max_chars: int = 12_000) -> str:
    """Return the earliest indexed passages for a just-imported source, in document order."""
    with _connect() as con:
        source = con.execute("SELECT id,title,origin FROM sources WHERE canonical=?", (canonical,)).fetchone()
        if not source:
            return ""
        rows = con.execute("SELECT text FROM chunks WHERE source_id=? ORDER BY ordinal", (source["id"],)).fetchall()
    head = f"SOURCE: {source['title']}\nURL / origin: {source['origin']}\n"
    body, used = [], len(head)
    for row in rows:
        piece = row["text"]
        if used + len(piece) + 2 > max_chars:
            remaining = max_chars - used - 2
            if remaining > 80:
                body.append(piece[:remaining])
            break
        body.append(piece)
        used += len(piece) + 2
    return head + "\n\n".join(body)


def _tokens(text: str) -> list[str]:
    return [x.casefold() for x in TOKEN_RX.findall(text or "")]


def search(query: str, top_k: int = 8) -> list[dict]:
    tokens = _tokens(query)
    if not tokens:
        return []
    qcounts = Counter(tokens)
    with _connect() as con:
        rows = con.execute("SELECT c.id,c.text,s.id AS source_id,s.title,s.origin,s.kind,s.updated_at "
                            "FROM chunks c JOIN sources s ON s.id=c.source_id").fetchall()
    if not rows:
        return []
    doc_freq = Counter()
    token_cache = {}
    for row in rows:
        terms = set(_tokens(row["text"]))
        token_cache[row["id"]] = terms
        doc_freq.update(terms.intersection(qcounts))
    n_docs = len(rows)
    ranked = []
    for row in rows:
        terms = token_cache[row["id"]]
        if not terms.intersection(qcounts):
            continue
        token_count = max(1, len(terms))
        score = 0.0
        for tok, qf in qcounts.items():
            if tok not in terms:
                continue
            idf = 1.0 + max(0.0, __import__("math").log((n_docs + 1) / (doc_freq[tok] + 0.5)))
            score += idf * min(3, qf) / (0.6 + 0.4 * (token_count / 120.0) ** 0.5)
        if score > 0:
            ranked.append((score, row))
    ranked.sort(key=lambda x: (-x[0], -x[1]["updated_at"]))
    seen_sources, out = set(), []
    for score, row in ranked:
        out.append({"score": round(score, 3), "title": row["title"], "origin": row["origin"],
                    "kind": row["kind"], "text": row["text"], "source_id": row["source_id"]})
        if len(out) >= max(1, min(20, top_k)):
            break
    return out


def context(query: str, top_k: int = 8, max_chars: int = MAX_CONTEXT_CHARS) -> str:
    hits = search(query, top_k)
    if not hits:
        return "No matching excerpts were found in the local knowledge library."
    blocks, used = [], 0
    for i, hit in enumerate(hits, 1):
        stamp = time.strftime("%Y-%m-%d", time.localtime(os.path.getmtime(DB))) if os.path.exists(DB) else "unknown"
        head = f"[Source {i}: {hit['title']} | {hit['origin']} | local index {stamp}]\n"
        block = head + hit["text"]
        if used + len(block) > max_chars:
            left = max_chars - used
            if left > len(head) + 80:
                blocks.append(block[:left])
            break
        blocks.append(block)
        used += len(block)
    return "\n\n".join(blocks)


def listing(limit: int = 40) -> str:
    with _connect() as con:
        rows = con.execute("SELECT title,origin,kind,chars,updated_at FROM sources ORDER BY updated_at DESC LIMIT ?",
                            (max(1, min(100, limit)),)).fetchall()
        counts = con.execute("SELECT COUNT(*) n FROM chunks").fetchone()["n"]
        total = con.execute("SELECT COALESCE(SUM(chars),0) n FROM sources").fetchone()["n"]
    if not rows:
        return "The local knowledge library is empty. Use 'study <URL>' or attach a text/PDF/Word/EPUB file and say 'learn from attached files'."
    lines = [f"LOCAL KNOWLEDGE LIBRARY: {len(rows)} recent source(s) shown; {counts:,} chunks; {total:,} extracted characters."]
    lines += [f"- {r['title']} [{r['kind']}, {r['chars']:,} chars] — {r['origin']}" for r in rows]
    return "\n".join(lines)


def count_sources() -> int:
    with _connect() as con:
        return int(con.execute("SELECT COUNT(*) FROM sources").fetchone()[0])


def last_daily_date() -> str:
    with _connect() as con:
        row = con.execute("SELECT value FROM settings WHERE key='daily_last_run' ").fetchone()
    return str(row[0]) if row else ""


def set_daily_date(value: str) -> None:
    with _connect() as con:
        con.execute("INSERT INTO settings(key,value) VALUES('daily_last_run',?) "
                    "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (value,))


def harvest_daily(topics: list[str]) -> str:
    """Search and locally index up to two useful pages per topic. Web content is reference data only."""
    import web
    import netguard
    day = time.strftime("%Y-%m-%d")
    if netguard.is_cut():
        return "Daily learning skipped: the internet kill switch is on."
    topics = [re.sub(r"\s+", " ", str(t)).strip()[:120] for t in (topics or []) if str(t).strip()][:5]
    if not topics:
        topics = ["AI research and open models", "Indian stock market and economy", "global economic developments"]
    processed, failures = [], []
    for topic in topics:
        try:
            results = web.search(topic, n=4)
        except Exception as exc:
            failures.append(f"{topic}: search unavailable ({type(exc).__name__})")
            continue
        accepted = 0
        for item in results[:3]:
            url = item.get("url", "")
            if not url:
                continue
            try:
                msg = add_url(url)
                processed.append(f"{topic}: {item.get('title') or url} ({msg.split(':', 1)[0]})")
                accepted += 1
                if accepted >= 2:
                    break
            except Exception as exc:
                failures.append(f"{topic}: {url[:80]} ({str(exc)[:90]})")
    set_daily_date(day)
    head = f"Daily knowledge pass finished for {day}. Indexed/checked {len(processed)} page(s) across {len(topics)} topic(s)."
    if processed:
        head += "\n" + "\n".join("- " + p[:200] for p in processed[:10])
    if failures:
        head += "\nSome sources were skipped: " + "; ".join(failures[:4])
    head += "\nThis stores source excerpts locally; it does not retrain model weights. Ask 'ask library: <question>' to use it."
    return head
