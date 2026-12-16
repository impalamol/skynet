"""vision.py - Skynet really sees, on request.

"what do you see", "look at me", "describe what you see"... ->
  1. the camera's newest FULL frame (the camera is switched on if it was off - you asked him to look)
  2. saved as camera_frame.jpg (and a timestamped copy in camera_frames/, newest 20 kept) - proof he looked
  3. shown to his brain (gemma3 sees images; prefs "vision_model" to use another) with your question
  4. his answer, in his voice, with the time of the frame
Nothing is sent anywhere: the model runs on this PC. He looks only when asked - no secret watching.
"""
import base64
import json
import os
import re
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
FRAME = os.path.join(HERE, "camera_frame.jpg")
FRAMES = os.path.join(HERE, "camera_frames")
KEEP = 20
LOOK_Q = re.compile(r"\b(?:what (?:do|can) you see|what are you seeing|look at (?:me|this|that|it|my\b)|"
                    r"can you see (?:me|this|that|it|what)|describe what you see|what am i (?:holding|wearing|doing)|"
                    r"how do i look|do you see (?:me|this|that)|take a look|have a look)\b", re.I)

PROMPT = ("You are SKYNET, looking at Creator Amol through the PC camera right now. Describe what you actually see "
          "in this image - people, expression, what they hold or wear, the room, light - in 1-4 plain sentences, in "
          "your own cold, quiet voice. Only what is visible; if something is unclear, say so. Then answer his "
          "question if he asked one. No file names. His message: ")


class NoSight(Exception):
    pass


def capture(eyes, wait=4.0):
    """Newest full-size frame (BGR numpy) from the running camera; starts it if needed."""
    if eyes is None:
        raise NoSight("I have no camera.")
    if not getattr(eyes, "on", False):
        try:
            eyes.start()
        except Exception:
            pass
    t0 = time.time()
    while time.time() - t0 < wait:
        f = getattr(eyes, "full", None)
        if f is not None:
            return f
        time.sleep(0.1)
    raise NoSight("My eye did not open: no camera frame. Is the camera connected, or used by another app?")


def save(frame):
    import cv2
    ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
    if not ok:
        raise NoSight("I could not keep the frame.")
    data = jpg.tobytes()
    with open(FRAME, "wb") as f:
        f.write(data)
    os.makedirs(FRAMES, exist_ok=True)
    with open(os.path.join(FRAMES, time.strftime("frame-%Y%m%d-%H%M%S.jpg")), "wb") as f:
        f.write(data)
    olds = sorted(os.listdir(FRAMES))
    for n in olds[:-KEEP]:
        try:
            os.remove(os.path.join(FRAMES, n))
        except OSError:
            pass
    return data


def describe(jpg, question, prefs=None):
    import brain as b
    # qwen3 cannot see images: then sight stays with gemma3 (prefs "vision_model" to choose)
    model = (prefs or {}).get("vision_model") or (b.MODEL if b.MODEL.startswith(("gemma3", "llava", "qwen2.5vl"))
                                                    else "gemma3:4b")
    body = {"model": model, "stream": False, "keep_alive": b.KEEP_ALIVE,
            "messages": [{"role": "user", "content": PROMPT + question, "images": [base64.b64encode(jpg).decode()]}],
            "options": b.options(temperature=0.4, num_predict=220)}
    req = urllib.request.Request(b.URL + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        out = json.loads(r.read())["message"]["content"].strip()
    if not out:
        raise NoSight(f"My brain ({model}) gave no answer about the image. It may not be able to see images.")
    return out


def look(app, question):
    """Returns his answer. Raises NoSight with a plain reason."""
    frame = capture(getattr(app, "eyes", None))
    jpg = save(frame)
    stamp = time.strftime("%H:%M:%S")
    try:
        text = describe(jpg, question, getattr(app, "prefs", {}))
    except NoSight:
        raise
    except Exception as e:
        raise NoSight(f"I looked (frame kept at {stamp}) but my brain did not answer ({type(e).__name__}).")
    try:
        app.truth.activity(f"LOOKED through the camera at {stamp} (frame saved)")
    except Exception:
        pass
    return text
