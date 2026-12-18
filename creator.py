"""Local AI image/video generation through ComfyUI. No hosted generation API or per-job token fee.

Models and workflows are user-installed. This module never downloads large model weights silently.
"""
from __future__ import annotations

import json
import os
import random
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUTPUT = HERE / "generated_content"
DEFAULT_URL = os.environ.get("SKYNET_COMFY_URL", "http://127.0.0.1:8188").rstrip("/")
VIDEO_WORKFLOW = os.environ.get("SKYNET_VIDEO_WORKFLOW", str(HERE / "workflows" / "video_api.json"))


def _url(base: str, path: str) -> str:
    return base.rstrip("/") + path


def _get(base: str, path: str, timeout: float = 8):
    req = urllib.request.Request(_url(base, path), headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        return response.read()


def _post(base: str, path: str, payload: dict, timeout: float = 20):
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(_url(base, path), data=data,
                                 headers={"Content-Type": "application/json", "Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        raw = response.read()
    try:
        return json.loads(raw.decode("utf-8", "replace"))
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"ComfyUI returned a non-JSON response for {path}.") from exc


def status(base: str = DEFAULT_URL) -> str:
    try:
        stats = json.loads(_get(base, "/system_stats", 5).decode("utf-8", "replace"))
        info = json.loads(_get(base, "/object_info/CheckpointLoaderSimple", 8).decode("utf-8", "replace"))
        node = info.get("CheckpointLoaderSimple", info)
        req = node.get("input", {}).get("required", {})
        checkpoints = req.get("ckpt_name", [[]])[0] if req.get("ckpt_name") else []
        devices = stats.get("devices", [])
        device_text = ", ".join(str(d.get("name", d.get("type", "device"))) for d in devices) or "device info unavailable"
        video = Path(VIDEO_WORKFLOW).expanduser()
        return (f"ComfyUI connected: {base}. Device(s): {device_text}. Installed checkpoint models: "
                f"{len(checkpoints)}. Video workflow: {'configured' if video.is_file() else 'not configured'}. "
                "Generation runs locally; model availability and speed depend on this PC.")
    except Exception as exc:
        return (f"ComfyUI is not reachable at {base} ({type(exc).__name__}). Install ComfyUI, start its server "
                "on port 8188, and place compatible model weights in its models folders. No cloud API is used.")


def _checkpoint(base: str) -> str:
    try:
        data = json.loads(_get(base, "/object_info/CheckpointLoaderSimple", 8).decode("utf-8", "replace"))
        node = data.get("CheckpointLoaderSimple", data)
        choices = node.get("input", {}).get("required", {}).get("ckpt_name", [[]])[0]
    except Exception as exc:
        raise RuntimeError("Could not inspect ComfyUI checkpoint models. Is ComfyUI running?") from exc
    if not choices:
        raise RuntimeError("ComfyUI has no installed checkpoint model. Install a compatible model before generating images.")
    preferred = os.environ.get("SKYNET_COMFY_IMAGE_CHECKPOINT", "").strip()
    if preferred and preferred in choices:
        return preferred
    # A low-VRAM-friendly checkpoint name is preferred when already installed; no automatic download.
    for item in choices:
        if any(k in str(item).lower() for k in ("sd15", "1.5", "pruned")):
            return item
    return choices[0]


def _image_workflow(prompt: str, negative: str, width: int, height: int, steps: int, seed: int, checkpoint: str):
    return {
        "1": {"class_type": "CheckpointLoaderSimple", "inputs": {"ckpt_name": checkpoint}},
        "2": {"class_type": "CLIPTextEncode", "inputs": {"text": prompt, "clip": ["1", 1]}},
        "3": {"class_type": "CLIPTextEncode", "inputs": {"text": negative, "clip": ["1", 1]}},
        "4": {"class_type": "EmptyLatentImage", "inputs": {"width": width, "height": height, "batch_size": 1}},
        "5": {"class_type": "KSampler", "inputs": {"seed": seed, "steps": steps, "cfg": 7.0,
            "sampler_name": "dpmpp_2m", "scheduler": "karras", "denoise": 1.0,
            "model": ["1", 0], "positive": ["2", 0], "negative": ["3", 0], "latent_image": ["4", 0]}},
        "6": {"class_type": "VAEDecode", "inputs": {"samples": ["5", 0], "vae": ["1", 2]}},
        "7": {"class_type": "SaveImage", "inputs": {"filename_prefix": "SKYNET/image", "images": ["6", 0]}}
    }


def _wait_for_outputs(base: str, prompt_id: str, timeout: int = 1800) -> dict:
    deadline = time.monotonic() + max(30, timeout)
    while time.monotonic() < deadline:
        try:
            history = json.loads(_get(base, "/history/" + urllib.parse.quote(prompt_id), 10).decode("utf-8", "replace"))
            item = history.get(prompt_id)
            if item:
                status_info = item.get("status", {})
                if status_info.get("status_str") == "error":
                    raise RuntimeError("ComfyUI reported that the workflow failed. Inspect its console for the node error.")
                outputs = item.get("outputs", {})
                if outputs:
                    media = []
                    for node_id, node in outputs.items():
                        for key in ("images", "gifs", "videos", "files"):
                            for obj in node.get(key, []) or []:
                                if isinstance(obj, dict) and obj.get("filename"):
                                    media.append(obj)
                    if media:
                        return {"outputs": outputs, "media": media}
                if status_info.get("completed"):
                    return {"outputs": outputs, "media": []}
        except urllib.error.HTTPError as exc:
            if exc.code not in (404,):
                raise
        time.sleep(1.5)
    raise TimeoutError(f"Timed out waiting for ComfyUI after {timeout} seconds. The job may still be in its queue.")


def _save_outputs(base: str, result: dict, stem: str) -> list[str]:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    paths = []
    for i, item in enumerate(result.get("media", []), 1):
        filename = os.path.basename(str(item.get("filename", "output")))
        subfolder = str(item.get("subfolder", ""))
        folder_type = str(item.get("type", "output"))
        query = urllib.parse.urlencode({"filename": filename, "subfolder": subfolder, "type": folder_type})
        raw = _get(base, "/view?" + query, 60)
        if not raw:
            continue
        ext = Path(filename).suffix or ".bin"
        safe_stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem)[:50] or "output"
        dest = OUTPUT / f"{time.strftime('%Y%m%d-%H%M%S')}_{safe_stem}_{i}{ext}"
        with open(dest, "wb") as f:
            f.write(raw)
        paths.append(str(dest))
    return paths


def _submit_wait_save(base: str, workflow: dict, stem: str, timeout: int) -> list[str]:
    try:
        _get(base, "/system_stats", 5)
    except Exception as exc:
        raise RuntimeError(f"Cannot connect to ComfyUI at {base}. Run the local ComfyUI server first.") from exc
    payload = {"prompt": workflow, "client_id": f"skynet-{random.getrandbits(64):016x}"}
    result = _post(base, "/prompt", payload, 30)
    if not result.get("prompt_id"):
        errors = json.dumps(result.get("node_errors", result.get("error", result)))[:1200]
        raise RuntimeError(f"ComfyUI rejected the workflow: {errors}")
    done = _wait_for_outputs(base, str(result["prompt_id"]), timeout=timeout)
    paths = _save_outputs(base, done, stem)
    if not paths:
        raise RuntimeError("ComfyUI finished but returned no recognized output files. Check the workflow has a Save Image/Video node.")
    return paths


def generate_image(prompt: str, width: int = 512, height: int = 512, steps: int = 20,
                   negative: str = "low quality, blurry, deformed, text, watermark", base: str = DEFAULT_URL) -> str:
    prompt = (prompt or "").strip()
    if len(prompt) < 3:
        raise ValueError("Give a descriptive image prompt.")
    width = max(256, min(1024, (int(width) // 64) * 64))
    height = max(256, min(1024, (int(height) // 64) * 64))
    steps = max(1, min(35, int(steps)))
    checkpoint = _checkpoint(base)
    workflow = _image_workflow(prompt[:4000], str(negative)[:1000], width, height, steps,
                               random.randrange(1, 2**31 - 1), checkpoint)
    paths = _submit_wait_save(base, workflow, "image", timeout=1800)
    return "Image generation complete.\n" + "\n".join(paths) + f"\nModel: {checkpoint}; size: {width}x{height}. Saved locally."


def _load_video_workflow(path: str) -> dict:
    file = Path(path).expanduser().resolve()
    if not file.is_file():
        raise FileNotFoundError(
            "No video workflow is configured. In ComfyUI, load a compatible text-to-video or image-to-video "
            "workflow and choose 'Save (API format)'. Set SKYNET_VIDEO_WORKFLOW to that JSON file. Video models "
            "are large and must be installed locally; SKYNET will not download them silently.")
    if file.stat().st_size > 15 * 1024 * 1024:
        raise ValueError("Workflow JSON is larger than 15 MB.")
    data = json.loads(file.read_text(encoding="utf-8"))
    workflow = data.get("prompt", data)
    if not isinstance(workflow, dict) or not workflow or not all(isinstance(v, dict) and "class_type" in v for v in workflow.values()):
        raise ValueError("This does not look like a ComfyUI API-format workflow. Export using 'Save (API format)'.")
    return workflow


def _insert_prompt(workflow: dict, prompt: str) -> dict:
    graph = json.loads(json.dumps(workflow))
    placeholder_found = False
    for node in graph.values():
        inputs = node.get("inputs", {})
        for key, value in list(inputs.items()):
            if isinstance(value, str) and "{{PROMPT}}" in value:
                inputs[key] = value.replace("{{PROMPT}}", prompt)
                placeholder_found = True
    if not placeholder_found:
        candidates = []
        for node_id, node in graph.items():
            ctype = str(node.get("class_type", "")).lower()
            inputs = node.get("inputs", {})
            if "text" in inputs and isinstance(inputs["text"], str) and any(k in ctype for k in ("cliptextencode", "textencode", "prompt")):
                title = str(node.get("_meta", {}).get("title", "")).lower()
                existing = inputs["text"].lower()
                if "negative" not in title and "negative prompt" not in title:
                    score = 0
                    if "positive" in title: score += 10
                    if "negative" in existing or "low quality, worst quality" in existing: score -= 10
                    if not existing.strip(): score += 3
                    candidates.append((score, str(node_id), inputs))
        if not candidates:
            raise ValueError("Could not locate a positive text prompt in the video workflow. Put {{PROMPT}} in its positive prompt field.")
        candidates.sort(key=lambda item: (-item[0], item[1]))
        candidates[0][2]["text"] = prompt
    # Randomize explicit seed fields so repeated generations can differ.
    for node in graph.values():
        inputs = node.get("inputs", {})
        for key in ("seed", "noise_seed"):
            if key in inputs and isinstance(inputs[key], (int, float)):
                inputs[key] = random.randrange(1, 2**31 - 1)
    return graph


def generate_video(prompt: str, workflow_path: str | None = None, base: str = DEFAULT_URL,
                   timeout: int = 10_800) -> str:
    prompt = (prompt or "").strip()
    if len(prompt) < 3:
        raise ValueError("Give a descriptive video prompt.")
    path = workflow_path or VIDEO_WORKFLOW
    workflow = _insert_prompt(_load_video_workflow(path), prompt[:4000])
    paths = _submit_wait_save(base, workflow, "video", timeout=timeout)
    return "Video workflow complete.\n" + "\n".join(paths) + "\nOutput saved locally. Check the workflow's output node if you expected an MP4/GIF and received another format."
