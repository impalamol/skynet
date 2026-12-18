"""Read selected host-computer telemetry when the operating system exposes it.

CPU, RAM, disk, battery, network and temperature are machine metrics, not bodily sensations
or external environmental sensors. Camera and microphone status are reported separately by app.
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
    """Read available host-computer telemetry; missing values remain absent/unknown."""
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
    """Provide a factual host-telemetry block for the language model."""
    r = readings(app)
    try:
        import brain as brain_mod
        model = brain_mod.MODEL
    except Exception:
        model = "the local model"
    parts = []
    if "cpu" in r:
        parts.append(f"CPU usage {r['cpu']:.0f}%")
        parts.append(f"RAM use {r['ram']:.0f}%")
        parts.append(f"Disk use {r['disk']:.0f}%, {r['disk_free_gb']:.1f} GB free")
    if r.get("battery") is not None:
        parts.append(f"Battery {r['battery']:.0f}%" + (", charging" if r["charging"] else ", on battery"))
    parts.append(f"temperature {r['temp_c']:.0f} C" if r.get("temp_c") is not None else
                 "temperature: not readable on this PC")
    if "net" in r:
        parts.append("Web feature " + ("open" if r["net"] else "CUT"))
        parts.append("Camera " + ("open" if r["eye"] else "closed"))
        parts.append("Microphone status " + str(r["ear"]))
    return (f"\n<host_telemetry>\nLanguage model: Ollama ({model}) on this PC. These are host-computer telemetry readings, "
            "not bodily sensations and not external environmental sensors: " + "; ".join(parts) + ". "
            "Use only these exact numbers if they are mentioned. Camera and microphone state are device availability/status, "
            "not continuous perception.\n</host_telemetry>")
