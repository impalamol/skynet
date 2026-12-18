"""Offline tests for the source library, market analog scanner and local ComfyUI workflow adapter."""
import io
import json
import math
import os
import tempfile
import time
import zipfile
from pathlib import Path
from unittest.mock import patch

import knowledge_library
import creator
import market_patterns
import marketdata

fails = 0

def check(name, condition, detail=""):
    global fails
    fails += not bool(condition)
    print(("PASS " if condition else "FAIL ") + name + (f" -> {detail}" if detail else ""))


def _expect_error(fn):
    try:
        fn()
    except Exception as e:
        return e
    return RuntimeError("No error raised")

_tmp = tempfile.mkdtemp(prefix="skynet_capabilities_")
old_db, old_market_state = knowledge_library.DB, market_patterns.STATE
knowledge_library.DB = os.path.join(_tmp, "library.db")
market_patterns.STATE = Path(_tmp) / "market_patterns.json"

try:
    # Local source ingestion and relevance search.
    text = ("A market pattern describes a repeatable arrangement of price momentum, volatility and volume. "
            "Historical analogs are compared with the current market state, then their later outcomes are measured. "
            "Predictions remain uncertain and must be scored against actual future price changes.\n\n") * 5
    msg = knowledge_library.add_text("Market pattern guide", "uploaded file: pattern-guide.txt", text,
                                     canonical="upload:pattern-guide.txt")
    check("1 source was chunked into the local library", "Indexed locally" in msg and "chunks" in msg, msg)
    hits = knowledge_library.search("historical analogs volatility volume outcomes")
    check("2 lexical search retrieves a relevant passage", bool(hits) and "Historical analogs" in hits[0]["text"])
    ctx = knowledge_library.context("market pattern outcome")
    check("3 retrieval context includes source provenance", "pattern-guide.txt" in ctx and "Market pattern guide" in ctx)
    same = knowledge_library.add_text("Market pattern guide", "uploaded file: pattern-guide.txt", text,
                                      canonical="upload:pattern-guide.txt")
    check("4 duplicate content is detected", "Already in the local library" in same)
    start_sources = knowledge_library.count_sources()
    upload_a = knowledge_library.add_attachment({"kind": "text", "name": "same book.pdf", "text": text})
    upload_b = knowledge_library.add_attachment({"kind": "text", "name": "same book.pdf", "text": text.replace("Historical", "Different")})
    check("5 same-named uploads with different contents remain separate", "Indexed locally" in upload_a and
          "Indexed locally" in upload_b and knowledge_library.count_sources() == start_sources + 2)

    # EPUB extraction works without third-party EPUB packages.
    epub = io.BytesIO()
    with zipfile.ZipFile(epub, "w") as z:
        z.writestr("META-INF/container.xml", '<container><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>')
        z.writestr("OEBPS/book.opf", '<package><metadata><title>Test Book</title></metadata></package>')
        z.writestr("OEBPS/chapter1.xhtml", '<html><body><h1>Chapter One</h1><p>This book explains self learning and prediction with evidence and careful evaluation repeated many times.</p></body></html>')
    body, title = knowledge_library.extract_bytes("test.epub", epub.getvalue())
    check("6 EPUB chapter text and title are extracted", "self learning" in body and title == "Test Book", title)

    # Network import path is mocked: tests don't access the internet.
    html_doc = ("<html><head><title>Local Test Blog</title></head><body><article>" +
                "This blog explains how to learn from market evidence, recognize patterns, compare predictions, " * 12 +
                "</article></body></html>").encode()
    with patch("netguard.fetch", return_value=(html_doc, "https://example.test/article")):
        msg = knowledge_library.add_url("https://example.test/article")
    check("7 URL ingestion works through the guarded-fetch boundary", "Indexed locally" in msg)
    check("8 URL source content is available", "Local Test Blog" in knowledge_library.source_content("url:https://example.test/article"))

    # ComfyUI workflow construction and explicit video prompt handling.
    graph = creator._image_workflow("a red fox", "blurry", 512, 640, 20, 123, "test.safetensors")
    check("9 local image graph wires the prompt and checkpoint", graph["2"]["inputs"]["text"] == "a red fox" and
          graph["1"]["inputs"]["ckpt_name"] == "test.safetensors")
    video = {"1": {"class_type": "CLIPTextEncode", "inputs": {"text": "{{PROMPT}}", "clip": ["2", 1]}},
             "2": {"class_type": "EmptyLatentImage", "inputs": {"seed": 5}}}
    patched = creator._insert_prompt(video, "camera pans across a misty forest")
    check("10 video workflow prompt placeholder is replaced", patched["1"]["inputs"]["text"] == "camera pans across a misty forest")
    check("11 video seed is randomized", patched["2"]["inputs"]["seed"] != 5)
    check("12 missing video workflow produces an actionable setup message",
          "Save (API format)" in str(_expect_error(lambda: creator._load_video_workflow(os.path.join(_tmp, "missing.json")))))

    # Historical analog scan with synthetic candles; no live data is used.
    candles = []
    price = 100.0
    start = int(time.time() * 1000) - 400 * 86_400_000
    for i in range(350):
        close = 100 + i * 0.04 + 2.8 * math.sin(i / 5.2) + 1.2 * math.sin(i / 13.0)
        prev = candles[-1]["close"] if candles else close - 0.15
        high = max(prev, close) + 0.4 + abs(math.sin(i)) * 0.3
        low = min(prev, close) - 0.4 - abs(math.cos(i)) * 0.3
        candles.append({"time": start + i * 86_400_000, "open": prev, "high": high, "low": low,
                        "close": close, "volume": 1000 + (i % 25) * 70})
    with patch.object(marketdata, "get", return_value=("^NSEI (Synthetic NIFTY)", candles, "INR", "india", "Synthetic test data; no live feed.")):
        report = market_patterns.report("nifty", "1d")
        # Seed only already-resolved historical forecast outcomes and verify that later forecasts use
        # a small, explicitly reported learned prior rather than pretending to learn model weights.
        saved = market_patterns._load()
        for i in range(30):
            actual = ("UP", "DOWN", "SIDEWAYS")[i % 3] if i % 5 else "SIDEWAYS"
            predicted = ("UP", "DOWN", "SIDEWAYS")[(i + 1) % 3]
            saved.setdefault("forecasts", []).append({"asset": "nifty", "interval": "1d", "ts": start + i * 86_400_000,
                "price": 100, "forecast": predicted, "outcome": actual, "correct": predicted == actual})
        market_patterns._save(saved)
        learned_report = market_patterns.report("nifty", "1d")
    check("13 market scan reports objective current indicators", "RSI(14)" in report and "EMA20/EMA50" in report)
    check("14 market scan labels data as a historical, uncertain analysis", "historical analog" in report.lower() and "not financial advice" in report.lower())
    check("15 market scan learns conservatively from resolved prior outcomes", "Adaptive learning:" in learned_report and "prior weight=" in learned_report)
    check("16 market scan reports uncertainty intervals", "Wilson intervals" in learned_report)

    # Image generation orchestration passes the prompt through a mocked backend and writes no files.
    call = {}
    with patch.object(creator, "_checkpoint", return_value="dummy.safetensors"), \
         patch.object(creator, "_submit_wait_save", side_effect=lambda base, wf, stem, timeout: call.update({"wf": wf}) or ["generated_content/test.png"]):
        result = creator.generate_image("a detailed red fox", width=300, height=700, steps=99)
    check("17 image request is clamped to safe dimensions and step count", call["wf"]["4"]["inputs"]["width"] == 256 and
          call["wf"]["4"]["inputs"]["height"] == 640 and call["wf"]["5"]["inputs"]["steps"] == 35)
    check("18 image result reports local output", "generated_content/test.png" in result and "Saved locally" in result)
finally:
    knowledge_library.DB = old_db
    market_patterns.STATE = old_market_state

import shutil
shutil.rmtree(_tmp, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
if fails:
    raise SystemExit(1)


def _expect_error(fn):
    try:
        fn()
    except Exception as e:
        return e
    return RuntimeError("No error raised")
