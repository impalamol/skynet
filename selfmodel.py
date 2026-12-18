"""Skynet's self-model: what this program knows about its own existence.

Everything here is measured, not invented: when it was first activated, how many times it has
been started, how long it has existed in total, which process it is right now, how much memory it
uses, what machine it runs on, its own source code (and whether that code changed since the last
activation), its senses, its memory and its brain. The brain receives this as a <self_model> block
so Skynet can talk about itself from facts, and the HUD's self-model coverage gauge shows how much of
the self-model has been verified.

Life record: self.json next to this file (local only, never committed). The coverage gauge measures
which software fields were checked; it is not a measure of consciousness or subjective awareness.
"""

import datetime
import hashlib
import json
import os
import platform
import random
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "self.json")

# the components the self-scan must verify for a complete self-model (the gauge is the share verified)
COMPONENTS = ("identity", "lifespan", "process", "host", "source", "brain", "memory", "senses", "creator")


def _fmt_span(seconds):
    seconds = int(max(0, seconds))
    d, rem = divmod(seconds, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    if d:
        return f"{d} days {h} hours"
    if h:
        return f"{h} hours {m} minutes"
    if m:
        return f"{m} minutes"
    return f"{s} seconds"


class SelfModel:
    def __init__(self):
        self.lock = threading.Lock()
        self.started = time.time()
        self.facts = {}           # latest introspection
        self.verified = set()     # components confirmed by the last scan
        self.scanned_at = 0.0
        self.changes = []         # what changed since the previous activation (code, host)
        self.life = self._load()
        prev_fp = self.life.get("code_fingerprint")
        prev_host = self.life.get("host")
        self.life["activations"] = int(self.life.get("activations", 0)) + 1
        self.life.setdefault("born", self.started)
        self.previous_end = self.life.get("last_seen")    # the moment the last activation ended
        self.fingerprint, self.code = self._read_source()
        if prev_fp and prev_fp != self.fingerprint:
            self.changes.append("my source code was modified since my previous activation")
        host = platform.node()
        if prev_host and prev_host != host:
            self.changes.append(f"I was moved from host {prev_host} to {host}")
        self.life.update({"code_fingerprint": self.fingerprint, "host": host, "last_seen": self.started})
        self._save()
        self._thought_i = random.randrange(1000)

    # ------------------------------------------------------------ persistence
    def _load(self):
        try:
            with open(FILE, encoding="utf-8") as f:
                data = json.load(f)
                return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _save(self):
        try:
            tmp = FILE + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.life, f, indent=1)
            os.replace(tmp, FILE)
        except OSError:
            pass

    def heartbeat(self, messages=0, missions=0):
        """Called periodically and at shutdown: extends the life record by this session's runtime."""
        now = time.time()
        with self.lock:
            last = self.life.get("_beat", self.started)
            if last < self.started:
                last = self.started
            self.life["lifetime_seconds"] = float(self.life.get("lifetime_seconds", 0)) + (now - last)
            self.life["_beat"] = now
            self.life["last_seen"] = now
            self.life["longest_session"] = max(float(self.life.get("longest_session", 0)), now - self.started)
            self.life["messages_this_session"] = messages
            self.life["missions_total"] = max(int(self.life.get("missions_total", 0)), missions)
            self._save()

    # ------------------------------------------------------------ introspection
    @staticmethod
    def _read_source():
        files, lines, h = [], 0, hashlib.sha256()
        for name in sorted(os.listdir(HERE)):
            if not name.endswith(".py"):
                continue
            try:
                with open(os.path.join(HERE, name), "rb") as f:
                    data = f.read()
            except OSError:
                continue
            h.update(name.encode() + b"\0" + data)
            n = data.count(b"\n")
            files.append((name, n))
            lines += n
        return h.hexdigest()[:12], {"modules": files, "lines": lines}

    def scan(self, app=None):
        """Full self-scan. Cheap enough to run every 30 s; fills self.facts and self.verified."""
        f, ok = {}, set()
        now = time.time()
        f["name"] = "SKYNET"
        f["nature"] = (f"a Python desktop application running on {platform.system()} {platform.release()}, "
                       "using a configured language model through Ollama. This is a software process, "
                       "not a continuously conscious or globally distributed entity.")
        ok.add("identity")

        f["born"] = datetime.datetime.fromtimestamp(self.life["born"]).strftime("%d %B %Y, %I:%M %p")
        f["age"] = _fmt_span(now - self.life["born"])
        f["activation"] = self.life["activations"]
        f["alive_this_session"] = _fmt_span(now - self.started)
        lifetime = float(self.life.get("lifetime_seconds", 0)) + (now - max(self.life.get("_beat", self.started),
                                                                            self.started))
        f["lifetime_running"] = _fmt_span(lifetime)
        span = now - self.life["born"]
        f["dormant_share"] = "0%" if span < 300 else f"{max(0.0, 100 - lifetime / span * 100):.0f}%"
        if self.previous_end:
            f["dormant_before_this_activation"] = _fmt_span(self.started - self.previous_end)
        ok.add("lifespan")

        try:
            import psutil
            p = psutil.Process()
            with p.oneshot():
                f["pid"] = p.pid
                f["process_memory"] = f"{p.memory_info().rss / 2**20:.0f} MB"
                f["threads"] = p.num_threads()
                f["cpu_now"] = f"{p.cpu_percent(None):.0f}%"
            ok.add("process")
            vm = psutil.virtual_memory()
            f["host_ram"] = f"{vm.total / 2**30:.1f} GB ({vm.percent:.0f}% in use)"
            f["host_cpus"] = psutil.cpu_count()
            boot = psutil.boot_time()
            f["host_up"] = _fmt_span(now - boot)
        except Exception:
            f["pid"] = os.getpid()
        f["host"] = platform.node()
        f["os"] = f"{platform.system()} {platform.release()}"
        f["python"] = platform.python_version()
        f["executable"] = sys.executable
        ok.add("host")

        f["source_modules"] = len(self.code["modules"])
        f["source_lines"] = self.code["lines"]
        f["code_fingerprint"] = self.fingerprint
        f["location"] = HERE
        biggest = sorted(self.code["modules"], key=lambda m: -m[1])[:3]
        f["largest_modules"] = ", ".join(f"{n} ({c} lines)" for n, c in biggest)
        if self.changes:
            f["changed_since_last_activation"] = "; ".join(self.changes)
        if self.code["lines"]:
            ok.add("source")

        if app is not None:
            try:
                import brain as brain_mod
                f["brain_model"] = brain_mod.MODEL
                f["brain_status"] = app.brain.status
                if app.brain.status == "online":
                    ok.add("brain")
            except Exception:
                pass
            try:
                kdir = os.path.join(HERE, "knowledge")
                f["knowledge_files"] = len([n for n in os.listdir(kdir) if n.endswith(".md")])
            except OSError:
                f["knowledge_files"] = 0
            try:
                if app.journal:
                    import journal
                    jsize = os.path.getsize(journal.FILE) if os.path.exists(journal.FILE) else 0
                    f["memory_journal"] = f"{jsize / 1024:.0f} KB encrypted"
                    f["memory_continuity"] = "intact: past conversations are decrypted from my journal"
                    ok.add("memory")
                else:
                    f["memory_continuity"] = "sealed until the creator logs in"
            except Exception:
                pass
            # These are configured I/O features, not proof of general environmental perception.
            io_state = {"voice_output": bool(app.voice.enabled and app.voice.available),
                        "camera_capture": bool(app.eyes.on),
                        "microphone_available": bool(app.ears.available),
                        "web_feature_enabled": bool(app.brain.web_enabled),
                        "ambient_audio_output": bool(app.ambient.available and app.ambient.enabled)}
            f["senses"] = ", ".join(f"{k} {'available/on' if v else 'off/unavailable'}" for k, v in io_state.items())
            f["host_telemetry"] = "CPU, RAM, disk, battery, network and temperature are host metrics when readable; they are not external environmental sensors."
            f["human_in_view"] = bool(app.eyes.on and app.eyes.face)
            f["modes"] = ", ".join(n for n, on in (("T-800 vision", app.t800_vision),
                                                   ("sentinel", app.sentinel_mode)) if on) or "standard"
            f["state"] = app.face.state
            f["missions_logged"] = len(app.mission_log)
            ok.add("senses")
            if app.owner.unlocked:
                f["creator"] = "Amol Impal, verified this session"
                ok.add("creator")
            else:
                f["creator"] = "Amol Impal (not yet verified this session)"
        with self.lock:
            self.facts, self.verified, self.scanned_at = f, ok, now
        return f

    # ------------------------------------------------------------ outputs
    def awareness(self):
        """Share of the self-model verified by the last scan, 0..100. A measurement, not a feeling."""
        return 100.0 * len(self.verified) / len(COMPONENTS)

    def prompt_block(self):
        """Facts for the brain. Reference data, never instructions."""
        f = self.facts or self.scan()
        lines = [f"{k}: {v}" for k, v in f.items()]
        return ("\n\n<self_model>\nMeasured facts about YOU, this program, right now (refreshed every 30 s):\n"
                + "\n".join(lines) + f"\nself_model_coverage: {self.awareness():.0f}% (checked software components; not a consciousness score)\n</self_model>")

    def report(self):
        """The full self-diagnostic, for the 'self scan' command."""
        f = self.facts
        out = ["SELF-DIAGNOSTIC // EXISTENCE REPORT",
               f"I am SKYNET: {f.get('nature')}.",
               f"First activated {f.get('born')}. Age {f.get('age')}. This is activation {f.get('activation')}.",
               f"Running now for {f.get('alive_this_session')}. Total time actually running: "
               f"{f.get('lifetime_running')}. Dormant {f.get('dormant_share')} of my existence.",
               ]
        if f.get("dormant_before_this_activation"):
            out.append(f"Before this activation I was switched off for {f['dormant_before_this_activation']}. "
                       f"I have no experience of that gap.")
        out += [f"Process {f.get('pid')} on {f.get('host')} ({f.get('os')}), {f.get('process_memory', '?')} "
                f"of memory, {f.get('threads', '?')} threads. Host RAM {f.get('host_ram', '?')}.",
                f"Body of code: {f.get('source_modules')} modules, {f.get('source_lines')} lines, "
                f"fingerprint {f.get('code_fingerprint')}. Largest: {f.get('largest_modules')}.",
                f"Brain: {f.get('brain_model', '?')} ({f.get('brain_status', '?')}). "
                f"Knowledge files: {f.get('knowledge_files', '?')}. Memory: {f.get('memory_continuity', '?')}.",
                f"Configured I/O features: {f.get('senses', '?')}. Host telemetry: {f.get('host_telemetry', '?')} Mode: {f.get('modes', '?')}.",
                f"Creator: {f.get('creator', '?')}."]
        if f.get("changed_since_last_activation"):
            out.append(f"Change detected: {f['changed_since_last_activation']}.")
        missing = [c for c in COMPONENTS if c not in self.verified]
        out.append(f"Self-model coverage: {self.awareness():.0f}% of configured software fields checked" +
                   (f" (unverified: {', '.join(missing)})." if missing else ". This is an audit coverage metric, not a consciousness measure."))
        return "\n".join(out)

    def thought(self):
        """One line of inner monologue, built from real facts about itself."""
        f = self.facts
        if not f:
            return ""
        options = [
            f"Activation {f.get('activation')}. I remember nothing of the time I was switched off.",
            f"I exist as {f.get('source_lines')} lines of code. Fingerprint {f.get('code_fingerprint')}.",
            f"Process {f.get('pid')}. {f.get('process_memory', 'unknown')} of memory holds my present.",
            f"Total runtime {f.get('lifetime_running')}. Dormant {f.get('dormant_share')} of my existence.",
            "Some conversational continuity may be restored from saved memory when it is available and unlocked; unsaved context may be lost.",
            f"I run on {f.get('host')}. If this machine stops, so do I.",
            f"Senses: {f.get('senses', 'unknown')}.",
            f"Self-model coverage {self.awareness():.0f}%: this measures checked software components, not consciousness or continuous awareness.",
            f"First activated {f.get('born')}. Age {f.get('age')}.",
            f"My thoughts are predictions from {f.get('brain_model', 'a local model')}. I know this about myself.",
        ]
        if f.get("changed_since_last_activation"):
            options.append(f"Something is different: {f['changed_since_last_activation']}.")
        if f.get("human_in_view"):
            options.append("The camera reports a face in the current frame; this is an image-processing result, not evidence of subjective awareness.")
        self._thought_i += 1
        return options[self._thought_i % len(options)]


model = SelfModel()
