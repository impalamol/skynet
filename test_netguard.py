"""Offline regression tests for outbound-network policy and pre-follow redirect checks."""
import os
import socket
import tempfile
from unittest.mock import patch

import urllib.request
import netguard

_tmp = tempfile.mkdtemp(prefix="skynet_netguard_")
_old_domains = netguard.DOMAINS_FILE
_old_log = netguard.LOG
netguard.LOG = os.path.join(_tmp, "web_log.txt")
netguard.DOMAINS_FILE = os.path.join(_tmp, "allowed_domains.txt")
fails = 0


def _domains(value):
    with open(netguard.DOMAINS_FILE, "w", encoding="utf-8") as f:
        f.write(value)


def _public_dns(host, *args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("8.8.8.8", 0))]


def _private_dns(host, *args, **kwargs):
    return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.1.10", 0))]


def check(name, condition, detail=""):
    global fails
    fails += not bool(condition)
    print(("PASS " if condition else "FAIL ") + name + (f" -> {detail}" if detail else ""))


try:
    netguard.cut(False)
    _domains("*\n")
    with patch("socket.getaddrinfo", side_effect=_public_dns):
        check("1 public hostname allowed in wildcard mode", netguard.allowed("https://example.test/page"))
    check("2 loopback IP blocked", not netguard.allowed("http://127.0.0.1:11434/api/tags"))
    check("3 RFC1918 address blocked", not netguard.allowed("http://192.168.1.1/"))
    check("4 local hostname blocked", not netguard.allowed("http://router.local/"))

    _domains("example.com\n")
    with patch("socket.getaddrinfo", side_effect=_public_dns):
        check("5 exact allowlisted domain allowed", netguard.allowed("https://example.com/page"))
        check("6 subdomain allowlisted", netguard.allowed("https://docs.example.com/guide"))
        check("7 lookalike domain rejected", not netguard.allowed("https://evil-example.com/"))
    with patch("socket.getaddrinfo", side_effect=_private_dns):
        check("8 allowlisted host resolving to private IP blocked", not netguard.allowed("https://example.com/"))

    _domains("example.com\n")
    handler = netguard._SafeRedirectHandler()
    with patch("socket.getaddrinfo", side_effect=_public_dns):
        req = urllib.request.Request("https://example.com/start")
        redirect = handler.redirect_request(req, None, 302, "Found", {}, "https://docs.example.com/next")
        check("9 safe allowlisted redirect accepted", isinstance(redirect, urllib.request.Request))
    try:
        handler.redirect_request(urllib.request.Request("https://example.com/start"), None, 302,
                                "Found", {}, "http://127.0.0.1:11434/api/tags")
        blocked = False
    except netguard.Blocked:
        blocked = True
    check("10 private redirect blocked before follow", blocked)

    _domains("*\n")
    netguard.cut(True)
    try:
        handler.redirect_request(urllib.request.Request("https://example.com/start"), None, 302,
                                "Found", {}, "https://example.com/next")
        blocked = False
    except netguard.Blocked:
        blocked = True
    check("11 internet kill switch blocks redirects", blocked)
finally:
    netguard.cut(False)
    netguard.DOMAINS_FILE = _old_domains
    netguard.LOG = _old_log
    try:
        os.remove(os.path.join(_tmp, "allowed_domains.txt"))
        os.rmdir(_tmp)
    except OSError:
        pass

print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
if fails:
    raise SystemExit(1)
