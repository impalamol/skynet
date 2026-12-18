"""Local free-model manager for SKYNET (Ollama).

The manager never downloads or switches a model automatically. Model pulls require the Creator's
explicit Yes; activation is blocked when host memory is under pressure. Qwen3.5 4B is a candidate,
not a guaranteed fit for every machine.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
RECOMMENDED_MODEL = "qwen3.5:4b"
SAFE_MODELS = {"qwen3.5:4b", "qwen3.5:2b", "qwen3:4b", "gemma3:4b"}
# Approximate download/storage footprints, not runtime RAM requirements.
MODEL_APPROX_GB = {"qwen3.5:4b": 4.0, "qwen3.5:2b": 3.1, "qwen3:4b": 2.6, "gemma3:4b": 3.3}
# Conservative free-RAM gates: the host also needs memory for Windows, UI and other services.
MODEL_MIN_FREE_RAM_GB = {"qwen3.5:4b": 5.5, "qwen3.5:2b": 4.0, "qwen3:4b": 4.5, "gemma3:4b": 4.5}
MAX_RAM_PERCENT_TO_SWITCH = 88.0


def _ollama_url():
    try:
        import brain
        return brain.URL.rstrip("/")
    except Exception:
        return os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434").rstrip("/")


def installed_models(url=None):
    req = urllib.request.Request((url or _ollama_url()) + "/api/tags")
    with urllib.request.urlopen(req, timeout=5) as response:
        data = json.loads(response.read())
    names = {str(item.get("name", "")) for item in data.get("models", []) if item.get("name")}
    return names | {name.removesuffix(":latest") for name in names}


def resource_snapshot():
    result = {"ram_percent": None, "ram_available_gb": None, "cpu_percent": None,
              "gpu_name": None, "gpu_memory_gb": None, "disk_free_gb": None}
    try:
        import psutil
        vm = psutil.virtual_memory()
        result["ram_percent"] = float(vm.percent)
        result["ram_available_gb"] = round(vm.available / (1024 ** 3), 2)
        result["cpu_percent"] = float(psutil.cpu_percent(interval=0.15))
        result["disk_free_gb"] = round(shutil.disk_usage(str(HERE)).free / (1024 ** 3), 2)
    except Exception:
        pass
    # GPU is reported only when the vendor CLI returns a real device/memory reading.
    nvsmi = shutil.which("nvidia-smi")
    if nvsmi:
        try:
            proc = subprocess.run([nvsmi, "--query-gpu=name,memory.total,memory.free", "--format=csv,noheader,nounits"],
                                  capture_output=True, text=True, timeout=5, check=True,
                                  creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            row = proc.stdout.strip().splitlines()[0].split(",")
            result["gpu_name"] = row[0].strip()
            result["gpu_memory_gb"] = round(float(row[1].strip()) / 1024, 2)
            result["gpu_free_gb"] = round(float(row[2].strip()) / 1024, 2)
        except Exception:
            pass
    return result


def can_activate(model=RECOMMENDED_MODEL, resources=None):
    resources = resources or resource_snapshot()
    ram = resources.get("ram_percent")
    available = resources.get("ram_available_gb")
    if ram is None or available is None:
        return False, "Host RAM could not be measured; model activation is not safe to automate."
    required = MODEL_MIN_FREE_RAM_GB.get(model, 5.0)
    if ram >= MAX_RAM_PERCENT_TO_SWITCH or available < required:
        return False, (f"Not safe to switch yet: RAM usage is {ram:.0f}% with {available:.1f} GB available. "
                       f"Free memory first; this model requires under {MAX_RAM_PERCENT_TO_SWITCH:.0f}% use "
                       f"and at least {required:.1f} GB available by SKYNET's conservative policy.")
    if resources.get("cpu_percent") is not None and resources["cpu_percent"] >= 85:
        return False, f"CPU is busy ({resources['cpu_percent']:.0f}%); wait until the PC is idle."
    return True, f"Host memory gate passed ({available:.1f} GB available, RAM {ram:.0f}%)."


def status(app=None):
    try:
        import brain
        current = brain.MODEL
        service = "online"
        url = brain.URL
    except Exception as exc:
        current, service, url = "UNKNOWN", f"unavailable ({type(exc).__name__})", _ollama_url()
    try:
        installed = installed_models(url)
    except Exception as exc:
        installed = set()
        service = f"offline/unreachable ({type(exc).__name__})"
    res = resource_snapshot()
    ready, reason = can_activate(RECOMMENDED_MODEL, res)
    lines = ["SKYNET LOCAL MODEL STATUS", f"Current model: {current}", f"Ollama: {service}",
             f"Recommended free candidate: {RECOMMENDED_MODEL} (downloaded: {'yes' if RECOMMENDED_MODEL in installed else 'no'}; Apache-2.0; local use has no per-request API fee; about 3.3–4.0 GB download)",
             f"Smaller fallback: qwen3.5:2b (downloaded: {'yes' if 'qwen3.5:2b' in installed else 'no'}; lower memory demand, generally less capable than 4B)",
             f"Installed models: {', '.join(sorted(installed)) if installed else 'none verified'}",
             f"Host RAM: {res['ram_percent'] if res['ram_percent'] is not None else 'UNKNOWN'}% used; "
             f"{res['ram_available_gb'] if res['ram_available_gb'] is not None else 'UNKNOWN'} GB available",
             f"CPU: {res['cpu_percent'] if res['cpu_percent'] is not None else 'UNKNOWN'}%",
             f"GPU: {res['gpu_name'] or 'UNKNOWN'}; free VRAM: {res.get('gpu_free_gb', 'UNKNOWN')} GB",
             f"Disk free: {res['disk_free_gb'] if res['disk_free_gb'] is not None else 'UNKNOWN'} GB",
             "Activation: " + (("READY" if ready else "BLOCKED") if RECOMMENDED_MODEL in installed else "NOT READY — model not downloaded") + " — " + reason]
    if current == RECOMMENDED_MODEL:
        lines.append("The recommended model is already active.")
    elif RECOMMENDED_MODEL in installed:
        lines.append("To switch: say 'switch model to qwen3.5:4b' (activation still checks memory).")
    else:
        lines.append("To download: run install_qwen35_model.bat after reviewing available disk space. Downloading does not switch the active model.")
    return "\n".join(lines)


def pull_recommended(timeout=1800):
    """Pull the allowlisted free model with an explicit user-triggered command; never use shell=True."""
    exe = shutil.which("ollama")
    if not exe:
        return "Ollama CLI was not found on PATH. Start/install Ollama, then run install_qwen35_model.bat."
    try:
        if RECOMMENDED_MODEL in installed_models():
            return f"MODEL ALREADY INSTALLED: {RECOMMENDED_MODEL}. No duplicate download was started."
    except Exception:
        return "Model download blocked: Ollama model inventory could not be verified."
    try:
        free_gb = shutil.disk_usage(str(HERE)).free / (1024 ** 3)
    except OSError:
        free_gb = 0
    if free_gb < 5.0:
        return f"Download blocked: only {free_gb:.1f} GB free on the project drive; at least 5 GB is required."
    try:
        proc = subprocess.run([exe, "pull", RECOMMENDED_MODEL], capture_output=True, text=True,
                              timeout=timeout, check=False,
                              creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        return "Model download timed out. Check Ollama's model list before retrying; a partial download may remain cached."
    except OSError as exc:
        return f"Model download failed to start: {type(exc).__name__}: {str(exc)[:160]}"
    detail = (proc.stdout or proc.stderr or "").strip()[-1000:]
    return (f"MODEL DOWNLOAD {'SUCCEEDED' if proc.returncode == 0 else 'FAILED'}: {RECOMMENDED_MODEL}\n"
            f"Exit code: {proc.returncode}\n{detail}")


def _probe_model(model, timeout=120):
    """Load a candidate briefly and verify it returns text before changing the active preference."""
    body = {
        "model": model,
        "stream": False,
        "keep_alive": "0",
        "messages": [{"role": "user", "content": "Reply with the exact words: SKYNET MODEL CHECK PASSED"}],
        "options": {"num_ctx": 1024, "num_predict": 24, "num_thread": 2, "num_batch": 32, "temperature": 0},
    }
    req = urllib.request.Request(_ollama_url() + "/api/chat", data=json.dumps(body).encode("utf-8"),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as response:
        data = json.loads(response.read())
    content = str((data.get("message") or {}).get("content", "")).strip()
    if not content:
        raise RuntimeError("candidate model returned an empty response")
    return content[:240]


def switch_model(name, app=None):
    model = str(name or "").strip()
    if model not in SAFE_MODELS:
        return "Blocked: choose one of the supported local models: " + ", ".join(sorted(SAFE_MODELS))
    if os.environ.get("SKYNET_MODEL") and os.environ["SKYNET_MODEL"] != model:
        return "Model switch blocked by SKYNET_MODEL environment override. Remove or update that variable first."
    try:
        available = installed_models()
    except Exception as exc:
        return f"Cannot verify installed Ollama models: {type(exc).__name__}."
    if model not in available:
        return f"{model} is not downloaded. Run install_qwen35_model.bat or 'ollama pull {model}' first."
    ready, reason = can_activate(model)
    if not ready:
        return "Model switch blocked. " + reason
    try:
        probe = _probe_model(model)
    except Exception as exc:
        return f"Model switch blocked: candidate failed its live Ollama probe ({type(exc).__name__}: {str(exc)[:140]}). Current model is unchanged."
    import brain
    previous = brain.MODEL
    previous_big = brain.BIG_MODEL
    previous_gpu = brain.GPU_LAYERS
    previous_pref = None
    try:
        size = __import__("re").search(r":(\d+(?:\.\d+)?)b", model)
        big = not size or float(size.group(1)) > 4
        brain.MODEL = model
        brain.BIG_MODEL = big
        brain.GPU_LAYERS = None  # let Ollama decide; do not force a full offload onto a small GPU
        if app is not None:
            previous_pref = app.prefs.get("brain_model")
            app.prefs["brain_model"] = model
            app.save_prefs()
            try:
                app.brain.core._gpu_layers = None
            except Exception:
                pass
        return (f"MODEL SWITCHED: {previous} -> {model}. Live probe passed ({probe[:100]!r}); preference saved. "
                f"Ollama will load it on the next request; GPU offload is automatic. {reason}")
    except Exception as exc:
        brain.MODEL, brain.BIG_MODEL, brain.GPU_LAYERS = previous, previous_big, previous_gpu
        if app is not None:
            try:
                if previous_pref is None:
                    app.prefs.pop("brain_model", None)
                else:
                    app.prefs["brain_model"] = previous_pref
                app.save_prefs()
            except Exception:
                pass
        return f"Model switch failed and the previous model was restored: {type(exc).__name__}: {str(exc)[:160]}"
