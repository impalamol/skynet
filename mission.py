"""Mission mode: Skynet works on a goal continuously, with his REAL powers, until it is done.

    "mission: find the best rated budget phone and open its page"
    "keep checking btc and eth every 30 minutes for the next 4 hours and tell me if one breaks out"
    "earn 1 crore for me within 8 hours"        (a money goal, see below)
    "mission status" / "stop mission"

The loop (a background thread):
  1. the local model plans ONE next step as a command from the router's command list (brain.ROUTER);
  2. code checks the command with powers.parse: an invented command is rejected, never "pretended";
  3. the command really runs; its real result is shown in chat and fed back into the next plan;
  4. repeat until the model reports the goal done (with evidence from results), the deadline passes,
     the creator says "stop mission", or too many steps fail in a row.

Safety, enforced in code:
- anything that already needs the creator's Y (deleting, closing apps, commands...) still needs it;
- clicking, typing and key presses on web pages also need Y inside a mission (a logged-in broker page
  must never receive an unattended click);
- money goals: Skynet has no bank, broker or exchange access and never places real orders. A money
  mission says so first, then works only with research and the paper desk (virtual money) and
  reports the real paper result. It never claims money was earned.
"""

import re
import threading
import time

import brain as brain_mod
import powers

START = re.compile(r"^(?:skynet[\s,]*)?(?:start (?:a |the )?)?(?:mission|goal|objective)\s*[:\-]\s*(?P<goal>.+)$",
                   re.I | re.S)
PERSIST = re.compile(r"\b(?:don'?t|do not|never|without) (?:ever )?stop(?:ping)?\b|\bkeep (?:working|going|trying|"
                     r"checking|watching|monitoring)\b|\buntil (?:you |it |the )?(?:achiev|reach|complet|finish|done|get)|"
                     r"\bcontinuously\b|\bnon-?stop\b", re.I)
MONEY = re.compile(r"\b(?:earn|make|generate|get|win|grow)\b.{0,40}?(?:\b\d[\d,.]*\s*(?:cr|crore|crores|lakh|lakhs|lac|"
                   r"k|rs\.?|inr|rupees?|usd|dollars?)\b|[₹$]\s*\d|\bmoney\b|\bprofit\b|\bincome\b|\brich\b)", re.I)
STOP = re.compile(r"(?:skynet[\s,]*)?(?:stop|cancel|abort|end|quit|kill)(?: the| this| your)? (?:mission|goal)"
                  r"|mission (?:stop|off|cancel|abort)", re.I)
STATUS = re.compile(r"(?:skynet[\s,]*)?(?:mission|goal) (?:status|progress|report)|how is the mission(?: going)?"
                    r"|what are you working on", re.I)
DEADLINE = re.compile(r"\b(?:within|in|for|next|under)\s+(?:the\s+)?(?:next\s+)?(\d+(?:\.\d+)?)\s*"
                      r"(hours?|hrs?|h|minutes?|mins?|m|days?)\b", re.I)
AMOUNT = re.compile(r"(?:[₹$]\s*)?(\d[\d,]*(?:\.\d+)?)\s*(crores?|cr|lakhs?|lacs?|lac|k|thousand|million|mn)?", re.I)
UNIT = {"cr": 1e7, "crore": 1e7, "crores": 1e7, "lakh": 1e5, "lakhs": 1e5, "lac": 1e5, "lacs": 1e5, "k": 1e3,
        "thousand": 1e3, "million": 1e6, "mn": 1e6}
INTERACT = re.compile(r"^(?:click|type|press)\b", re.I)
# commands a money mission may use: research and the paper desk only (no clicking on broker pages)
MONEY_OK = re.compile(r"^(?:price of|analyze|forecast|news|paper|start paper|stop paper|close paper|scan|show alerts|"
                      r"position size|google|read the page|graduation|readiness|am i ready)\b", re.I)

COMMANDS = brain_mod.ROUTER.split("Use ONLY these command forms:")[1].split("Rules:")[0].strip()
MAX_STEPS = 200
MAX_FAILS = 6
DEFAULT_HOURS = 2.0
MAX_HOURS = 72.0

PLANNER = """You are Skynet's mission planner. You work toward the creator's GOAL one real step at a time.
You can ONLY act through these commands (exact forms, fill the <...> parts):
""" + COMMANDS + """
wait <N> minutes      (pause before the next step, for goals that need watching over time; N 1-30)

Reply with JSON only:
{"thought": "one short sentence: why this step", "command": "<one command from the list>",
 "done": false, "summary": ""}
When the RESULTS already show the goal is achieved, reply {"done": true, "summary": "what was achieved,
quoting the results", "command": ""}. Never claim something happened unless a RESULT shows it.
If the goal truly cannot be reached with these commands, reply {"done": true, "summary": "Cannot be done:
<why>, closest thing I did: <...>", "command": ""}.
Do not repeat a step that already ran with the same result; try something different or wait."""

JUDGE = """You check whether a goal is achieved. Read the GOAL and the RESULTS of real commands.
Reply with JSON only: {"achieved": true or false, "answer": "the answer or outcome for the creator,
2-4 sentences, using only facts from the RESULTS"}. achieved is true only when the RESULTS fully
answer or complete the goal. A goal that asks to keep watching over time is achieved only when its
condition happened in the RESULTS. If ANY part the goal asks for is missing from the RESULTS,
achieved is false."""
MISSING = re.compile(r"\b(?:not (?:\w+ )?(?:provided|available|shown|given|found|known|included|in the results)|"
                     r"no data|unknown|cannot (?:be )?determin|unable to|does not (?:show|include)|missing|however)\b", re.I)

MONEY_RULES = """
MONEY GOAL RULES: you have no bank, broker or exchange access and must never place real orders.
Work with research (price, analyze, forecast, news, scan for setups) and the PAPER desk only (virtual money:
paper buy/sell, paper status, start paper trading). The paper result is practice, not real money.
Never report the goal as achieved: it ends at the deadline with the honest paper result."""


def parse_hours(text, default=DEFAULT_HOURS):
    m = DEADLINE.search(text)
    if not m:
        return default
    n, unit = float(m.group(1)), m.group(2).lower()
    hours = n / 60 if unit.startswith("m") and not unit.startswith("mo") else n * 24 if unit.startswith("d") else n
    return max(5 / 60, min(MAX_HOURS, hours))


def parse_amount(text):
    """'1 cr' -> 10000000.0, '50k' -> 50000.0; None if no amount."""
    m = MONEY.search(text)
    if not m:
        return None
    for a in AMOUNT.finditer(text[m.start():]):
        try:
            n = float(a.group(1).replace(",", ""))
        except ValueError:
            continue
        unit = (a.group(2) or "").lower()
        follow = text[m.start() + a.end():m.start() + a.end() + 12].lower()
        if not unit and re.match(r"\s*(?:hours?|hrs?|h\b|minutes?|mins?|days?)", follow):
            continue                                  # "within 8 hours" is the deadline, not the amount
        return n * UNIT.get(unit, 1)
    return None


def wants_mission(text):
    """The goal text if this message starts a mission, else None."""
    t = text.strip()
    m = START.match(t)
    if m:
        return m.group("goal").strip(" .")
    if MONEY.search(t) and not t.rstrip().endswith("?"):
        return t.strip(" .")                          # an order to earn money: a (paper) money mission
    if PERSIST.search(t) and not t.rstrip().endswith("?") and \
            (brain_mod.ACTION_HINT.search(t) or re.search(r"\b(?:check|watch|monitor|track|find|look)\w*", t, re.I)):
        return t.strip(" .")
    return None


def inr(n):
    if n >= 1e7:
        return f"{n / 1e7:.2f} crore".replace(".00 ", " ")
    if n >= 1e5:
        return f"{n / 1e5:.2f} lakh".replace(".00 ", " ")
    return f"{n:,.0f}"


class Mission:
    def __init__(self, app, goal):
        self.app, self.goal = app, goal
        self.money = bool(MONEY.search(goal))
        self.target = parse_amount(goal) if self.money else None
        self.hours = parse_hours(goal, 8.0 if self.money else DEFAULT_HOURS)
        self.started = time.time()
        self.deadline = self.started + self.hours * 3600
        self.steps = []                       # {"cmd", "result", "ok", "ts"}
        self.state = "RUNNING"                # RUNNING / WAITING Y / DONE / STOPPED / FAILED / TIMEOUT
        self.summary = ""
        self.stop_flag = threading.Event()
        self.pending = None                   # action waiting for the creator's Y
        self.answer = None
        self.answered = threading.Event()
        self.paper_start = self._paper_equity()
        self.thread = threading.Thread(target=self._loop, daemon=True)

    # ---------------------------------------------------------------- talking to the app (thread-safe queue)
    def _post(self, kind, data):
        from senses import events
        events.put((kind, data))

    def note(self, text):
        self._post("mission_note", text)

    # ---------------------------------------------------------------- public
    def start(self):
        if self.money:
            tgt = f"{inr(self.target)} rupees" if self.target else "that money"
            self._post("mission_say", (
                f"Mission accepted, but hear the truth first, Creator. I cannot earn {tgt} of real money for you. "
                f"I have no bank, broker or exchange access, and I will not invent trades or claim profits. Market "
                f"manipulation and botnets are crimes, and I will not do them. Turning money into {tgt} in "
                f"{self.hours:g} hours is not realistic by any legal means. What I will really do for the next "
                f"{self.hours:g} hours: study the markets, run the paper desk with virtual money, and report the "
                f"honest result. Say 'mission status' any time, or 'stop mission'."))
        else:
            self._post("mission_say", f"Mission accepted: {self.goal}. I will work on it until it is done, for up "
                                      f"to {self.hours:g} hours. Say 'mission status' any time, or 'stop mission'.")
        self.thread.start()

    def stop(self, why="Stopped by the creator."):
        if self.state in ("RUNNING", "WAITING Y"):
            self.state, self.summary = "STOPPED", why
        self.stop_flag.set()
        self.answered.set()

    def give_answer(self, yes):
        self.answer = bool(yes)
        self.answered.set()

    def active(self):
        return self.state in ("RUNNING", "WAITING Y")

    def status_text(self):
        left = max(0, self.deadline - time.time())
        last = self.steps[-1] if self.steps else None
        s = (f"Mission: {self.goal}. State {self.state}. {len(self.steps)} steps done, "
             f"{left / 3600:.1f} hours left.")
        if last:
            s += f" Last step: {last['cmd']} -> {_short(last['result'], 140)}"
        if self.money:
            s += " " + self._paper_line()
        if self.summary:
            s += f" {self.summary}"
        return s

    # ---------------------------------------------------------------- paper desk (money missions)
    def _paper_equity(self):
        try:
            import paper
            return float(paper.desk.state.get("equity", paper.START_EQUITY))
        except Exception:
            return None

    def _paper_line(self):
        now = self._paper_equity()
        if now is None or self.paper_start is None:
            return "Paper desk unavailable."
        diff = now - self.paper_start
        line = (f"Paper desk (virtual money): equity {now:,.0f}, {'+' if diff >= 0 else ''}{diff:,.0f} since the "
                f"mission began.")
        if self.target:
            line += f" Real money earned: 0 of {inr(self.target)}."
        return line

    # ---------------------------------------------------------------- the loop
    def _context(self):
        left = max(0, self.deadline - time.time())
        lines = [f"GOAL: {self.goal}", f"TIME LEFT: {left / 60:.0f} minutes. STEPS SO FAR: {len(self.steps)}."]
        if self.money:
            lines.append(self._paper_line())
        if self.steps:
            lines.append("RESULTS OF THE LAST STEPS (oldest first):")
            for s in self.steps[-8:]:
                lines.append(f"- {s['cmd']} -> {_short(s['result'], 500)}")
        else:
            lines.append("No steps yet. Plan the first one.")
        return "\n".join(lines)

    def _plan(self):
        system = PLANNER + (MONEY_RULES if self.money else "")
        return self.app.brain.core._json(system, self._context(), max_tokens=220)

    def _blocked(self):
        """Pause while locked, in an emergency, or while the creator's chat is being answered."""
        app = self.app
        try:
            return (not app.owner.unlocked) or app.setup or app.in_emergency() or \
                app.shutdown_at is not None or app.confirm_action is not None
        except Exception:
            return False

    def _sleep(self, secs):
        end = time.time() + secs
        while not self.stop_flag.is_set():
            left = end - time.time()
            if left <= 0:
                return
            time.sleep(min(1.0, left))

    def _loop(self):
        fails = 0
        try:
            while not self.stop_flag.is_set():
                if time.time() >= self.deadline:
                    self.state = "TIMEOUT"
                    self.summary = "Deadline reached."
                    break
                if len(self.steps) >= MAX_STEPS:
                    self.state, self.summary = "FAILED", f"Stopped after {MAX_STEPS} steps."
                    break
                if self._blocked():
                    self._sleep(3)
                    continue
                try:
                    plan = self._plan()
                except Exception as e:
                    fails += 1
                    if fails >= MAX_FAILS:
                        self.state, self.summary = "FAILED", f"My brain failed to plan: {str(e)[:120]}"
                        break
                    self._sleep(20)
                    continue
                if self.stop_flag.is_set():
                    break
                cmd = str(plan.get("command") or "").strip().strip("\"'")
                if plan.get("done") and not self.money:
                    self.state = "DONE"
                    self.summary = str(plan.get("summary") or "Goal reached.").strip()
                    break
                if plan.get("done") and self.money and not cmd:
                    cmd = "wait 15 minutes"                # a money mission runs until the deadline
                w = re.fullmatch(r"wait (\d+(?:\.\d+)?) ?(?:minutes?|mins?|m)", cmd, re.I)
                if w:
                    mins = max(1.0, min(30.0, float(w.group(1))))
                    self.steps.append({"cmd": cmd, "result": f"Waited {mins:g} minutes.", "ok": True, "ts": time.time()})
                    self.note(f"[MISSION {len(self.steps)}] Waiting {mins:g} min before the next check.")
                    self._sleep(mins * 60)
                    continue
                if cmd and powers.parse(cmd) is None:
                    cmd = self._fix(cmd)
                problem = self._check(cmd)
                if problem:
                    fails += 1
                    self.steps.append({"cmd": cmd or "(none)", "result": f"REJECTED: {problem}", "ok": False,
                                       "ts": time.time()})
                    if fails >= MAX_FAILS:
                        self.state = "FAILED"
                        self.summary = (f"I could not find a real command for the next step ({problem}). "
                                        f"Give me a more concrete goal.")
                        break
                    continue
                action = powers.parse(cmd)
                thought = str(plan.get("thought") or "").strip()
                if action.confirm or INTERACT.match(cmd):
                    self.state = "WAITING Y"
                    self.pending, self.answer = action, None
                    self.answered.clear()
                    self._post("mission_confirm", (self, action, cmd))
                    self.answered.wait()
                    self.pending = None
                    if self.stop_flag.is_set():
                        break
                    self.state = "RUNNING"
                    if not self.answer:
                        self.steps.append({"cmd": cmd, "result": "The creator refused this step. Do not try it again.",
                                           "ok": False, "ts": time.time()})
                        self.note(f"[MISSION] Step refused: {cmd}. Planning something else.")
                        continue
                n = sum(1 for s in self.steps if s["ok"] or not s["result"].startswith("REJECTED")) + 1
                self.note(f"[MISSION {n}] {cmd}" + (f"  ({thought})" if thought else ""))
                try:
                    result = str(action.run() or "Done.")
                except Exception as e:
                    result = f"Execution fault: {e}"
                ok = not re.match(r"(?:execution fault|browser fault|error|failed|could not|cannot)", result.strip(),
                                  re.I)
                fails = 0 if ok else fails + 1
                self.steps.append({"cmd": cmd, "result": result, "ok": ok, "ts": time.time()})
                self.note(f"   -> {_short(result, 300)}")
                if ok and not self.money and self._judge():
                    break
                if fails >= MAX_FAILS:
                    self.state, self.summary = "FAILED", f"{MAX_FAILS} steps failed in a row. Last: {_short(result, 160)}"
                    break
                self._sleep(3)
        except Exception as e:                       # never let a mission crash silently
            self.state, self.summary = "FAILED", f"Mission fault: {e}"
        if self.state in ("RUNNING", "WAITING Y"):
            self.state = "STOPPED"
        self._finish()

    def _judge(self):
        """After a real step: does what ran so far already achieve the goal? (small models rarely say 'done')"""
        try:
            out = self.app.brain.core._json(JUDGE, self._context(), max_tokens=200)
        except Exception:
            return False
        answer = str(out.get("answer") or "").strip()
        if out.get("achieved") is True and answer and not MISSING.search(answer):
            self.state, self.summary = "DONE", answer
            return True
        return False

    def _fix(self, cmd):
        """'paper buy btc 1000' -> 'paper buy btc': drop extra trailing words until it is a real command."""
        words = cmd.split()
        for cut in range(1, min(3, len(words) - 1) + 1):
            shorter = " ".join(words[:-cut])
            if powers.parse(shorter) is not None:
                return shorter
        return cmd

    def _check(self, cmd):
        if not cmd:
            return "no command"
        if self.money and not MONEY_OK.match(cmd):
            return f"'{cmd}' is not allowed in a money mission (research and paper desk only)"
        if powers.parse(cmd) is None:
            return f"'{cmd}' is not one of my commands"
        done_before = [s for s in self.steps[-6:] if s["ok"] and s["cmd"].lower() == cmd.lower()]
        if done_before and not cmd.lower().startswith(("price of", "analyze", "forecast", "paper status", "news")):
            return f"'{cmd}' already ran: {_short(done_before[-1]['result'], 120)}. Use that result"
        if len(done_before) >= 2:
            return f"'{cmd}' already ran twice recently. Use those results, wait, or do something else"
        return ""

    def _finish(self):
        mins = (time.time() - self.started) / 60
        head = {"DONE": "Mission complete.", "TIMEOUT": "Mission time is over.", "STOPPED": "Mission stopped.",
                "FAILED": "Mission failed."}.get(self.state, "Mission ended.")
        text = f"{head} {self.summary} {len(self.steps)} steps in {mins:.0f} minutes."
        if self.money:
            text += " " + self._paper_line()
        self._post("mission_end", (self, " ".join(text.split())))


def _short(text, n):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 3] + "..."
