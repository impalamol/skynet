"""Tests for deepmem (memory by meaning + sleep), vision (real look + proof frame) and heard_log.
Offline: Ollama replaced by stand-ins; a temp folder is used. Run:  python test_mind.py"""
import json, os, secrets, shutil, tempfile, time, types
import deepmem, vision

tmp = tempfile.mkdtemp(prefix="skynet_mind_")
deepmem.FILE = os.path.join(tmp, "deepmem.enc")
deepmem.HERE = tmp
vision.FRAME, vision.FRAMES = os.path.join(tmp, "camera_frame.jpg"), os.path.join(tmp, "camera_frames")
fails = 0
def check(name, ok, got=""):
    global fails; fails += not ok
    print(("PASS " if ok else "FAIL ") + name + (f"\n       -> {got}" if got else ""))

day = 86400
now = time.time()
chats = [{"messages": [
    {"who": "AMOL", "text": "I wrote a Marathi song for my wife, Majhiya Priyala Preet Kalena", "ts": now - 2 * day},
    {"who": "SKYNET", "text": "A love song. Release it on Friday.", "ts": now - 2 * day + 5},
    {"who": "AMOL", "text": "My GPU is a 4 GB card, the model loads slowly", "ts": now - 1 * day},
    {"who": "SKYNET", "text": "Then a 4B model is your ceiling.", "ts": now - 1 * day + 5}]}]
app = types.SimpleNamespace(journal=types.SimpleNamespace(chats=chats))

# keyword mode (no embedding model)
s = deepmem.Store(); s.key = secrets.token_bytes(32); s.checked_model = time.time(); s.model = None
s.refresh(app)
check("1  chats indexed", len([i for i in s.items if i["kind"] == "chat"]) == 2, len(s.items))
hit = s.search("what about the song for my wife?")
check("2  word recall finds the song chat", hit and "Majhiya" in hit[0]["text"], hit and hit[0]["text"][:60])
raw = open(deepmem.FILE, "rb").read()
check("3  stored encrypted (no readable text on disk)", b"Majhiya" not in raw and b"wife" not in raw)
s2 = deepmem.Store(); s2.key = s.key; s2.ensure()
check("4  reopens with the same key", len(s2.items) == len(s.items))
s3 = deepmem.Store(); s3.key = secrets.token_bytes(32); s3.ensure()
check("5  another key reads nothing", s3.items == [])

# meaning mode: fake embeddings where 'love/wife/song' and 'gpu/graphics card' are close
def fake_embed(texts, query=False):
    out = []
    for t in texts:
        t = t.lower()
        out.append([1.0 if any(w in t for w in ("song", "wife", "love", "romantic")) else 0.0,
                    1.0 if any(w in t for w in ("gpu", "graphics", "vram", "card")) else 0.0, 0.1])
    return out
m = deepmem.Store(); m.key = secrets.token_bytes(32); m.checked_model = time.time(); m.model = "nomic-embed-text"
m.embed = fake_embed
deepmem.FILE = os.path.join(tmp, "deepmem2.enc")
m.refresh(app)
h = m.search("that romantic track I made")        # no shared words with the chat
check("6  recall by MEANING (no shared words): 'romantic track' -> the wife song", h and "Majhiya" in h[0]["text"],
      h and h[0]["text"][:60])
h = m.search("how much vram does my graphics hardware have")
check("7  'graphics hardware' -> the 4 GB GPU chat", h and "GPU" in h[0]["text"], h and h[0]["text"][:60])

# sleep: yesterday becomes a memory, once
core = types.SimpleNamespace(_json=lambda sys_, text, max_tokens=300: {"summary": "We talked about the slow GPU; Amol is weighing a bigger model."})
said = m.sleep(app, core)
check("8  sleep summarizes the latest past day", "GPU" in said, said)
check("9  ...and it becomes a memory ('Yesterday')", "GPU" in m.yesterday() or any(i["kind"] == "day" for i in m.items))
check("10 the same day is not summarized twice", m.sleep(app, core) in ("", None) or "GPU" not in m.sleep(app, core))

# vision: real frame -> file -> brain (stand-in)
import numpy as np
frame = (np.random.rand(480, 640, 3) * 255).astype("uint8")
eyes = types.SimpleNamespace(on=True, full=frame, start=lambda: None)
vision.describe = lambda jpg, q, prefs=None: f"I see a person in a dim room. ({len(jpg)} bytes seen)"
vapp = types.SimpleNamespace(eyes=eyes, prefs={}, truth=types.SimpleNamespace(activity=lambda s: None))
ans = vision.look(vapp, "what do you see?")
check("11 'what do you see' -> he looks and answers", ans.startswith("I see a person"), ans)
check("12 proof: camera_frame.jpg + timestamped copy", os.path.getsize(vision.FRAME) > 1000 and len(os.listdir(vision.FRAMES)) == 1)
eyes.full = None; eyes.on = False
try:
    vision.capture(eyes, wait=0.3); r = "looked"
except vision.NoSight as e:
    r = str(e)
check("13 no frame -> honest 'my eye did not open', no invented sight", r.startswith("My eye did not open"), r)
check("14 the questions that trigger a look", all(vision.LOOK_Q.search(q) for q in
      ["what do you see", "look at me", "can you see me?", "what am I holding", "how do I look"]) and
      not vision.LOOK_Q.search("I see what you mean"))

# hearing log
import senses
senses.os.path.dirname = senses.os.path.dirname
p = os.path.join(os.path.dirname(os.path.abspath(senses.__file__)), "heard_log.txt")
before = open(p, encoding="utf-8").read() if os.path.exists(p) else None
senses._heard_log("mr", "whisper-small (local)", "नमस्कार स्कायनेट")
txt = open(p, encoding="utf-8").read()
check("15 what he hears is kept: time | language | engine | words", "| mr | whisper-small (local) | नमस्कार स्कायनेट" in txt)
if before is None:
    os.remove(p)
else:
    open(p, "w", encoding="utf-8").write(before)

shutil.rmtree(tmp, ignore_errors=True)
print("\nALL PASSED" if not fails else f"\n{fails} FAILED")
