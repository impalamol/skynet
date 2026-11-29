"""Perimeter watch: Skynet actually guards this PC while Sentinel mode is engaged.

Every few seconds it compares the machine against a baseline taken when Sentinel mode was engaged:
- programs that start which were not running before (and whether they open internet connections)
- new outside network connections, by program
- removable drives (USB sticks, phones) being plugged in or removed
- sustained CPU spikes

It only observes and reports. It never kills, blocks or changes anything on the machine.
"""

import threading
import time

# everyday Windows background processes: not worth an alert
QUIET = {
    "svchost.exe", "conhost.exe", "runtimebroker.exe", "searchprotocolhost.exe", "searchfilterhost.exe",
    "backgroundtaskhost.exe", "dllhost.exe", "wmiprvse.exe", "taskhostw.exe", "audiodg.exe", "smartscreen.exe",
    "sppsvc.exe", "wuauclt.exe", "musnotification.exe", "compattelrunner.exe", "consent.exe", "werfault.exe",
    "msedgewebview2.exe", "python.exe", "pythonw.exe", "ollama.exe", "ollama app.exe", "ollama_llama_server.exe",
    "chrome.exe", "msedge.exe", "crashpad_handler.exe", "git.exe", "git-remote-https.exe", "powershell.exe",
    "cmd.exe", "tasklist.exe", "where.exe", "searchindexer.exe", "textinputhost.exe", "shellexperiencehost.exe",
}


class Perimeter:
    INTERVAL = 4.0

    def __init__(self, report):
        self.report = report          # report(severity, text): called from the watch thread
        self.active = False
        self.events = []              # (ts, severity, text), newest last
        self.started_at = 0.0
        self.checks = 0
        self._lock = threading.Lock()
        self._thread = None

    # ------------------------------------------------------------ control
    def engage(self):
        if self.active:
            return
        self.active = True
        self.started_at = time.time()
        self.checks = 0
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stand_down(self):
        self.active = False

    # ------------------------------------------------------------ observation
    @staticmethod
    def _snapshot():
        import psutil
        procs = {}
        for p in psutil.process_iter(["pid", "name"]):
            try:
                procs[p.info["pid"]] = (p.info["name"] or "?").lower()
            except Exception:
                pass
        remote = set()
        try:
            for c in psutil.net_connections(kind="inet"):
                if c.raddr and c.status == "ESTABLISHED" and c.pid:
                    ip = c.raddr.ip
                    if ip.startswith(("127.", "::1", "10.", "192.168.", "172.16.", "fe80")):
                        continue
                    remote.add((c.pid, ip))
        except Exception:
            pass                       # needs admin on some systems: skip network detail
        drives = set()
        try:
            for d in psutil.disk_partitions(all=False):
                if "removable" in (d.opts or "").lower() or "cdrom" in (d.opts or "").lower():
                    drives.add(d.device)
        except Exception:
            pass
        return procs, remote, drives

    def _emit(self, severity, text):
        with self._lock:
            self.events.append((time.time(), severity, text))
            self.events = self.events[-60:]
        self.report(severity, text)

    def _loop(self):
        import psutil
        try:
            procs, remote, drives = self._snapshot()
        except Exception as e:
            self._emit("fault", f"Perimeter sensors failed: {e}")
            self.active = False
            return
        known_names = set(procs.values())
        hot_since = None
        self._emit("info", f"Perimeter baseline: {len(procs)} processes, {len(remote)} outside connections, "
                           f"{len(drives)} removable drives.")
        while self.active:
            time.sleep(self.INTERVAL)
            if not self.active:
                break
            try:
                now_procs, now_remote, now_drives = self._snapshot()
            except Exception:
                continue
            self.checks += 1
            for pid, name in now_procs.items():
                if pid not in procs and name not in known_names and name not in QUIET:
                    self._emit("warn", f"New program on the perimeter: {name} (pid {pid}).")
                    known_names.add(name)
            for pid, ip in now_remote - remote:
                name = now_procs.get(pid, "?")
                if name not in QUIET:
                    self._emit("warn", f"{name} opened an outside connection to {ip}.")
            for d in now_drives - drives:
                self._emit("alert", f"Removable drive connected: {d}.")
            for d in drives - now_drives:
                self._emit("info", f"Removable drive removed: {d}.")
            cpu = psutil.cpu_percent(None)
            if cpu >= 90:
                hot_since = hot_since or time.time()
                if time.time() - hot_since > 20:
                    top = max(((p.info["name"], p.info["cpu_percent"] or 0) for p in
                               psutil.process_iter(["name", "cpu_percent"])), key=lambda x: x[1], default=("?", 0))
                    self._emit("warn", f"CPU held above 90% for 20 seconds. Heaviest: {top[0]}.")
                    hot_since = time.time() + 300          # do not repeat for 5 minutes
            else:
                hot_since = None if (hot_since or 0) <= time.time() else hot_since
            procs, remote, drives = now_procs, now_remote, now_drives
