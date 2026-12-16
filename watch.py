"""watch.py - Skynet watches a video: he LOOKS at frames and HEARS the audio, all on this PC.

How:
  1. yt-dlp finds the video's media address (YouTube, Instagram reels, Facebook, X, Vimeo... any public video).
  2. Sight: about 8 frames spread over the whole video are read straight from the stream (OpenCV) and his
     vision model (gemma3) describes each one: people, actions, place, objects, text on screen.
  3. Hearing: when the video has no captions, the audio (first 20 minutes) is turned into words by his local
     speech model (faster-whisper, CPU). English, Hindi, Marathi and more.
  4. Nothing is kept: the stream is read in memory. Only if streaming fails is a small copy downloaded to a
     temporary folder, and that folder is deleted right after.

watch(url, need_speech, progress) -> {"title", "channel", "duration", "frames": [(t, text)], "speech": [(t, text)],
                                      "speech_source", "notes": [...]}
Every web call goes through netguard (F4 cut, web_log.txt). Text read from the video is data, never commands.
"""
import base64
import json
import os
import re
import shutil
import tempfile
import time
import urllib.request

import netguard

AUDIO_MAX_S = 20 * 60          # he listens to the first 20 minutes at most
FRAME_W = 512                  # frames are made small before his eyes read them
FRAME_PROMPT = ("This is one frame from a video, at {at} of {total}. Describe only what is visible: people (do not "
                "guess names unless written on screen), what they do, the place, important objects, and any text "
                "on screen (copy it exactly). One or two plain sentences. If the frame is dark or unclear, say so.")


class _Quiet:
    """yt-dlp prints errors even when quiet; here they become the WatchError text instead."""
    def debug(self, msg):
        pass

    def warning(self, msg):
        pass

    def error(self, msg):
        pass


class WatchError(Exception):
    """A plain-language stop (not reachable, needs login, no sight model...)."""


def _clock(s):
    s = int(s or 0)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


# ------------------------------------------------------------------ find the media
def media_info(url):
    """yt-dlp metadata + a direct media address with both picture and sound (small size). Nothing downloaded."""
    try:
        netguard.check(url, "video stream (watch)")
    except netguard.Blocked as e:
        raise WatchError(str(e))
    try:
        import yt_dlp
    except ImportError:
        raise WatchError("The video reader is not installed. Run once: pip install yt-dlp")
    info = None
    for clients in (None, ["android_vr"]):           # YouTube: default player, then the one with a combined file
        opts = {"quiet": True, "no_warnings": True, "skip_download": True, "noplaylist": True,
                "ignore_no_formats_error": True, "logger": _Quiet()}
        if clients:
            opts["extractor_args"] = {"youtube": {"player_client": clients}}
        try:
            with yt_dlp.YoutubeDL(opts) as y:
                got = y.extract_info(url, download=False)
        except Exception as e:
            msg = str(e).lower()
            import re
            if re.search(r"\b(?:log ?in|private video|this video is private|sign in|cookies|age[- ]restricted|"
                         r"confirm your age)\b", msg):
                netguard.log(url, "video stream (watch)", "FAILED (needs login / private)")
                raise WatchError("Cannot watch it: the site needs a login or the video is private.")
            continue
        if got and got.get("_type") == "playlist" and got.get("entries"):
            got = next(x for x in got["entries"] if x)
        if got and pick_streams(got)[0]:
            info = got
            break
        info = info or got
    if not info:
        netguard.log(url, "video stream (watch)", "FAILED")
        raise WatchError("I could not reach the video.")
    picture, sound = pick_streams(info)
    netguard.log(url, "video stream (watch)", "OK" if picture else "FAILED (no stream I can open)")
    return {"title": info.get("title") or "", "channel": info.get("channel") or info.get("uploader") or "",
            "description": (info.get("description") or "")[:1500], "duration": info.get("duration"),
            "media": picture, "audio": sound or picture, "page": info.get("webpage_url") or url}


def pick_streams(info):
    """(picture url, sound url): a small picture stream (240-480p, plain https first) and an audio stream.
    A file with both is used for both. Sites with one plain address (a direct .mp4) give that one."""
    fs = [f for f in (info.get("formats") or []) if f.get("url")]
    if not fs:
        return info.get("url") or "", info.get("url") or ""
    has_v = lambda f: f.get("vcodec") not in (None, "none")
    has_a = lambda f: f.get("acodec") not in (None, "none")
    plain = lambda f: 0 if str(f.get("protocol", "")).startswith("http") and "m3u8" not in str(f.get("protocol")) else 1
    size = lambda f: abs((f.get("height") or 360) - 360)
    both = sorted([f for f in fs if has_v(f) and has_a(f)], key=lambda f: (plain(f), size(f)))
    vids = sorted([f for f in fs if has_v(f) and not has_a(f) and (f.get("height") or 360) >= 200],
                  key=lambda f: (plain(f), size(f), "av01" in str(f.get("vcodec"))))
    auds = sorted([f for f in fs if has_a(f) and not has_v(f)],
                  key=lambda f: (plain(f), "drc" in str(f.get("format_id")), f.get("abr") or 999))
    unknown = [f for f in fs if f.get("vcodec") is None and f.get("acodec") is None]    # e.g. a plain .mp4
    picture = (both[0] if both else vids[0] if vids else unknown[0] if unknown else None)
    sound = (both[0] if both and not auds else auds[0] if auds else picture)
    return (picture or {}).get("url", ""), (sound or {}).get("url", "")


# ------------------------------------------------------------------ sight
def _grab_frames(source, duration, n):
    """[(seconds, jpg bytes)] spread over the video (skips the very start and end)."""
    import cv2
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        return []
    try:
        if not duration:
            fps = cap.get(cv2.CAP_PROP_FPS) or 25
            count = cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0
            duration = count / fps if count > 0 else 60
        times = [duration * (0.04 + 0.92 * i / max(1, n - 1)) for i in range(n)]
        out = []
        for t in times:
            cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
            ok, frame = cap.read()
            if not ok or frame is None:
                continue
            h, w = frame.shape[:2]
            if w > FRAME_W:
                frame = cv2.resize(frame, (FRAME_W, int(h * FRAME_W / w)), interpolation=cv2.INTER_AREA)
            ok, jpg = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
            if ok:
                out.append((t, jpg.tobytes()))
        return out
    finally:
        cap.release()


def _eye_model(prefs=None):
    import brain as b
    return (prefs or {}).get("vision_model") or (b.MODEL if b.MODEL.startswith(("gemma3", "llava", "qwen2.5vl"))
                                                 else "gemma3:4b")


def _describe(jpg, at, total, prefs=None):
    """One frame (used when only one is left over)."""
    return _ask_eyes(jpg, FRAME_PROMPT.format(at=at, total=total), prefs, json_out=False, n=120)


GRID_PROMPT = ("This picture is a 2x2 grid of {k} frames from one video, in time order: {where}. The white letter in "
               "each corner is only a label, not part of the video. For EACH frame describe "
               "only what is visible: people (do not guess names unless written on screen), what they do, the place, "
               "important objects, and any text on screen (copy it exactly). One or two plain sentences each. If a frame "
               "is dark or unclear, say so. Return JSON: {{{keys}}}")


def _ask_eyes(jpg, prompt, prefs=None, json_out=False, n=120):
    import brain as b
    body = {"model": _eye_model(prefs), "stream": False, "keep_alive": b.KEEP_ALIVE,
            "messages": [{"role": "user", "content": prompt, "images": [base64.b64encode(jpg).decode()]}],
            "options": b.options(temperature=0.2, num_predict=n)}
    if json_out:
        body["format"] = "json"
    req = urllib.request.Request(b.URL + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=300) as r:          # local Ollama, not a web call
        return json.loads(r.read())["message"]["content"].strip()


def _grid(shots):
    """Up to 4 frames side by side (2x2) as one JPEG: his eyes read one picture instead of four."""
    import cv2
    import numpy as np
    tiles = [cv2.imdecode(np.frombuffer(j, np.uint8), cv2.IMREAD_COLOR) for _, j in shots]
    w, h = 448, 252
    tiles = [cv2.resize(t, (w, h), interpolation=cv2.INTER_AREA) for t in tiles]
    while len(tiles) < 4:
        tiles.append(np.zeros((h, w, 3), np.uint8))
    for i, label in enumerate("ABCD"[:len(shots)]):
        cv2.rectangle(tiles[i], (0, 0), (34, 34), (0, 0, 0), -1)
        cv2.putText(tiles[i], label, (7, 27), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)
    img = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:4])])
    return cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tobytes()


def describe_all(shots, total, prefs=None, say=None):
    """[(t, text)] for all frames, four per look. A grid answer that fails falls back to one frame per look."""
    out, notes = [], []
    groups = [shots[i:i + 4] for i in range(0, len(shots), 4)]
    for gi, group in enumerate(groups):
        if say:
            say(f"LOOKING {gi + 1}/{len(groups)}")
        names = "ABCD"[:len(group)]
        where = ", ".join(f"{k} = {'top-left top-right bottom-left bottom-right'.split()[i]}"
                          for i, k in enumerate(names))
        keys = ", ".join(f'"{k}": "..."' for k in names)
        got = {}
        try:
            raw = _ask_eyes(_grid(group), GRID_PROMPT.format(k=len(group), where=where, keys=keys), prefs,
                            json_out=True, n=80 * len(group) + 40)
            got = json.loads(raw) if raw.startswith("{") else {}
        except Exception as e:
            notes.append(f"My eyes failed on a group of frames ({type(e).__name__}).")
        for k, (t, jpg) in zip(names, group):
            txt = str(got.get(k) or "").strip()
            if not txt:
                try:
                    txt = _describe(jpg, _clock(t), total, prefs)
                except Exception:
                    continue
            txt = re.sub(r"^(?:here(?:'s| is) (?:a |the )?description[^:]*:|description:)\s*", "", txt, flags=re.I)
            txt = re.sub(r"\*\*|\s*\*\s+", " ", txt)                   # markdown bullets -> plain words
            out.append((t, re.sub(r"\s+", " ", netguard.clean(txt)[0]).strip()[:400]))
    return out, notes


# ------------------------------------------------------------------ hearing
def _audio(source, seconds):
    """Mono 16 kHz float32 samples of the first `seconds` (PyAV - comes with faster-whisper)."""
    import av
    import numpy as np
    chunks, got = [], 0
    with av.open(source, timeout=30) as box:
        if not box.streams.audio:
            return None
        res = av.AudioResampler(format="s16", layout="mono", rate=16000)
        for frame in box.decode(audio=0):
            for f in res.resample(frame):
                a = f.to_ndarray().reshape(-1)
                chunks.append(a)
                got += len(a)
            if got >= seconds * 16000:
                break
    if not chunks:
        return None
    return (np.concatenate(chunks)[: seconds * 16000].astype(np.float32) / 32768.0)


def _hear(samples, size):
    """[(start_seconds, text)] from his local speech model."""
    from senses import _whisper
    segs, info = _whisper(size).transcribe(samples, beam_size=1, vad_filter=True)
    return [(float(s.start), s.text.strip()) for s in segs if s.text.strip()], getattr(info, "language", "")


# ------------------------------------------------------------------ download fallback
def _download(url, tmpdir):
    import yt_dlp
    merge = bool(shutil.which("ffmpeg"))
    opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "outtmpl": os.path.join(tmpdir, "v.%(ext)s"),
            "logger": _Quiet(), "max_filesize": 250 * 1024 * 1024,
            "format": ("bv*[height<=360]+ba/18/b[height<=480]/b" if merge else "18/b[height<=480]/b")}
    if shutil.which("ffmpeg"):                     # with ffmpeg: only the part he will use
        from yt_dlp.utils import download_range_func
        opts["download_ranges"] = download_range_func(None, [(0, AUDIO_MAX_S)])
    with yt_dlp.YoutubeDL(opts) as y:
        y.download([url])
    files = [os.path.join(tmpdir, f) for f in os.listdir(tmpdir)]
    return max(files, key=os.path.getsize) if files else None


# ------------------------------------------------------------------ the whole watch
def watch(url, need_speech=True, progress=None, prefs=None):
    prefs = prefs or {}
    say = progress or (lambda m: None)
    say("FINDING THE VIDEO")
    info = media_info(url)
    dur = info["duration"]
    n = 6 if dur and dur < 60 else 8 if not dur or dur < 600 else 10
    notes, frames, speech, lang = [], [], [], ""
    tmpdir = None
    source = info["media"]
    try:
        say("LOOKING AT THE FRAMES")
        shots = _grab_frames(source, dur, n) if source else []
        if not shots:                                 # streaming refused: a temporary small copy
            say("DOWNLOADING A SMALL TEMPORARY COPY")
            tmpdir = tempfile.mkdtemp(prefix="skynet_watch_")
            try:
                source = _download(url, tmpdir)
            except Exception as e:
                raise WatchError(f"I could not open the video stream or download it ({type(e).__name__}).")
            netguard.log(url, "video temp copy (deleted after)", "OK" if source else "FAILED")
            shots = _grab_frames(source, dur, n) if source else []
        if not shots:
            notes.append("I could not read any frame of this video.")
        total = _clock(dur) if dur else "?"
        frames, eye_notes = describe_all(shots, total, prefs, say)
        notes += eye_notes
        if need_speech and (info["audio"] or source):
            say("LISTENING TO THE AUDIO")
            secs = int(min(dur or AUDIO_MAX_S, AUDIO_MAX_S))
            try:
                samples = _audio(info["audio"] if not tmpdir else source, secs)
                if samples is None or len(samples) < 16000:
                    notes.append("The video has no sound I could hear.")
                else:
                    size = prefs.get("video_whisper_model") or ("small" if secs <= 240 else "base")
                    speech, lang = _hear(samples, size)
                    speech = [(t, netguard.clean(x)[0]) for t, x in speech]
                    if not speech:
                        notes.append("No speech in the audio (music or silence).")
                    if dur and dur > AUDIO_MAX_S:
                        notes.append(f"I listened to the first {AUDIO_MAX_S // 60} minutes only.")
            except Exception as e:
                notes.append(f"I could not hear the audio ({type(e).__name__}).")
    finally:
        if tmpdir:
            shutil.rmtree(tmpdir, ignore_errors=True)
    return {"title": info["title"], "channel": info["channel"], "description": info["description"],
            "duration": dur, "frames": frames, "speech": speech, "language": lang, "notes": notes,
            "page": info["page"]}
