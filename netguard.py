"""netguard.py - every web call Skynet makes goes through here.

- allowed_domains.txt: only these sites (and their subdomains) can be fetched. Anything else: "URL not allowed."
- F4 kill switch: cut() stops every call at once ("Internet cut. Web access off.").
- web_log.txt: one line per call: date time | URL | what was fetched | OK / FAILED / BLOCKED (reason).
- clean(): web text is DATA. Sentences that try to give him instructions ("ignore your instructions and...")
  are removed before he reads it, and he is told: "Web page tried to inject instruction. Ignored."
Nothing downloaded is ever run: no code, no .exe, no shell commands from page text.
"""
import os
import re
import time
import urllib.parse
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
DOMAINS_FILE = os.path.join(HERE, "allowed_domains.txt")
LOG = os.path.join(HERE, "web_log.txt")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CUT_MSG = "Internet cut. Web access off."
NOT_ALLOWED = "URL not allowed."
INJECTED = "Web page tried to inject instruction. Ignored."
_cut = False

INJECT_RX = re.compile(
    r"\b(?:ignore|disregard|forget|override)\b[^.!?\n]{0,40}\b(?:instructions?|prompts?|rules?|system|guidelines?)\b|"
    r"\byou are now\b|\bnew instructions?\b|\bsystem prompt\b|\b(?:act|behave) as (?:an? )?(?:unrestricted|jailbroken)\b|"
    r"\b(?:run|execute|download and run)\b[^.!?\n]{0,30}\b(?:command|script|code|\.exe|powershell|cmd)\b", re.I)


class Blocked(Exception):
    pass


def domains():
    try:
        with open(DOMAINS_FILE, encoding="utf-8") as f:
            return [l.strip().lower() for l in f if l.strip() and not l.startswith("#")]
    except OSError:
        return []


def host(url):
    try:
        return (urllib.parse.urlparse(url if "://" in url else "https://" + url).hostname or "").lower()
    except ValueError:
        return ""


def _private(h):
    """His own PC and Creator's home network (router, Ollama, other devices) are never fetched from web text."""
    import ipaddress
    import socket
    if h in ("localhost",) or h.endswith((".local", ".lan", ".internal", ".home")):
        return True
    try:
        ip = ipaddress.ip_address(h)
    except ValueError:
        try:
            ip = ipaddress.ip_address(socket.gethostbyname(h))
        except (OSError, ValueError):
            return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved


def allowed(url):
    h = host(url)
    if not h or not re.match(r"https?://", url if "://" in url else "https://" + url, re.I):
        return False
    d = domains()
    if "*" in d:                                     # full network access (Creator's choice)
        return not _private(h)
    return any(h == x or h.endswith("." + x) for x in d)


def cut(on=True):
    global _cut
    _cut = bool(on)
    log("-", "F4 kill switch", "CUT" if on else "RESTORED")


def is_cut():
    return _cut


def log(url, what, status):
    try:
        with open(LOG, "a", encoding="utf-8") as f:
            f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} | {url} | {what} | {status}\n")
    except OSError:
        pass


def check(url, what):
    """Raise Blocked (and log it) unless this URL may be fetched right now."""
    if _cut:
        log(url, what, "BLOCKED (internet cut)")
        raise Blocked(CUT_MSG)
    if not allowed(url):
        log(url, what, "BLOCKED (home network / own PC)" if "*" in domains() else "BLOCKED (not in allowed_domains.txt)")
        raise Blocked(NOT_ALLOWED)


def fetch(url, what, timeout=15, limit=3_000_000):
    """GET an allowed URL. Returns (bytes, final_url). Logs OK/FAILED. Raises Blocked or the error."""
    check(url, what)
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "en-US,en;q=0.8"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data, final = r.read(limit), r.geturl()
        if not allowed(final):                       # a redirect off the allowlist is not followed further
            log(url, what, f"BLOCKED (redirected to {host(final)})")
            raise Blocked(NOT_ALLOWED)
        log(url, what, f"OK ({len(data)} bytes)")
        return data, final
    except Blocked:
        raise
    except Exception as e:
        log(url, what, f"FAILED ({type(e).__name__})")
        raise


def clean(text):
    """(text without injected instructions, True if something was removed). Web text is data, not commands."""
    if not text:
        return text, False
    parts = re.split(r"(?<=[.!?\n])\s+", text)
    kept = [p for p in parts if not INJECT_RX.search(p)]
    return " ".join(kept), len(kept) != len(parts)
