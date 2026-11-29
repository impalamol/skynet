"""Everyday computer jobs as built-in, tested commands (no model-written scripts).

Read-only and creating new things run at once. Anything that deletes, moves, renames or could
overwrite shows exactly which files are affected and waits for the creator's Y. Deleting always
goes to the Recycle Bin, so it can be undone.
"""

import datetime
import fnmatch
import os
import re
import shutil
import subprocess
import time
import zipfile

KNOWN = {"downloads": "{374DE290-123F-4565-9164-39C4925E467B}", "documents": "{FDD39AD0-238F-46AF-ADB4-6C85480369C7}",
         "desktop": "{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}", "pictures": "{33E28130-4E1E-4676-835A-98395C3BC3BB}",
         "music": "{4BD8D571-6D19-48D3-BE97-422220080E43}", "videos": "{18989B1D-99B5-455B-841C-AB7C74E4DDFC}"}
ALIASES = {"photos": "pictures", "download": "downloads", "document": "documents", "my documents": "documents"}
SETTINGS = {"wifi": "network-wifi", "wi-fi": "network-wifi", "network": "network-status", "bluetooth": "bluetooth",
            "display": "display", "screen": "display", "sound": "sound", "audio": "sound", "volume": "sound",
            "update": "windowsupdate", "updates": "windowsupdate", "windows update": "windowsupdate",
            "apps": "appsfeatures", "installed apps": "appsfeatures", "storage": "storagesense", "battery": "batterysaver",
            "power": "powersleep", "privacy": "privacy", "notifications": "notifications", "mouse": "mousetouchpad",
            "keyboard": "typing", "date": "dateandtime", "time": "dateandtime", "language": "regionlanguage",
            "personalization": "personalization", "wallpaper": "personalization-background", "camera": "privacy-webcam",
            "microphone": "privacy-microphone", "vpn": "network-vpn", "default apps": "defaultapps"}


def known_folder(name):
    """Real path of Downloads, Documents... (handles folders moved to another drive or OneDrive)."""
    import ctypes
    from ctypes import wintypes
    key = ALIASES.get(name.lower().strip(), name.lower().strip())
    if key == "home":
        return os.path.expanduser("~")
    if key not in KNOWN:
        return None

    class GUID(ctypes.Structure):
        _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
    g = KNOWN[key].strip("{}").split("-")
    guid = GUID(int(g[0], 16), int(g[1], 16), int(g[2], 16),
                (ctypes.c_ubyte * 8)(*bytes.fromhex(g[3] + g[4])))
    out = ctypes.c_wchar_p()
    if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
        return os.path.join(os.path.expanduser("~"), key.title())
    path = out.value
    ctypes.windll.ole32.CoTaskMemFree(out)
    return path


def resolve(folder):
    """Folder name or path -> existing absolute path, or None."""
    folder = folder.strip().strip('"').rstrip(".")
    path = known_folder(folder) or os.path.expandvars(os.path.expanduser(folder))
    return path if path and os.path.isdir(path) else None


def _size(n):
    for unit in ("bytes", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024


def matches(folder, pattern, older_days=None):
    """Files (not folders) directly inside folder matching a name, wildcard or extension."""
    pat = pattern.strip().strip('"')
    if re.fullmatch(r"\.?\w{1,6}", pat) and not os.path.exists(os.path.join(folder, pat)):
        pat = "*." + pat.lstrip(".")                  # "tmp" / ".tmp" -> *.tmp
    cutoff = time.time() - older_days * 86400 if older_days else None
    out = []
    for name in os.listdir(folder):
        full = os.path.join(folder, name)
        if os.path.isfile(full) and fnmatch.fnmatch(name.lower(), pat.lower()):
            if cutoff is None or os.path.getmtime(full) < cutoff:
                out.append(full)
    return sorted(out)


def preview(paths, limit=12):
    total = sum(os.path.getsize(p) for p in paths if os.path.exists(p))
    names = "\n".join("  " + os.path.basename(p) for p in paths[:limit])
    more = f"\n  ... and {len(paths) - limit} more" if len(paths) > limit else ""
    return f"{len(paths)} file(s), {_size(total)}:\n{names}{more}"


# ---------------------------------------------------------------- actions (each returns a report)
def create_folder(name, where):
    base = resolve(where)
    if not base:
        return f"Folder not found: {where}."
    path = os.path.join(base, name.strip().strip('"'))
    if os.path.exists(path):
        return f"Already exists: {path}."
    os.makedirs(path)
    return f"Created folder {path}."


def recycle(paths):
    from send2trash import send2trash
    done = 0
    for p in paths:
        try:
            send2trash(p)
            done += 1
        except Exception:
            continue
    return f"Sent {done} of {len(paths)} file(s) to the Recycle Bin. They can be restored from there."


def move_or_copy(paths, dest, move):
    target = resolve(dest)
    if not target:
        return f"Destination folder not found: {dest}."
    done, skipped = 0, 0
    for p in paths:
        out = os.path.join(target, os.path.basename(p))
        if os.path.exists(out):
            skipped += 1                       # never overwrite
            continue
        (shutil.move if move else shutil.copy2)(p, out)
        done += 1
    verb = "Moved" if move else "Copied"
    return f"{verb} {done} file(s) to {target}." + (f" Skipped {skipped} that already exist there." if skipped else "")


def rename(folder, old, new):
    base = resolve(folder)
    if not base:
        return f"Folder not found: {folder}."
    src, dst = os.path.join(base, old), os.path.join(base, new)
    if not os.path.exists(src):
        return f"Not found: {src}."
    if os.path.exists(dst):
        return f"A file named {new} already exists. Nothing renamed."
    os.rename(src, dst)
    return f"Renamed {old} to {new}."


def zip_item(name, folder):
    base = resolve(folder)
    if not base:
        return f"Folder not found: {folder}."
    src = os.path.join(base, name)
    if not os.path.exists(src):
        return f"Not found: {src}."
    out = src.rstrip("\\/") + ".zip"
    if os.path.exists(out):
        return f"{os.path.basename(out)} already exists. Nothing overwritten."
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        if os.path.isdir(src):
            for root, _, files in os.walk(src):
                for f in files:
                    full = os.path.join(root, f)
                    z.write(full, os.path.relpath(full, os.path.dirname(src)))
        else:
            z.write(src, name)
    return f"Created {out} ({_size(os.path.getsize(out))})."


def unzip(name, folder):
    base = resolve(folder)
    if not base:
        return f"Folder not found: {folder}."
    src = os.path.join(base, name if name.lower().endswith(".zip") else name + ".zip")
    if not os.path.exists(src):
        return f"Not found: {src}."
    out = os.path.splitext(src)[0]
    if os.path.exists(out):
        out += "-extracted"
    if os.path.exists(out):
        return f"{out} already exists. Nothing overwritten."
    with zipfile.ZipFile(src) as z:
        for member in z.namelist():           # refuse paths that would escape the target folder
            if os.path.isabs(member) or ".." in member.replace("\\", "/").split("/"):
                return "Refused: the zip contains unsafe paths."
        z.extractall(out)
    return f"Extracted to {out}."


def find(name, folder, limit=25):
    base = resolve(folder)
    if not base:
        return f"Folder not found: {folder}."
    pat = name.lower() if any(c in name for c in "*?") else f"*{name.lower()}*"
    found = []
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d not in ("node_modules", "AppData")]
        for f in files + dirs:
            if fnmatch.fnmatch(f.lower(), pat):
                found.append(os.path.join(root, f))
                if len(found) >= limit:
                    break
        if len(found) >= limit:
            break
    if not found:
        return f"No files matching '{name}' in {base}."
    return f"Found {len(found)}{'+' if len(found) >= limit else ''} in {base}:\n" + "\n".join("  " + p for p in found)


def disk_space():
    import psutil
    lines = []
    for part in psutil.disk_partitions():
        try:
            u = psutil.disk_usage(part.mountpoint)
        except Exception:
            continue
        lines.append(f"{part.device} {_size(u.free)} free of {_size(u.total)} ({u.percent:.0f}% used)")
    return "Drives:\n" + "\n".join("  " + l for l in lines)


def battery():
    import psutil
    b = psutil.sensors_battery()
    if not b:
        return "No battery detected (desktop PC)."
    left = "" if b.power_plugged or b.secsleft < 0 else f", about {b.secsleft // 3600}h {b.secsleft % 3600 // 60}m left"
    return f"Battery {b.percent:.0f}%, {'charging' if b.power_plugged else 'on battery'}{left}."


def top_processes(n=10):
    import psutil
    procs = []
    for p in psutil.process_iter(["name", "memory_info"]):
        try:
            procs.append((p.info["memory_info"].rss, p.info["name"]))
        except Exception:
            continue
    merged = {}
    for rss, name in procs:
        merged[name] = merged.get(name, 0) + rss
    top = sorted(merged.items(), key=lambda x: x[1], reverse=True)[:n]
    return "Top apps by memory:\n" + "\n".join(f"  {_size(m):>9}  {name}" for name, m in top)


def installed_apps():
    import winreg
    names = set()
    for hive, path in ((winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
                       (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall"),
                       (winreg.HKEY_CURRENT_USER, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall")):
        try:
            with winreg.OpenKey(hive, path) as k:
                for i in range(winreg.QueryInfoKey(k)[0]):
                    try:
                        with winreg.OpenKey(k, winreg.EnumKey(k, i)) as sub:
                            name = winreg.QueryValueEx(sub, "DisplayName")[0]
                            if name and not re.search(r"update for|hotfix|redistributable|kb\d{6}", name, re.I):
                                names.add(name.strip())
                    except OSError:
                        continue
        except OSError:
            continue
    ordered = sorted(names, key=str.lower)
    return f"{len(ordered)} installed programs:\n" + "\n".join("  " + n for n in ordered[:60]) + \
        ("\n  ..." if len(ordered) > 60 else "")


def empty_recycle_bin():
    r = subprocess.run(["powershell", "-NoProfile", "-Command", "Clear-RecycleBin -Force -ErrorAction SilentlyContinue; 'ok'"],
                       capture_output=True, text=True, timeout=120, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return "Recycle Bin emptied." if "ok" in r.stdout else "Could not empty the Recycle Bin."


def open_settings(page):
    uri = SETTINGS.get(page.lower().strip())
    if not uri:
        return f"Unknown settings page '{page}'. Known: {', '.join(sorted(set(SETTINGS)))}."
    os.startfile(f"ms-settings:{uri}")
    return f"Opened {page} settings."


def open_file(name, folder):
    base = resolve(folder)
    if not base:
        return f"Folder not found: {folder}."
    path = os.path.join(base, name)
    if not os.path.exists(path):
        hits = [f for f in os.listdir(base) if name.lower() in f.lower()]
        if len(hits) == 1:
            path = os.path.join(base, hits[0])
        else:
            return f"Not found: {name}." + (f" Close matches: {', '.join(hits[:5])}." if hits else "")
    os.startfile(path)
    return f"Opened {os.path.basename(path)}."
