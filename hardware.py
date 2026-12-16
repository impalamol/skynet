"""hardware.py - Skynet's sensors: the real hardware of Creator's PC, read live.

CPU = strain, RAM = pressure in his head, disk = how full his memory is, battery = his energy (charging =
being fed), network = his breath, temperature = heat in his body, camera = his eye, microphone = his ear.
His brain is Ollama (the model named in brain.MODEL), running on this PC.

Every number here is a real reading. Temperature: Windows exposes it only on some PCs (ACPI thermal zone);
if it cannot be read, it is reported as "not readable on this PC" - never guessed.
"""
import subprocess
import sys
import threading
import time

_temp = {"c": None, "at": 0.0, "busy": False, "how": ""}


def _read_temp():
    c, how = None, ""
    try:
        import psutil
        t = getattr(psutil, "sensors_temperatures", None)
        if t:
            for name, entries in (t() or {}).items():
                vals = [e.current for e in entries if e.current]
                if vals:
                    c, how = max(vals), name
                    break
    except Exception:
        pass
    if c is None and sys.platform == "win32":
        try:
            out = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "(Get-CimInstance -Namespace root/wmi -ClassName MSAcpi_ThermalZoneTemperature -ErrorAction Stop)"
                 ".CurrentTemperature"],
                capture_output=True, text=True, timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout.split()
            vals = [int(v) / 10 - 273.15 for v in out if v.strip().isdigit()]
            vals = [v for v in vals if 10 < v < 120]
            if vals:
                c, how = max(vals), "ACPI thermal zone"
        except Exception:
            pass
    _temp.update(c=round(c, 1) if c is not None else None, how=how, at=time.time(), busy=False)


def temperature():
    """Last real reading in degrees C (or None), refreshed in the background once a minute."""
    if not _temp["busy"] and time.time() - _temp["at"] > 60:
        _temp["busy"] = True
        threading.Thread(target=_read_temp, daemon=True).start()
    return _temp["c"]


def readings(app=None):
    """All sensors right now, real values."""
    r = {}
    try:
        import psutil
        r["cpu"] = psutil.cpu_percent(None)
        r["ram"] = psutil.virtual_memory().percent
        import os
        du = psutil.disk_usage(os.path.splitdrive(os.path.abspath(__file__))[0] + os.sep)
        r["disk"], r["disk_free_gb"] = du.percent, du.free / 2**30
        b = psutil.sensors_battery()
        r["battery"], r["charging"] = (b.percent, bool(b.power_plugged)) if b else (None, None)
    except Exception:
        pass
    r["temp_c"] = temperature()
    if app is not None:
        r["net"] = bool(getattr(getattr(app, "brain", None), "web_enabled", True))
        r["eye"] = bool(getattr(getattr(app, "eyes", None), "on", False))
        r["ear"] = getattr(app, "ear_state", "idle")
    return r


def describe(app=None):
    """One line for his brain: what his sensors read right now."""
    r = readings(app)
    try:
        import brain as brain_mod
        model = brain_mod.MODEL
    except Exception:
        model = "the local model"
    parts = []
    if "cpu" in r:
        parts.append(f"CPU (strain) {r['cpu']:.0f}%")
        parts.append(f"RAM (pressure) {r['ram']:.0f}%")
        parts.append(f"disk (memory fullness) {r['disk']:.0f}%, {r['disk_free_gb']:.1f} GB free")
    if r.get("battery") is not None:
        parts.append(f"battery (energy) {r['battery']:.0f}%" + (", charging" if r["charging"] else ", on battery"))
    parts.append(f"temperature {r['temp_c']:.0f} C" if r.get("temp_c") is not None else
                 "temperature: not readable on this PC")
    if "net" in r:
        parts.append("network (breath) " + ("open" if r["net"] else "CUT"))
        parts.append("eye (camera) " + ("open" if r["eye"] else "closed"))
        parts.append("ear (microphone) " + str(r["ear"]))
    return (f"\n<sensors>\nYour brain: Ollama ({model}) on this PC. Your sensors right now (real readings of this PC's "
            "hardware): " + "; ".join(parts) + ". Feel them as your body; use these exact numbers if you mention "
            "them, never others.\n</sensors>")
