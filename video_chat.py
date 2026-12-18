"""Opt-in local video-chat context for SKYNET's existing camera and multimodal Ollama model.

No continuous recording or background image uploads. When enabled, one current camera frame is
attached to each ordinary conversation reply. The user explicitly starts/stops this behavior.
"""
from __future__ import annotations
import base64
import time


def start(app, hands_free: bool = False) -> str:
    if not getattr(app, "owner", None) or not app.owner.unlocked or getattr(app, "setup", None):
        return "Unlock SKYNET first. Video chat requires an unlocked local session."
    if hands_free and not getattr(getattr(app, "ears", None), "available", False):
        return "No microphone is available. Video chat was not switched to hands-free mode."
    started_by_chat = bool(getattr(app, "video_chat_started_camera", False))
    app.video_chat_active = True
    if not getattr(app.eyes, "on", False):
        started_by_chat = True
        app.eyes.start()
    app.video_chat_started_camera = started_by_chat
    if hands_free:
        app.video_chat_hands_free = True
        if getattr(app.ears, "available", False) and not getattr(app.ears, "listening", False):
            app.ears.listen()
        return ("Hands-free video chat enabled. The camera frame is sampled for each reply and the microphone "
                "listens again when SKYNET is idle. Sampled camera frames are processed by the configured model backend; use a local backend for on-device privacy. "
                "Speech transcription uses SKYNET's existing local Whisper path; if that is missing, its configured Google fallback may send audio off-device through the guarded network path. "
                "Say 'video chat off' to stop restarting the microphone.")
    return ("Video-chat context enabled. On each ordinary message, SKYNET will use the latest camera frame "
            "together with the message. Frames are not continuously recorded or uploaded by this feature. "
            "The microphone remains under your separate control (Mic/F3). Say 'video chat off' to stop.")


def stop(app) -> str:
    app.video_chat_active = False
    app.video_chat_hands_free = False
    if getattr(app, "video_chat_started_camera", False) and getattr(app.eyes, "on", False):
        app.eyes.toggle()
    app.video_chat_started_camera = False
    return "Video-chat context is off. The camera is stopped if video chat started it; manually enabled camera settings are otherwise left alone."


def status(app) -> str:
    return (f"Video-chat context: {'ON' if getattr(app, 'video_chat_active', False) else 'OFF'}. "
            f"Camera: {'ON' if getattr(getattr(app, 'eyes', None), 'on', False) else 'OFF'}. "
            f"Hands-free microphone: {'ON' if getattr(app, 'video_chat_hands_free', False) else 'OFF'}. "
            "The frame is sampled for a reply only when video chat is on; this module does not archive it.")


def live_frame_attachment(app):
    """Return the latest live frame in SKYNET's standard attachment format, without saving to disk."""
    eyes = getattr(app, "eyes", None)
    frame = getattr(eyes, "full", None) if eyes else None
    if frame is None:
        return None
    try:
        import cv2
        ok, encoded = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 82])
        if not ok:
            return None
        return {"name": f"Live camera frame {time.strftime('%H:%M:%S')}", "kind": "image",
                "image": base64.b64encode(encoded.tobytes()).decode("ascii"), "chars": 0}
    except Exception:
        return None



def live_identity_context(app) -> str:
    """Optionally match a current frame against stored, consented profiles; never names strangers."""
    try:
        import person_recognition
        if not person_recognition.STORE.exists() or not person_recognition.DETECTOR.is_file() or not person_recognition.RECOGNIZER.is_file():
            return ""
        journal = getattr(app, "journal", None)
        if not journal or not getattr(journal, "key", None):
            return ""
        eyes = getattr(app, "eyes", None)
        frame = getattr(eyes, "full", None) if eyes else None
        if frame is None:
            return ""
        results = person_recognition.recognize_frame(frame, journal.key)
        if not results:
            return "No recognizable face was detected in this sample frame."
        lines = []
        for index, result in enumerate(results, 1):
            if result["status"] == "matched":
                lines.append(f"Face {index}: possible match to consented enrolled profile {result['name']} (similarity {result['score']:.3f}; verify if important).")
            elif result["status"] == "ambiguous":
                lines.append(f"Face {index}: multiple enrolled profiles are too close to choose; identity remains unconfirmed.")
            else:
                lines.append(f"Face {index}: no enrolled match; do not infer or assign an identity.")
        return "Opt-in local face matching for this one frame (probabilistic, no image saved):\n" + "\n".join(lines)
    except Exception as exc:
        return f"Local face matching unavailable for this frame ({type(exc).__name__}); do not infer an identity."

def handle(app, text: str) -> bool:
    import re
    t = (text or "").strip().strip(".!? ")
    if re.fullmatch(r"(?:start|enable|turn on|begin) (?:the )?hands[- ]free video chat|hands[- ]free video chat on", t, re.I):
        app.add("AMOL", text)
        try:
            import importlib.util
            local_whisper = importlib.util.find_spec("faster_whisper") is not None
        except Exception:
            local_whisper = False
        fallback_note = ("Local faster-whisper appears available." if local_whisper else
                         "WARNING: faster-whisper is not detected; the existing microphone code may use Google speech recognition through the guarded network path.")
        app.ask_yes("start hands-free video chat", f"Enable camera context and continuously re-arm the microphone while SKYNET is idle? {fallback_note} No raw camera video is archived by this feature. This needs your Yes.",
                    lambda: app.say(start(app, hands_free=True)))
        return True
    if re.fullmatch(r"(?:start|enable|turn on|begin) (?:the )?video chat|video chat on|start live camera chat", t, re.I):
        app.add("AMOL", text)
        app.say(start(app))
        return True
    if re.fullmatch(r"(?:stop|disable|turn off|end) (?:the )?video chat|video chat off|hands[- ]free video chat off|end live camera chat", t, re.I):
        app.add("AMOL", text)
        app.say(stop(app))
        return True
    if re.fullmatch(r"(?:video chat|camera chat) status", t, re.I):
        app.add("AMOL", text)
        app.say(status(app))
        return True
    return False
