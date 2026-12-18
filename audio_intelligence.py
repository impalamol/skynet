"""Local audio/radio-signal inspection for WAV recordings and research samples.

It reports signal measurements and possible Morse decoding; it never claims an arbitrary audio
recording contains a message. A decoded candidate must be validated against the modulation and source.
"""
from __future__ import annotations
import os
import math
import wave
from pathlib import Path


def _load_audio(path: str):
    path = os.path.abspath(os.path.expanduser(os.path.expandvars(path)))
    if not os.path.isfile(path):
        raise FileNotFoundError(f"Audio file not found: {path}")
    if os.path.getsize(path) > 300 * 1024 * 1024:
        raise ValueError("Audio exceeds 300 MB analysis limit.")
    try:
        import soundfile as sf
        data, sr = sf.read(path, dtype="float32", always_2d=True)
        return data.mean(axis=1), int(sr), path
    except Exception as sf_error:
        if Path(path).suffix.lower() != ".wav":
            raise ValueError(f"Could not decode this format with soundfile ({type(sf_error).__name__}). Install soundfile/libsndfile or convert to PCM WAV.") from sf_error
    with wave.open(path, "rb") as wf:
        channels, width, sr, frames, compression = wf.getnchannels(), wf.getsampwidth(), wf.getframerate(), wf.getnframes(), wf.getcomptype()
        if compression != "NONE":
            raise ValueError("Only uncompressed PCM WAV is supported by the fallback decoder.")
        raw = wf.readframes(frames)
    import numpy as np
    if width == 1:
        samples = (np.frombuffer(raw, dtype=np.uint8).astype(np.float32) - 128.0) / 128.0
    elif width == 2:
        samples = np.frombuffer(raw, dtype="<i2").astype(np.float32) / 32768.0
    elif width == 3:
        b = np.frombuffer(raw, dtype=np.uint8).reshape(-1, 3)
        ints = b[:, 0].astype(np.int32) | (b[:, 1].astype(np.int32) << 8) | (b[:, 2].astype(np.int32) << 16)
        ints = np.where(ints & 0x800000, ints - 0x1000000, ints)
        samples = ints.astype(np.float32) / 8388608.0
    elif width == 4:
        samples = np.frombuffer(raw, dtype="<i4").astype(np.float32) / 2147483648.0
    else:
        raise ValueError(f"Unsupported PCM sample width: {width} bytes.")
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    return samples, int(sr), path


def _morse_from_envelope(samples, sr):
    import numpy as np
    if len(samples) < sr // 2:
        return None
    # 5 ms RMS envelope works for common tone-keyed Morse samples.
    win = max(8, int(sr * 0.005))
    trim = len(samples) // win * win
    if trim < win:
        return None
    rms = np.sqrt(np.mean(samples[:trim].reshape(-1, win) ** 2, axis=1) + 1e-12)
    high = float(np.percentile(rms, 85))
    floor = float(np.percentile(rms, 25))
    if high < max(0.005, floor * 2.0):
        return None
    threshold = max(0.005, floor + (high - floor) * 0.34)
    active = rms >= threshold
    # remove one-bin glitches
    for i in range(1, len(active) - 1):
        if active[i - 1] == active[i + 1] and active[i] != active[i - 1]:
            active[i] = active[i - 1]
    runs = []
    start = 0
    cur = bool(active[0])
    for i in range(1, len(active)):
        val = bool(active[i])
        if val != cur:
            runs.append((cur, (i - start) * 0.005))
            start, cur = i, val
    runs.append((cur, (len(active) - start) * 0.005))
    on = [d for is_on, d in runs if is_on and d >= 0.015]
    if len(on) < 3:
        return None
    unit = float(np.median(sorted(on)[:max(1, len(on) // 2)]))
    if not 0.025 <= unit <= 0.35:
        return None
    from script_decoder import MORSE
    letters, current = [], ""
    for is_on, duration in runs:
        if is_on:
            current += "." if duration < unit * 2.0 else "-"
        else:
            if duration >= unit * 2.3 and current:
                letters.append(MORSE.get(current, "�")); current = ""
            if duration >= unit * 5.2:
                letters.append(" ")
    if current:
        letters.append(MORSE.get(current, "�"))
    decoded = "".join(letters).strip()
    if not decoded or not any(ch.isalpha() for ch in decoded):
        return None
    return {"unit_seconds": round(unit, 3), "decoded_candidate": decoded}


def analyze_audio(path: str) -> str:
    import numpy as np
    samples, sr, path = _load_audio(path)
    if not len(samples) or sr <= 0:
        raise ValueError("Audio contains no samples or has an invalid sample rate.")
    duration = len(samples) / sr
    rms = float(np.sqrt(np.mean(samples.astype(np.float64) ** 2)))
    peak = float(np.max(np.abs(samples)))
    clipped = float(np.mean(np.abs(samples) >= 0.999))
    block = min(len(samples), max(256, sr // 2))
    segment = samples[:block]
    window = np.hanning(len(segment))
    spectrum = np.abs(np.fft.rfft(segment * window))
    freqs = np.fft.rfftfreq(len(segment), 1 / sr)
    if len(spectrum) > 2:
        peaks = np.argpartition(spectrum[1:], -min(5, len(spectrum)-1))[-min(5, len(spectrum)-1):] + 1
        peaks = sorted(peaks, key=lambda i: float(spectrum[i]), reverse=True)
        top = []
        for i in peaks:
            f = float(freqs[i])
            if f < 15:
                continue
            if all(abs(f - old[0]) > max(15, f * 0.025) for old in top):
                top.append((f, float(spectrum[i])))
            if len(top) == 5:
                break
    else:
        top = []
    morse = _morse_from_envelope(samples, sr)
    lines = ["LOCAL AUDIO SIGNAL REPORT", f"File: {os.path.basename(path)}", f"Sample rate: {sr:,} Hz",
             f"Duration: {duration:.3f} s", f"RMS amplitude: {rms:.5f}", f"Peak amplitude: {peak:.5f}",
             f"Samples near clipping: {clipped*100:.3f}%", "Strongest spectral peaks (first half-second):"]
    lines.extend(f"- {f:.1f} Hz (relative magnitude {mag:.3g})" for f, mag in top) if top else lines.append("- No reliable peaks measured.")
    if morse:
        lines += ["", f"Possible tone-Morse candidate: {morse['decoded_candidate']}",
                  f"Estimated keying unit: {morse['unit_seconds']:.3f} s", "This is a candidate only; confirm timing and source format."]
    else:
        lines += ["", "No robust Morse-like on/off pattern was decoded by the basic envelope detector."]
    lines.append("A spectrogram or these measurements cannot prove a signal carries an intentional message; modulation, receiver metadata, calibration, and context may be essential.")
    return "\n".join(lines)



def radio_series_report(value: str) -> str:
    """Inspect a numeric series or Wow-style 0-9/A-Z intensity codes, never infer a text message."""
    import re
    import numpy as np
    raw = " ".join((value or "").split()).strip()
    if not raw:
        return "Provide a numeric series, CSV/text data, or a Wow-style intensity sequence."
    compact = re.sub(r"[^0-9A-Za-z]", "", raw).upper()
    if compact and re.fullmatch(r"[0-9A-Z]{4,80}", compact) and any(ch.isalpha() for ch in compact):
        values = [int(ch) if ch.isdigit() else 10 + ord(ch) - ord("A") for ch in compact]
        encoding = "0-9/A-Z intensity symbols (A=10, B=11, ...); interpretation assumes this known symbol convention"
    else:
        vals = re.findall(r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?", raw)
        if len(vals) < 3:
            return "I found fewer than three numeric samples or a recognizable intensity-code sequence. No message was inferred."
        values = [float(v) for v in vals[:100_000]]
        encoding = "numeric samples parsed from supplied text"
    arr = np.asarray(values, dtype=np.float64)
    if not np.isfinite(arr).all():
        return "Input contains non-finite values; no report created."
    mean, std = float(arr.mean()), float(arr.std())
    x = np.arange(len(arr), dtype=np.float64)
    slope = float(np.polyfit(x, arr, 1)[0]) if len(arr) > 1 else 0.0
    peak_i, low_i = int(np.argmax(arr)), int(np.argmin(arr))
    report = ["RADIO / OBSERVATION SERIES REPORT", f"Input interpretation: {encoding}",
              f"Samples: {len(arr)}", f"Minimum: {arr.min():g} at sample {low_i + 1}",
              f"Maximum: {arr.max():g} at sample {peak_i + 1}", f"Mean: {mean:.4g}", f"Standard deviation: {std:.4g}",
              f"Least-squares linear slope per sample: {slope:.4g}",
              "Sequence: " + ", ".join(f"{v:g}" for v in arr[:80]) + (" ..." if len(arr) > 80 else ""),
              "This is a measurement-pattern summary, not a decoded message and not proof of an artificial or extraterrestrial origin. Validate the symbol mapping and inspect original observation metadata before interpreting it."]
    return "\n".join(report)

def wow_signal_note() -> str:
    return ("WOW! SIGNAL — RESEARCH NOTE\n"
            "The commonly reported '6EQUJ5' sequence is a representation of signal intensity bins, not a decoded English message. "
            "It does not by itself establish an extraterrestrial origin.\n\n"
            "A real analysis needs the original observation record and metadata: frequency/channel calibration, time sampling, "
            "bandwidth, beam/telescope response, noise estimates, neighboring channels, observing geometry, and any available repeat observations. "
            "SKYNET can inspect supplied digitized data, compare statistical patterns, test natural/interference hypotheses, and report uncertainty. "
            "It must not invent a message from the six characters alone.")


def handle(app, text: str) -> bool:
    import re
    t = (text or "").strip().strip(".!? ")
    if re.fullmatch(r"(?:explain |analy[sz]e )?(?:the )?wow!? signal(?: analysis)?|what is the wow!? signal", t, re.I):
        app.add("AMOL", text); app.say(wow_signal_note()); return True
    m_series = re.fullmatch(r"(?:analy[sz]e|decode|inspect) (?:the )?(?:wow signal(?: data)?|radio data|signal sequence)(?:\s*[:,-]?\s*(.*))?", t, re.I)
    if m_series:
        supplied = (m_series.group(1) or "").strip()
        if not supplied:
            text_att = next((a for a in getattr(app, "attachments", []) if a.get("kind") == "text"), None)
            supplied = str(text_att.get("text", "")) if text_att else ""
        app.add("AMOL", text); app.say(radio_series_report(supplied)); return True
    m = re.fullmatch(r"(?:analy[sz]e|inspect|decode) (?:the )?(?:attached )?(?:audio|radio|signal)(?: file)?(?:\s*[:,-]?\s*(.+))?", t, re.I)
    if not m:
        return False
    path = (m.group(1) or "").strip().strip('"')
    audio = next((a for a in getattr(app, "attachments", []) if a.get("kind") == "audio" and a.get("path")), None)
    if not path and audio:
        path = audio["path"]
    if not path:
        app.add("AMOL", text)
        app.say("Attach an audio file (WAV/FLAC/MP3 etc.) or give its local path, then say 'analyze audio signal'. I will measure it locally; I will not claim that an arbitrary recording contains a message.")
        return True
    app.add("AMOL", text)
    _done_attachments = getattr(app, "attachments", [])
    app.attachments = [a for a in _done_attachments if a is not audio] if audio else _done_attachments
    from powers import Action
    app.run_action(Action("Analyzing local audio waveform and frequency spectrum", lambda: analyze_audio(path), analyze=False))
    return True
