"""Skynet Studio: lyric videos for the creator's songs, timed to the singing.

Give it a song (mp3 / wav / m4a / flac ...) and the lyrics. It:
1. listens to the song locally with faster-whisper (word timestamps; nothing is uploaded),
2. matches every lyric line to the moment it is sung (sequence alignment of the known lyrics
   against the heard words; unmatched lines are placed between their neighbours),
3. renders a 1920x1080 lyric video: an animated backdrop that pulses with the music, the current
   line large with a fade/rise, the next line previewed below, a title card and a thumbnail,
4. writes a Premiere Pro package: a text-free backdrop video, every lyric line as a transparent
   full-frame PNG, and sequence.xml (File > Import in Premiere) with the lines placed at their
   times on V2, so any line can be restyled or nudged by hand,
5. writes lyrics.srt. Edit its times and say "rerender lyric video" to render again from it.

Work files go to E:\\SkynetStudio (or SKYNET_STUDIO_DIR). Rendering uses pygame (HarfBuzz text
shaping, so Marathi / Hindi render correctly) piped into ffmpeg (NVENC when available).
"""

import difflib
import json
import math
import os
import random
import re
import shutil
import subprocess
import time
import unicodedata
import urllib.parse

HERE = os.path.dirname(os.path.abspath(__file__))
STUDIO_DIR = os.environ.get("SKYNET_STUDIO_DIR") or (r"E:\SkynetStudio" if os.path.isdir("E:\\")
                                                     else os.path.join(HERE, "studio"))
MODEL_DIR = os.path.join(STUDIO_DIR, "models")
WHISPER_MODEL = os.environ.get("SKYNET_WHISPER_MODEL", "small")
AUDIO_EXT = {".mp3", ".wav", ".m4a", ".flac", ".ogg", ".aac", ".opus", ".wma"}
W, H, FPS = 1920, 1080, 30
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STYLES = {
    # backdrop gradient (top, bottom), particle colour, text colour, glow colour
    "cinematic": {"top": (8, 10, 24), "bottom": (46, 12, 40), "particle": (255, 170, 120),
                  "text": (255, 246, 236), "glow": (255, 90, 60)},
    "ocean": {"top": (4, 18, 34), "bottom": (6, 60, 78), "particle": (140, 220, 255),
              "text": (240, 252, 255), "glow": (60, 180, 255)},
    "sunset": {"top": (40, 10, 30), "bottom": (120, 50, 20), "particle": (255, 210, 140),
               "text": (255, 250, 240), "glow": (255, 140, 40)},
    "mono": {"top": (6, 6, 8), "bottom": (30, 30, 34), "particle": (220, 220, 220),
             "text": (255, 255, 255), "glow": (160, 160, 170)},
}


def ffmpeg():
    exe = shutil.which("ffmpeg")
    if not exe:
        raise RuntimeError("ffmpeg is not installed. Run: winget install Gyan.FFmpeg")
    return exe


def safe_name(title):
    return re.sub(r"[^\w\- ]+", "", title, flags=re.UNICODE).strip()[:60] or f"song-{int(time.time())}"


# ---------------------------------------------------------------- lyrics and alignment
def parse_lyrics(text):
    """Lyric lines in order. Section tags ([Chorus], (Verse 2)) and blank lines are dropped."""
    out = []
    for line in text.splitlines():
        line = line.strip()
        if not line or re.fullmatch(r"[\[(].{0,30}[\])]", line):
            continue
        out.append(line)
    return out


def _norm(word):
    """Lowercase, punctuation and symbols removed (vowel signs of Devanagari are kept)."""
    return "".join(ch for ch in word.lower() if not unicodedata.category(ch).startswith(("P", "S", "Z")))


def decode_audio(path, rate=16000):
    """Mono float samples via ffmpeg (numpy array)."""
    import numpy as np
    raw = subprocess.run([ffmpeg(), "-v", "error", "-i", path, "-f", "f32le", "-ac", "1", "-ar", str(rate), "-"],
                         capture_output=True, check=True, creationflags=NO_WINDOW).stdout
    return np.frombuffer(raw, dtype=np.float32)


def transcribe(path, language=None, progress=lambda pct: None):
    """Heard words with times: [(start, end, word)], detected language."""
    from faster_whisper import WhisperModel
    os.makedirs(MODEL_DIR, exist_ok=True)
    model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8", download_root=MODEL_DIR)
    segments, info = model.transcribe(path, word_timestamps=True, language=language, beam_size=5,
                                      condition_on_previous_text=False, vad_filter=False)
    words = []
    for seg in segments:
        words += [(w.start, w.end, w.word) for w in (seg.words or [])]
        if info.duration:
            progress(min(1.0, seg.end / info.duration))
    return words, info.language


def align(lines, words, duration):
    """Time every lyric line. Returns ([{start, end, text}], confidence 0..1)."""
    lyric = [(li, _norm(w)) for li, line in enumerate(lines) for w in line.split() if _norm(w)]
    heard = [(s, e, _norm(w)) for s, e, w in words if _norm(w)]
    # compare on a short stem: sung words are often heard with small spelling differences
    key = lambda t: t[:4]
    matcher = difflib.SequenceMatcher(None, [key(t) for _, t in lyric], [key(t) for _, _, t in heard],
                                      autojunk=False)
    hit = {}
    for a, b, size in matcher.get_matching_blocks():
        for k in range(size):
            hit[a + k] = heard[b + k]
    confidence = len(hit) / max(1, len(lyric))
    starts, ends = [None] * len(lines), [None] * len(lines)
    for idx, (li, _) in enumerate(lyric):
        if idx in hit:
            s, e, _ = hit[idx]
            starts[li] = s if starts[li] is None else min(starts[li], s)
            ends[li] = e if ends[li] is None else max(ends[li], e)
    counts = [max(1, len(l.split())) for l in lines]
    vocal_start = heard[0][0] if heard else min(2.0, duration * 0.05)
    vocal_end = heard[-1][1] if heard else duration * 0.95
    if confidence < 0.2:                    # too little matched: spread lines over the singing
        total = sum(counts)
        t, out = vocal_start, []
        for line, c in zip(lines, counts):
            span = (vocal_end - vocal_start) * c / total
            out.append({"start": t, "end": t + span, "text": line})
            t += span
        return out, confidence
    # unmatched lines: share the gap between their timed neighbours by word count
    i = 0
    while i < len(lines):
        if starts[i] is not None:
            i += 1
            continue
        j = i
        while j < len(lines) and starts[j] is None:
            j += 1
        lo = ends[i - 1] if i > 0 else vocal_start
        hi = starts[j] if j < len(lines) else vocal_end
        hi = max(hi, lo + 0.6 * (j - i))
        total = sum(counts[i:j])
        t = lo
        for k in range(i, j):
            span = (hi - lo) * counts[k] / total
            starts[k], ends[k] = t, t + span
            t += span
        i = j
    out = []
    for k, line in enumerate(lines):
        s = max(starts[k], out[-1]["end"] if out else 0.0)
        out.append({"start": s, "end": max(ends[k], s + 0.8), "text": line})
    # hold each line on screen until the next one starts (at most 4 s of silence after it)
    for k in range(len(out) - 1):
        out[k]["end"] = min(out[k + 1]["start"] - 0.05, max(out[k]["end"], out[k]["end"] + 4.0))
        out[k]["end"] = max(out[k]["end"], out[k]["start"] + 0.5)
    out[-1]["end"] = min(duration, out[-1]["end"] + 3.0)
    return out, confidence


def _ts(t):
    t = max(0.0, t)
    return f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d},{int(round(t % 1 * 1000)) % 1000:03d}"


def write_srt(timed, path):
    with open(path, "w", encoding="utf-8") as f:
        for i, c in enumerate(timed, 1):
            f.write(f"{i}\n{_ts(c['start'])} --> {_ts(c['end'])}\n{c['text']}\n\n")


def read_srt(path):
    with open(path, encoding="utf-8-sig") as f:
        blocks = re.split(r"\n\s*\n", f.read().strip())
    out = []
    for b in blocks:
        m = re.search(r"(\d+):(\d+):(\d+)[,.](\d+)\s*-->\s*(\d+):(\d+):(\d+)[,.](\d+)\s*\n(.+)", b, re.S)
        if m:
            g = [int(x) for x in m.groups()[:8]]
            out.append({"start": g[0] * 3600 + g[1] * 60 + g[2] + g[3] / 1000,
                        "end": g[4] * 3600 + g[5] * 60 + g[6] + g[7] / 1000,
                        "text": " ".join(m.group(9).split())})
    return out


# ---------------------------------------------------------------- rendering
def _font(size, bold=True):
    import pygame
    path = pygame.font.match_font("nirmalaui", bold=bold) or pygame.font.match_font("segoeui", bold=bold)
    font = pygame.font.Font(path, size)
    return font


def _wrap(font, text, width):
    words, lines, cur = text.split(), [], ""
    for w in words:
        trial = f"{cur} {w}".strip()
        if font.size(trial)[0] <= width or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    return lines + ([cur] if cur else [])


def _text_block(text, size, colour, glow, width=1600):
    """Centred multi-line text with a soft glow, as one transparent surface."""
    import pygame
    font = _font(size)
    if re.search(r"[\u0900-\u097F]", text):
        try:
            font.set_script("Deva")
        except Exception:
            pass
    lines = _wrap(font, text, width) or [""]
    rows = [font.render(l, True, colour) for l in lines]
    gap = int(size * 0.25)
    bw = max(r.get_width() for r in rows) + 80
    bh = sum(r.get_height() for r in rows) + gap * (len(rows) - 1) + 80
    surf = pygame.Surface((bw, bh), pygame.SRCALPHA)
    halo = pygame.Surface((bw, bh), pygame.SRCALPHA)
    y = 40
    for line, r in zip(lines, rows):
        x = (bw - r.get_width()) // 2
        halo.blit(font.render(line, True, glow), (x, y))      # the glow: same text in the glow colour
        surf.blit(r, (x, y))
        y += r.get_height() + gap
    small = pygame.transform.smoothscale(halo, (max(1, bw // 8), max(1, bh // 8)))
    blurred = pygame.transform.smoothscale(small, (bw, bh))
    out = pygame.Surface((bw, bh), pygame.SRCALPHA)
    out.blit(blurred, (0, 0))
    out.blit(blurred, (0, 0))
    out.blit(surf, (0, 0))
    return out


class Backdrop:
    """Slow colour gradient, drifting light particles and a glow that pulses with the music."""

    def __init__(self, style, seed=7):
        import pygame
        self.st = style
        rnd = random.Random(seed)
        self.grad = pygame.Surface((W, H * 2))
        top, bot = style["top"], style["bottom"]
        for y in range(H * 2):
            f = 0.5 - 0.5 * math.cos(y / (H * 2) * 2 * math.pi)
            pygame.draw.line(self.grad, tuple(int(a + (b - a) * f) for a, b in zip(top, bot)), (0, y), (W, y))
        self.parts = [(rnd.uniform(0, W), rnd.uniform(0, H), rnd.randint(2, 7), rnd.uniform(8, 40),
                       rnd.uniform(0, 6.28), rnd.uniform(0.25, 0.75)) for _ in range(70)]
        # additive light is drawn on black (BLEND_ADD ignores alpha): brightness = colour value
        self.glows = [self._radial(450, style["glow"], 0.22 * lvl / 5) for lvl in range(2, 6)]
        self.dots = {(r, lvl): self._radial(r * 3, style["particle"], lvl / 5)
                     for r in range(2, 8) for lvl in range(1, 6)}

    @staticmethod
    def _radial(radius, colour, peak):
        import pygame
        s = pygame.Surface((radius * 2, radius * 2))
        for r in range(radius, 0, -max(1, radius // 60)):
            f = peak * (1 - r / radius) ** 2
            pygame.draw.circle(s, tuple(int(c * f) for c in colour), (radius, radius), r)
        return s

    def frame(self, surf, t, energy):
        import pygame
        off = int((t * 6) % H)
        surf.blit(self.grad, (0, -off))
        g = self.glows[min(3, int(energy * 4))]
        g = pygame.transform.smoothscale(g, (int(900 * (0.85 + 0.35 * energy)),) * 2)
        surf.blit(g, (W // 2 - g.get_width() // 2, H // 2 - g.get_height() // 2), special_flags=pygame.BLEND_ADD)
        for x, y, r, speed, ph, bright in self.parts:
            px = (x + math.sin(t * 0.3 + ph) * 40) % W
            py = (y - t * speed) % H
            lvl = max(1, min(5, int(round(5 * bright * (0.6 + 0.4 * energy)))))
            d = self.dots[(r, lvl)]
            surf.blit(d, (px - d.get_width() // 2, py - d.get_height() // 2), special_flags=pygame.BLEND_ADD)


def _energy(path, n_frames):
    """Loudness per video frame, 0..1, smoothed."""
    import numpy as np
    pcm = decode_audio(path, 8000)
    hop = max(1, len(pcm) // max(1, n_frames))
    rms = np.sqrt(np.add.reduceat(pcm[: hop * n_frames] ** 2, np.arange(0, hop * n_frames, hop)) / hop) \
        if len(pcm) >= hop * n_frames else np.zeros(n_frames)
    rms = rms / (np.percentile(rms, 95) + 1e-6)
    out, level = [], 0.0
    for v in np.clip(rms, 0, 1.2):
        level += (float(v) - level) * (0.5 if v > level else 0.08)
        out.append(min(1.0, level))
    return out + [0.0] * (n_frames - len(out))


def _encoder():
    """h264_nvenc on an NVIDIA card, else libx264."""
    try:
        r = subprocess.run([ffmpeg(), "-v", "error", "-f", "lavfi", "-i", "color=size=256x256:duration=0.1",
                            "-c:v", "h264_nvenc", "-f", "null", "-"], capture_output=True, timeout=20,
                           creationflags=NO_WINDOW)
        if r.returncode == 0:
            return ["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "21", "-b:v", "0"]
    except Exception:
        pass
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "20"]


def _writer(out_path, audio):
    return subprocess.Popen([ffmpeg(), "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
                             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", audio, "-map", "0:v", "-map", "1:a",
                             *_encoder(), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "256k", "-shortest",
                             "-movflags", "+faststart", out_path],
                            stdin=subprocess.PIPE, creationflags=NO_WINDOW)


def _duration(path):
    import numpy as np  # noqa: F401  (decode_audio needs numpy)
    return len(decode_audio(path, 8000)) / 8000


def render(job, progress=lambda stage, pct: None):
    """Render final.mp4 (with lyrics) and backdrop.mp4 (without) in one pass, plus line PNGs."""
    import pygame
    if not pygame.get_init():
        pygame.init()
    pygame.font.init()
    st = STYLES.get(job["style"], STYLES["cinematic"])
    folder, timed = job["folder"], job["timed"]
    duration = job["duration"]
    n = int(duration * FPS)
    energy = _energy(job["audio"], n)
    back = Backdrop(st)
    blocks = [_text_block(c["text"], 74, st["text"], st["glow"]) for c in timed]
    nexts = [_text_block(c["text"], 40, tuple(int(v * 0.6) for v in st["text"]), st["glow"]) for c in timed]
    title = _text_block(job["title"], 110, st["text"], st["glow"])
    credit = _text_block(job["credit"], 44, tuple(int(v * 0.8) for v in st["text"]), st["glow"])
    # Premiere package: every line as a transparent full frame, positioned as in the video
    lines_dir = os.path.join(folder, "lines")
    os.makedirs(lines_dir, exist_ok=True)
    for i, b in enumerate(blocks):
        frame = pygame.Surface((W, H), pygame.SRCALPHA)
        frame.blit(b, (W // 2 - b.get_width() // 2, H // 2 - b.get_height() // 2))
        pygame.image.save(frame, os.path.join(lines_dir, f"line_{i + 1:03d}.png"))
    title_end = min(timed[0]["start"] - 0.3, 6.0) if timed else 4.0
    final = _writer(os.path.join(folder, "final.mp4"), job["audio"])
    plain = _writer(os.path.join(folder, "backdrop.mp4"), job["audio"])
    surf = pygame.Surface((W, H))
    thumb_at = None
    k = 0
    try:
        for f in range(n):
            t = f / FPS
            back.frame(surf, t, energy[f])
            plain.stdin.write(pygame.image.tobytes(surf, "RGB"))
            if t < title_end and title_end > 1.0:                       # title card
                a = min(1.0, t / 0.8, (title_end - t) / 0.6)
                title.set_alpha(int(255 * a))
                credit.set_alpha(int(220 * a))
                surf.blit(title, (W // 2 - title.get_width() // 2, H // 2 - title.get_height() + 10))
                surf.blit(credit, (W // 2 - credit.get_width() // 2, H // 2 + 20))
                thumb_at = thumb_at or (f if t > title_end / 2 else None)
            while k < len(timed) and t > timed[k]["end"]:
                k += 1
            if k < len(timed) and t >= timed[k]["start"]:
                c, b = timed[k], blocks[k]
                a = min(1.0, (t - c["start"]) / 0.3, max(0.0, (c["end"] - t) / 0.25))
                rise = int(24 * (1 - min(1.0, (t - c["start"]) / 0.35)))
                b.set_alpha(int(255 * a))
                surf.blit(b, (W // 2 - b.get_width() // 2, H // 2 - b.get_height() // 2 + rise))
                if k + 1 < len(timed) and timed[k + 1]["start"] - t < 6:
                    nb = nexts[k + 1]
                    nb.set_alpha(int(150 * a))
                    surf.blit(nb, (W // 2 - nb.get_width() // 2, H // 2 + b.get_height() // 2 + 30))
            final.stdin.write(pygame.image.tobytes(surf, "RGB"))
            if f % (FPS * 2) == 0:
                progress("rendering", f / n)
    finally:
        for p in (final, plain):
            p.stdin.close()
            p.wait()
    # thumbnail: a backdrop frame with the title, 1280x720
    back.frame(surf, (thumb_at or FPS * 2) / FPS, 0.8)
    big = _text_block(job["title"], 150, st["text"], st["glow"], width=1700)
    surf.blit(big, (W // 2 - big.get_width() // 2, H // 2 - big.get_height() // 2 - 30))
    surf.blit(credit, (W // 2 - credit.get_width() // 2, H // 2 + big.get_height() // 2 - 10))
    pygame.image.save(pygame.transform.smoothscale(surf, (1280, 720)), os.path.join(folder, "thumbnail.jpg"))
    write_premiere_xml(job)


# ---------------------------------------------------------------- Premiere Pro package
def _url(path):
    p = os.path.abspath(path).replace("\\", "/")
    drive, rest = p[:2], p[2:]
    return "file://localhost/" + drive.replace(":", "%3a") + urllib.parse.quote(rest)


def write_premiere_xml(job):
    """FCP7 XML (xmeml v4): Premiere Pro imports it as a sequence. V1 backdrop video, V2 one
    transparent PNG per lyric line at its time, A1 the song."""
    folder, timed = job["folder"], job["timed"]
    total = int(job["duration"] * FPS)
    rate = f"<rate><timebase>{FPS}</timebase><ntsc>FALSE</ntsc></rate>"
    back = os.path.join(folder, "backdrop.mp4")
    v2 = []
    for i, c in enumerate(timed):
        s, e = int(c["start"] * FPS), max(int(c["start"] * FPS) + 1, int(c["end"] * FPS))
        png = os.path.join(folder, "lines", f"line_{i + 1:03d}.png")
        v2.append(f"""<clipitem id="line-{i + 1}"><name>{_esc(c['text'][:60])}</name><duration>{e - s}</duration>{rate}
<start>{s}</start><end>{e}</end><in>0</in><out>{e - s}</out>
<file id="file-line-{i + 1}"><name>line_{i + 1:03d}.png</name><pathurl>{_url(png)}</pathurl>{rate}
<duration>{e - s}</duration><media><video><samplecharacteristics><width>{W}</width><height>{H}</height>
</samplecharacteristics></video></media></file></clipitem>""")
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE xmeml>
<xmeml version="4"><sequence id="seq-1"><name>{_esc(job['title'])} - lyric video</name><duration>{total}</duration>{rate}
<media><video><format><samplecharacteristics>{rate}<width>{W}</width><height>{H}</height>
<pixelaspectratio>square</pixelaspectratio></samplecharacteristics></format>
<track><clipitem id="backdrop-v"><name>backdrop.mp4</name><duration>{total}</duration>{rate}
<start>0</start><end>{total}</end><in>0</in><out>{total}</out>
<file id="file-backdrop"><name>backdrop.mp4</name><pathurl>{_url(back)}</pathurl>{rate}<duration>{total}</duration>
<media><video><samplecharacteristics><width>{W}</width><height>{H}</height></samplecharacteristics></video>
<audio><channelcount>2</channelcount></audio></media></file></clipitem></track>
<track>{''.join(v2)}</track></video>
<audio><track><clipitem id="backdrop-a"><name>backdrop.mp4</name><duration>{total}</duration>{rate}
<start>0</start><end>{total}</end><in>0</in><out>{total}</out><file id="file-backdrop"/>
<sourcetrack><mediatype>audio</mediatype><trackindex>1</trackindex></sourcetrack></clipitem></track></audio>
</media></sequence></xmeml>
"""
    with open(os.path.join(folder, "sequence.xml"), "w", encoding="utf-8") as f:
        f.write(xml)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


# ---------------------------------------------------------------- jobs
def make_video(audio, lyrics_text, title, credit, style="cinematic", language=None, progress=lambda s, p: None):
    """Full pipeline. Returns a report string; the job folder holds every output."""
    lines = parse_lyrics(lyrics_text)
    if not lines:
        raise ValueError("No lyric lines found in the lyrics text.")
    folder = os.path.join(STUDIO_DIR, safe_name(title))
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(audio)[1].lower()
    song = os.path.join(folder, "song" + ext)
    if os.path.abspath(audio) != os.path.abspath(song):
        shutil.copyfile(audio, song)
    with open(os.path.join(folder, "lyrics.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    progress("listening", 0.0)
    words, lang = transcribe(song, language, lambda p: progress("listening", p))
    duration = _duration(song)
    timed, conf = align(lines, words, duration)
    write_srt(timed, os.path.join(folder, "lyrics.srt"))
    job = {"folder": folder, "audio": song, "title": title, "credit": credit, "style": style,
           "duration": duration, "timed": timed, "confidence": conf, "language": lang, "made": time.time()}
    with open(os.path.join(folder, "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    render(job, progress)
    return report(job)


def rerender(folder=None, style=None, progress=lambda s, p: None):
    """Render again from the (possibly hand-edited) lyrics.srt of the latest or given job."""
    folder = folder or latest_job()
    if not folder:
        raise ValueError("No lyric video made yet.")
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as f:
        job = json.load(f)
    job["timed"] = read_srt(os.path.join(folder, "lyrics.srt")) or job["timed"]
    job["style"] = style or job["style"]
    with open(os.path.join(folder, "job.json"), "w", encoding="utf-8") as f:
        json.dump(job, f, ensure_ascii=False, indent=1)
    render(job, progress)
    return report(job, again=True)


def latest_job():
    if not os.path.isdir(STUDIO_DIR):
        return None
    jobs = [os.path.join(STUDIO_DIR, d) for d in os.listdir(STUDIO_DIR)
            if os.path.exists(os.path.join(STUDIO_DIR, d, "job.json"))]
    return max(jobs, key=lambda p: os.path.getmtime(os.path.join(p, "job.json"))) if jobs else None


def load_job(folder=None):
    folder = folder or latest_job()
    if not folder:
        return None
    with open(os.path.join(folder, "job.json"), encoding="utf-8") as f:
        return json.load(f)


def report(job, again=False):
    conf = job.get("confidence", 1.0)
    quality = ("Timing matched the singing well" if conf >= 0.6 else
               "Timing partly matched; check the lines and adjust lyrics.srt if needed" if conf >= 0.2 else
               "The singing could not be matched to the lyrics; lines are spread evenly. Fix lyrics.srt and "
               "say 'rerender lyric video'")
    return (f"Lyric video {'re-rendered' if again else 'complete'}: {job['title']}. {quality} "
            f"({conf * 100:.0f}% of lyric words heard). Files in {job['folder']}: final.mp4, thumbnail.jpg, "
            f"lyrics.srt, and a Premiere package (sequence.xml + backdrop.mp4 + lines). In Premiere: "
            f"File > Import > sequence.xml.")
