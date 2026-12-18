"""Consent-based local face enrollment and matching for explicitly enrolled people only.

Uses OpenCV Zoo YuNet + SFace ONNX models when present. It stores only normalized face
embeddings plus labels/consent metadata, encrypted with SKYNET's unlocked journal key; it
never enrolls or names strangers automatically. Without the optional models the feature reports
an actionable setup message rather than falling back to unsafe or unreliable heuristics.
"""
from __future__ import annotations
import base64
import json
import os
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
MODEL_DIR = ROOT / "models"
DETECTOR = MODEL_DIR / "face_detection_yunet_2023mar.onnx"
RECOGNIZER = MODEL_DIR / "face_recognition_sface_2021dec.onnx"
STORE = ROOT / "people.enc"
COSINE_THRESHOLD = 0.363
MARGIN_THRESHOLD = 0.045

class RecognitionSetupError(RuntimeError):
    pass


def model_status() -> str:
    missing = [str(p.relative_to(ROOT)) for p in (DETECTOR, RECOGNIZER) if not p.is_file()]
    if missing:
        return ("PERSON RECOGNITION: not ready. Missing optional OpenCV Zoo model(s): " + ", ".join(missing) +
                ". Run download_vision_models.py explicitly, then retry. No people are being identified yet.")
    return "PERSON RECOGNITION: model files present. Matching is limited to consented, locally enrolled profiles."


def _require_models():
    if not DETECTOR.is_file() or not RECOGNIZER.is_file():
        raise RecognitionSetupError(model_status())
    import cv2
    try:
        detector = cv2.FaceDetectorYN.create(str(DETECTOR), "", (320, 320), 0.72, 0.3, 5000)
        recognizer = cv2.FaceRecognizerSF.create(str(RECOGNIZER), "")
    except Exception as exc:
        raise RecognitionSetupError(f"Could not load the local face models: {type(exc).__name__}: {exc}") from exc
    return detector, recognizer


def _face_features(frame_bgr):
    import cv2
    import numpy as np
    if frame_bgr is None or getattr(frame_bgr, "size", 0) == 0:
        return []
    detector, recognizer = _require_models()
    h, w = frame_bgr.shape[:2]
    detector.setInputSize((w, h))
    _ok, faces = detector.detect(frame_bgr)
    if faces is None or len(faces) == 0:
        return []
    # Largest faces first. Return each face as an embedding and box, not an identity.
    rows = sorted(faces, key=lambda f: float(f[2] * f[3]), reverse=True)[:8]
    output = []
    for row in rows:
        try:
            aligned = recognizer.alignCrop(frame_bgr, row)
            feature = np.asarray(recognizer.feature(aligned), dtype=np.float32).reshape(-1)
            norm = float(np.linalg.norm(feature))
            if norm > 1e-8:
                feature /= norm
                output.append({"embedding": feature.tolist(), "box": [int(v) for v in row[:4]]})
        except Exception:
            continue
    return output


def _load(key: bytes):
    if not isinstance(key, bytes) or len(key) not in (16, 24, 32):
        raise ValueError("Unlock SKYNET first; an encryption key is required for biometric memory.")
    if not STORE.exists():
        return {"version": 1, "people": []}
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    blob = STORE.read_bytes()
    if len(blob) < 29:
        raise ValueError("Encrypted people store is damaged. Original file left untouched.")
    nonce, encrypted = blob[:12], blob[12:]
    try:
        data = json.loads(AESGCM(key).decrypt(nonce, encrypted, b"skynet-consented-people-v1"))
    except Exception as exc:
        raise ValueError("Could not decrypt people database with the current key; no data was overwritten.") from exc
    if not isinstance(data, dict) or not isinstance(data.get("people"), list):
        raise ValueError("Encrypted people database has an unexpected structure.")
    return data


def _save(key: bytes, data):
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    import secrets
    nonce = secrets.token_bytes(12)
    blob = nonce + AESGCM(key).encrypt(nonce, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                                       b"skynet-consented-people-v1")
    tmp = STORE.with_suffix(".enc.tmp")
    tmp.write_bytes(blob)
    os.replace(tmp, STORE)


def _image_from_bytes(raw: bytes):
    import cv2
    import numpy as np
    arr = np.frombuffer(raw, dtype=np.uint8)
    image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError("The image could not be decoded.")
    return image


def _embedding_mean(frame_list):
    import numpy as np
    vectors = []
    for frame in frame_list:
        # The face detector sorts by area. For enrollment, use only the largest face from each
        # sampled frame; averaging every face could silently mix several people into one identity.
        found = _face_features(frame)
        if found:
            vectors.append(found[0]["embedding"])
    if not vectors:
        raise ValueError("No usable face was detected. Try a clear, front-facing image with good lighting.")
    mat = np.asarray(vectors, dtype=np.float32)
    if len(mat) > 1:
        sims = mat @ mat.T
        tri = sims[np.triu_indices(len(mat), 1)]
        if len(tri) and float(np.median(tri)) < 0.42:
            raise ValueError("The sampled video frames do not appear consistent enough to represent one person. Use a shorter, single-person clip or a clear photo.")
    vec = mat.mean(axis=0)
    norm = float(np.linalg.norm(vec))
    if norm < 1e-8:
        raise ValueError("Could not create a stable face template.")
    return (vec / norm).tolist(), len(vectors)


def _frames_from_video(path: str, maximum: int = 12):
    import cv2
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise ValueError("Could not open the video file.")
    try:
        count = int(cap.get(cv2.CAP_PROP_FRAME_COUNT) or 0)
        if count <= 0:
            count = maximum
        indices = sorted({int(i * max(0, count - 1) / max(1, maximum - 1)) for i in range(min(maximum, count))})
        frames = []
        for idx in indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ok, frame = cap.read()
            if ok and frame is not None:
                frames.append(frame)
        if not frames:
            raise ValueError("No readable video frames were found.")
        return frames
    finally:
        cap.release()


def _embeddings_from_attachment(att):
    import cv2
    kind = att.get("kind")
    if kind == "image" and att.get("image"):
        raw = base64.b64decode(att["image"])
        return _face_features(_image_from_bytes(raw))
    if kind == "video" and att.get("path"):
        results = []
        for frame in _frames_from_video(att["path"]):
            results.extend(_face_features(frame))
        return results[:24]
    if kind == "audio":
        raise ValueError("An audio file does not contain visual face data.")
    raise ValueError("Attach a supported photo/video or enable the camera.")


def enroll_attachment(name: str, attachment: dict, key: bytes, consent_confirmed: bool = False) -> str:
    if not consent_confirmed:
        raise PermissionError("Explicit consent confirmation is required.")
    import cv2
    frames = []
    if attachment.get("kind") == "image" and attachment.get("image"):
        frames = [_image_from_bytes(base64.b64decode(attachment["image"]))]
    elif attachment.get("kind") == "video" and attachment.get("path"):
        frames = _frames_from_video(attachment["path"])
    else:
        raise ValueError("Attach a photo or video of the person to enroll.")
    template, samples = _embedding_mean(frames)
    data = _load(key)
    label = " ".join(name.split())[:80]
    if not label:
        raise ValueError("A non-empty name is required.")
    existing = next((p for p in data["people"] if p.get("name", "").casefold() == label.casefold()), None)
    entry = {"name": label, "embedding": template, "sample_count": samples,
             "consent_confirmed": True, "consent_confirmed_at": time.time(),
             "source": "user-selected local attachment", "updated_at": time.time()}
    if existing:
        data["people"].remove(existing)
    data["people"].append(entry)
    _save(key, data)
    return f"Enrolled {label} in the encrypted local people database using {samples} detected face sample(s). Recognition is probabilistic, not guaranteed. The source media was not stored by this module."


def enroll_frame(name: str, frame_bgr, key: bytes, consent_confirmed: bool = False) -> str:
    if not consent_confirmed:
        raise PermissionError("Explicit consent confirmation is required.")
    template, samples = _embedding_mean([frame_bgr])
    data = _load(key)
    label = " ".join(name.split())[:80]
    if not label:
        raise ValueError("A non-empty name is required.")
    data["people"] = [p for p in data["people"] if p.get("name", "").casefold() != label.casefold()]
    data["people"].append({"name": label, "embedding": template, "sample_count": samples,
                           "consent_confirmed": True, "consent_confirmed_at": time.time(),
                           "source": "live camera frame", "updated_at": time.time()})
    _save(key, data)
    return f"Enrolled {label} using a live camera frame. Profile stored encrypted; the captured frame itself was not saved by this module."


def compare_embedding(embedding, data):
    """Pure helper for tests; only enrolled identities can be returned."""
    import numpy as np
    matches = []
    for person in data.get("people", []):
        other = np.asarray(person.get("embedding", []), dtype=np.float32)
        current = np.asarray(embedding, dtype=np.float32)
        if current.shape == other.shape and current.size:
            score = float(np.dot(current, other) / max(1e-8, np.linalg.norm(current) * np.linalg.norm(other)))
            matches.append((score, person.get("name", "")))
    matches.sort(reverse=True)
    if not matches or matches[0][0] < COSINE_THRESHOLD:
        return {"status": "unknown", "score": matches[0][0] if matches else None, "name": None}
    if len(matches) > 1 and matches[0][0] - matches[1][0] < MARGIN_THRESHOLD:
        return {"status": "ambiguous", "score": matches[0][0], "name": None}
    return {"status": "matched", "score": matches[0][0], "name": matches[0][1]}


def recognize_frame(frame_bgr, key: bytes) -> list[dict]:
    data = _load(key)
    detected = _face_features(frame_bgr)
    return [{"box": item["box"], **compare_embedding(item["embedding"], data)} for item in detected]



def recognize_live_frame(app, key: bytes) -> str:
    if not getattr(getattr(app, "eyes", None), "on", False):
        raise ValueError("Turn the camera on first, then try 'recognize people in camera'.")
    frame = getattr(app.eyes, "full", None)
    if frame is None:
        import time
        deadline = time.time() + 4
        while frame is None and time.time() < deadline:
            time.sleep(0.1)
            frame = getattr(app.eyes, "full", None)
    if frame is None:
        raise ValueError("No current camera frame is available.")
    results = recognize_frame(frame, key)
    if not results:
        return "No face was detected in the current frame."
    lines = []
    for i, result in enumerate(results, 1):
        if result["status"] == "matched":
            lines.append(f"Face {i}: appears to match enrolled profile {result['name']} (similarity {result['score']:.3f}); confirm identity if it matters.")
        elif result["status"] == "ambiguous":
            lines.append(f"Face {i}: ambiguous similarity; I will not assign a name.")
        else:
            lines.append(f"Face {i}: no enrolled match; identity left unknown.")
    return "\n".join(lines) + "\nNo camera frame was saved by this operation."


def list_people(key: bytes) -> str:
    data = _load(key)
    if not data["people"]:
        return "No people are enrolled. SKYNET does not automatically identify strangers."
    return "ENROLLED PEOPLE (encrypted local profiles):\n" + "\n".join(
        f"- {p['name']} (consent confirmation recorded {time.strftime('%Y-%m-%d', time.localtime(p.get('consent_confirmed_at', 0)))})"
        for p in data["people"])


def forget_person(name: str, key: bytes) -> str:
    data = _load(key)
    old = len(data["people"])
    data["people"] = [p for p in data["people"] if p.get("name", "").casefold() != name.casefold()]
    if old == len(data["people"]):
        return f"No enrolled profile named {name!r} was found."
    _save(key, data)
    return f"Deleted the encrypted profile for {name}."


def recognize_attachments(attachments, key: bytes) -> str:
    import cv2
    data = _load(key)
    if not data["people"]:
        return "No enrolled profiles are available. Enroll a consenting person first; SKYNET will not name unknown people."
    lines = []
    for att in attachments:
        if att.get("kind") == "image" and att.get("image"):
            frames = [_image_from_bytes(base64.b64decode(att["image"]))]
        elif att.get("kind") == "video" and att.get("path"):
            frames = _frames_from_video(att["path"])
        else:
            continue
        seen = []
        for frame in frames:
            for found in _face_features(frame):
                result = compare_embedding(found["embedding"], data)
                if result["status"] == "matched":
                    item = f"{result['name']} (similarity {result['score']:.3f})"
                elif result["status"] == "ambiguous":
                    item = "ambiguous match; do not assume an identity"
                else:
                    item = "unmatched face; no identity assigned"
                if item not in seen:
                    seen.append(item)
        lines.append(f"{att.get('name', 'media')}: " + ("; ".join(seen) if seen else "no usable face detected"))
    return "\n".join(lines) if lines else "Attach a photo/video or enable the camera first."


def handle(app, text: str) -> bool:
    import re
    t = (text or "").strip().strip(".!? ")
    if re.fullmatch(r"(?:person |face )?recognition status|show recognition status", t, re.I):
        app.add("AMOL", text); app.say(model_status()); return True
    if re.fullmatch(r"(?:download|install|setup) (?:the )?(?:optional )?(?:face recognition|vision) models", t, re.I):
        app.add("AMOL", text)
        def download_models():
            import subprocess, sys
            script = str(ROOT / "download_vision_models.py")
            try:
                result = subprocess.run([sys.executable, script], capture_output=True, text=True, timeout=360)
                output = (result.stdout + "\n" + result.stderr).strip()[-5000:]
                return output or f"Model downloader exited with code {result.returncode}."
            except Exception as exc:
                return f"Model download failed: {type(exc).__name__}: {str(exc)[:200]}"
        app.ask_yes("download face recognition models", "Download the optional OpenCV Zoo face-detection and face-recognition model files over HTTPS (about tens of MB). No camera will be opened and no personal images will be uploaded. This needs your Yes.", lambda: app.run_action(__import__("powers").Action("Downloading optional face models", download_models)))
        return True
    if re.fullmatch(r"(?:who is enrolled|(?:list|show) (?:enrolled )?(?:people|persons|identities))", t, re.I):
        app.add("AMOL", text)
        try:
            if not app.journal: raise ValueError("Log in to unlock encrypted person memory.")
            app.say(list_people(app.journal.key))
        except Exception as exc: app.say(str(exc))
        return True
    m = re.fullmatch(r"(?:forget|delete|remove) (?:enrolled )?(?:person|profile)\s+(.+)", t, re.I)
    if m:
        name = m.group(1).strip(); app.add("AMOL", text)
        if not app.journal:
            app.say("Log in first; profiles are encrypted with the unlocked memory key.")
        else:
            app.ask_yes("delete person profile", f"Permanently delete the enrolled biometric profile for {name!r}?", lambda: app.run_action(__import__("powers").Action("Deleting person profile", lambda: forget_person(name, app.journal.key))))
        return True
    m = re.fullmatch(r"enroll (?:a )?person\s+(.+?)\s+from (?:the )?camera", t, re.I)
    if m:
        name = m.group(1).strip(); app.add("AMOL", text)
        if not app.journal:
            app.say("Log in first; biometric templates are encrypted with the unlocked memory key."); return True
        def run_camera_enroll():
            try:
                import vision
                frame = vision.capture(app.eyes, wait=4.0)
                return enroll_frame(name, frame, app.journal.key, consent_confirmed=True)
            except Exception as exc:
                return f"Camera enrollment failed: {type(exc).__name__}: {str(exc)[:200]}"
        app.ask_yes("enroll person", f"Confirm that {name!r} has explicitly consented to live-camera face recognition and encrypted profile storage. The frame will not be stored as a photo.", lambda: app.run_action(__import__("powers").Action("Enrolling consented person from camera", run_camera_enroll)))
        return True
    if re.fullmatch(r"(?:recognize|identify) people in (?:the )?(?:live )?camera|who is in front of the camera", t, re.I):
        app.add("AMOL", text)
        if not app.journal:
            app.say("Log in first; identity templates are encrypted locally."); return True
        from powers import Action
        app.run_action(Action("Matching live camera faces only to consented enrolled profiles", lambda: recognize_live_frame(app, app.journal.key)))
        return True
    m = re.fullmatch(r"enroll (?:a )?person\s+(.+)", t, re.I)
    if m:
        name = m.group(1).strip(); app.add("AMOL", text)
        att = next((a for a in getattr(app, "attachments", []) if a.get("kind") in {"image", "video"}), None)
        if att is None:
            app.say("Attach a clear photo/video of the person first. Enrollment requires their explicit consent. A live-camera enrollment can be added from the camera action when supported by your current setup.")
            return True
        if not app.journal:
            app.say("Log in first; biometric templates are encrypted with the unlocked memory key.")
            return True
        # Remove the biometric source from the general attachment tray while awaiting consent.
        # The callback retains the selected item only in memory for this explicit operation.
        app.attachments = [a for a in app.attachments if a is not att]
        def run():
            try: return enroll_attachment(name, att, app.journal.key, consent_confirmed=True)
            except Exception as exc: return f"Enrollment failed: {type(exc).__name__}: {str(exc)[:240]}"
        app.ask_yes("enroll person", f"Confirm that {name!r} has explicitly consented to local face recognition and encrypted profile storage. The media itself will not be stored by this module.", lambda: app.run_action(__import__("powers").Action("Enrolling consented person", run)))
        return True
    if re.fullmatch(r"(?:recognize|identify) (?:the )?(?:enrolled )?(?:person|people|face|faces|identity|identities)(?: in (?:the )?(?:attached )?(?:photo|image|video))?|recognize enrolled people in (?:attached )?(?:photo|video)|identify people in (?:attached )?(?:photo|video)", t, re.I):
        app.add("AMOL", text)
        if not app.journal:
            app.say("Log in first; identity templates are encrypted locally.")
            return True
        from powers import Action
        atts = [a for a in getattr(app, "attachments", []) if a.get("kind") in {"image", "video"}]
        app.attachments = [a for a in app.attachments if a not in atts]
        if atts:
            app.run_action(Action("Matching faces only against consented local profiles", lambda: recognize_attachments(atts, app.journal.key)))
        else:
            app.say("Attach a photo/video first, or use the live recognition command while the camera is on. Unknown people will remain unidentified.")
        return True
    return False
