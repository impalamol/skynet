"""Download and hash-verify optional OpenCV Zoo face models for local recognition.

Only run on explicit user request. The two files are model weights, not executable code.
The SHA-256 values are from the OpenCV Zoo model files' published file metadata.
Review upstream model licences before commercial deployment.
"""
from __future__ import annotations
import hashlib
import os
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TARGET = ROOT / "models"
FILES = {
    "face_detection_yunet_2023mar.onnx": {
        "url": "https://huggingface.co/opencv/opencv_zoo/resolve/main/models/face_detection_yunet/face_detection_yunet_2023mar.onnx",
        "sha256": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    },
    "face_recognition_sface_2021dec.onnx": {
        "url": "https://huggingface.co/opencv/opencv_zoo/resolve/main/models/face_recognition_sface/face_recognition_sface_2021dec.onnx",
        "sha256": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
    },
}


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def main():
    TARGET.mkdir(parents=True, exist_ok=True)
    for name, spec in FILES.items():
        dest = TARGET / name
        if dest.exists():
            digest = sha256_file(dest)
            if digest == spec["sha256"]:
                print(f"Already present and verified: {name}")
                continue
            print(f"Existing {name} has a different SHA-256. It was not overwritten. Move it aside manually if you want to replace it.", file=sys.stderr)
            return 1
        temp = dest.with_suffix(dest.suffix + ".download")
        print(f"Downloading and verifying {name} from the OpenCV Zoo mirror over HTTPS...")
        request = urllib.request.Request(spec["url"], headers={"User-Agent": "SKYNET-local-model-setup/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=120) as response, open(temp, "wb") as out:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
            digest = sha256_file(temp)
            if digest != spec["sha256"]:
                raise ValueError(f"SHA-256 mismatch; expected {spec['sha256']}, received {digest}")
            os.replace(temp, dest)
            print(f"Saved and verified {dest}")
        except Exception as exc:
            try: temp.unlink(missing_ok=True)
            except Exception: pass
            print(f"FAILED {name}: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 1
    print("All optional face models are verified. Run 'recognition status' inside SKYNET.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
