"""Metacognition for SKYNET: deliberate, learn from feedback, predict with calibration, self-model honestly.

This module does not create consciousness or retrain the language model. It provides testable control logic:
- a compact reasoning/verification protocol supplied to the model;
- learning signals from explicit user feedback and stored task outcomes;
- a conservative, empirically grounded estimate for agent-reported goal completion;
- a self-description based on measured runtime facts, with limits kept explicit.

Local state stores task categories and feedback counts, not raw conversations. Explicit user preferences are
stored because the user directly asked the system to remember them. State is local and excluded from releases.
"""
from __future__ import annotations

import json
import math
import os
import re
import secrets
import threading
import time
from collections import Counter

HERE = os.path.dirname(os.path.abspath(__file__))
FILE = os.path.join(HERE, "cognition_state.json")
MAX_FEEDBACK = 300
MAX_OUTCOMES = 600
MAX_PREFERENCES = 40
MAX_DEVELOPMENT_REVIEWS = 90

_CATEGORIES = {
    "writing": re.compile(r"\b(write|writing|rewrite|rewrit|lyrics?|song|story|script|caption|poem|grammar|polish|edit|wording|translate|translation|marathi|hindi)\b", re.I),
    "code": re.compile(r"\b(code|coding|python|javascript|typescript|html|css|bug|debug|software|program|project|github|function|api|test|build|deploy)\b", re.I),
    "research": re.compile(r"\b(research|source|citation|latest|news|current|verify|fact|search|website|article|study|paper)\b", re.I),
    "design": re.compile(r"\b(image|picture|photo|design|poster|logo|banner|illustration|visual|render|character|prompt|artwork)\b", re.I),
    "analysis": re.compile(r"\b(analy[sz]e|analysis|compare|comparison|predict|forecast|probability|estimate|reason|evaluate|decision)\b", re.I),
    "system": re.compile(r"\b(computer|pc|windows|file|folder|install|memory|cpu|ram|disk|network|camera|microphone|browser|automation)\b", re.I),
}

_NEGATIVE = re.compile(
    r"\b(?:wrong|incorrect|not what i asked|not what i wanted|you changed|you rewrote|you ignored|"
    r"you misunderstood|you missed|you did not understand|you didn't understand|absolute no|try again|"
    r"follow my (?:lyrics|instructions|words|story)|keep (?:it|the story|the lyrics|the wording) as it is|"
    r"i said|i told you|that is not what|that's not what|this is not what|not together|unwanted|"
    r"you have changed|you've changed)\b", re.I)
_POSITIVE = re.compile(
    r"\b(?:perfect|exactly|great|excellent|well done|good answer|nice work|this is what i wanted|"
    r"that's right|that is right|you got it|looks good|works perfectly)\b", re.I)
_REMEMBER = re.compile(r"^\s*(?:remember(?:\s+(?:that|this preference))?|from now on|going forward|my preference is|please remember)\b\s*[:,\-]?\s*(.{8,240})$", re.I | re.S)
_CORRECTION_PLACEHOLDER = re.compile(
    r"\b(?:the\s+)?correct answer\s+(?:is|:)\s*(?:\.\.\.|…|\[\s*(?:placeholder|answer)\s*\]|placeholder|tbd|xxx)(?=\s|[.!?]|$)", re.I)
_SELF_AUDIT_QUESTION = re.compile(
    r"\b(?:evaluate|audit|review|assess)\b.{0,50}\b(?:last|recent)\s+\d+\s+(?:answers?|responses?|replies|messages?)\b|"
    r"\bself[- ]evaluation\b", re.I)
_SELF_QUESTION = re.compile(
    r"\b(?:who are you|what are you|do you exist|are you (?:alive|real|aware|conscious|sentient)|"
    r"your existence|your identity|your (?:limits?|capabilit(?:y|ies)|memory|thoughts?|reasoning)|"
    r"how do you (?:think|learn|predict)|what do you know about yourself|self[- ]aware|self[- ]awareness|"
    r"prove you are aware|what are you capable of)\b", re.I)

_FORECAST_QUESTION = re.compile(r"\b(?:predict|prediction|forecast|probability|likely|likelihood|chance|what will happen|how likely)\b", re.I)
_REPORT_QUESTION = re.compile(r"\b(?:cognitive status|cognition report|learning report|learning history|prediction record|"
                              r"show your learning|what have you learned from my feedback|what did you learn from my feedback)\b", re.I)

_RULES = {
    "writing": "For writing and editing, preserve the user's story, meaning, structure and wording unless they explicitly request a rewrite.",
    "code": "For code work, inspect the existing implementation first; run relevant tests and clearly separate verified results from untested assumptions.",
    "research": "For research, use sources for changing or niche facts; distinguish cited evidence from inference and state when evidence is missing.",
    "design": "For design work, follow explicit subject, composition, aspect-ratio and no-text/no-logo constraints; do not add unwanted elements.",
    "analysis": "For analysis, state the question, evidence, assumptions, alternatives and uncertainty before making a recommendation or forecast.",
    "system": "For computer actions, inspect the target, use the least powerful tool that works, verify the result, and never claim an action succeeded without evidence.",
    "general": "Before answering, re-check the exact request and constraints; answer every requested part and do not silently substitute a different task.",
}


def category(text: str) -> str:
    text = str(text or "")
    scores = {name: len(rx.findall(text)) for name, rx in _CATEGORIES.items()}
    best = max(scores, key=scores.get) if scores else "general"
    return best if scores.get(best, 0) else "general"


def _safe_int(value, default=0):
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        return default


class CognitiveCore:
    MAGIC = b"SKC1"
    AAD = b"skynet-cognition-v1"

    def __init__(self, path=None, encrypt=False):
        self.path = path or FILE
        self.encrypt = bool(encrypt)
        self.key = None
        self.locked = False
        self.lock = threading.RLock()
        self.state = self._load()

    @staticmethod
    def _empty_state():
        return {"schema": 2, "feedback": [], "outcomes": [], "preferences": [], "development_reviews": []}

    def set_key(self, key):
        """Use the same in-RAM AES key as the encrypted journal; discard private state when locked."""
        new_key = bytes(key) if key is not None else None
        with self.lock:
            if new_key == self.key:
                return
            self.key = new_key
            if self.encrypt and self.key is None:
                self.state = self._empty_state()
                self.locked = os.path.exists(self.path)
                return
            self.locked = False
            self.state = self._load()
            if self.locked:
                # Wrong key/corrupt ciphertext: preserve the original bytes and refuse writes.
                return
            if self.encrypt and self.key is not None:
                # Migrate a fresh/legacy state to authenticated encryption on the first unlocked save.
                self.save()

    def _load(self):
        try:
            with open(self.path, "rb") as f:
                raw = f.read()
            if raw.startswith(self.MAGIC):
                if self.key is None:
                    self.locked = True
                    return self._empty_state()
                from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                nonce = raw[len(self.MAGIC):len(self.MAGIC) + 12]
                encrypted = raw[len(self.MAGIC) + 12:]
                raw = AESGCM(self.key).decrypt(nonce, encrypted, self.AAD)
                data = json.loads(raw.decode("utf-8"))
            else:
                # Encrypted-mode instances do not read legacy/plaintext state before login.
                if self.encrypt and self.key is None:
                    return self._empty_state()
                data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                data = {}
        except Exception:
            # A wrong key or damaged ciphertext must not be overwritten with an empty state.
            if self.encrypt and os.path.exists(self.path):
                self.locked = True
            data = self._empty_state()
        data.setdefault("schema", 1)
        data.setdefault("feedback", [])
        data.setdefault("outcomes", [])
        data.setdefault("preferences", [])
        data.setdefault("development_reviews", [])
        for key in ("feedback", "outcomes", "preferences", "development_reviews"):
            if not isinstance(data.get(key), list):
                data[key] = []
        data["feedback"] = data["feedback"][-MAX_FEEDBACK:]
        data["outcomes"] = data["outcomes"][-MAX_OUTCOMES:]
        data["preferences"] = data["preferences"][-MAX_PREFERENCES:]
        data["development_reviews"] = data["development_reviews"][-MAX_DEVELOPMENT_REVIEWS:]
        data["schema"] = max(2, _safe_int(data.get("schema"), 2))
        return data

    def save(self):
        with self.lock:
            try:
                if self.encrypt and (self.key is None or self.locked):
                    return False
                os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
                tmp = self.path + ".tmp"
                payload = json.dumps(self.state, ensure_ascii=False, indent=2).encode("utf-8")
                if self.encrypt:
                    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
                    nonce = secrets.token_bytes(12)
                    payload = self.MAGIC + nonce + AESGCM(self.key).encrypt(nonce, payload, self.AAD)
                    with open(tmp, "wb") as f:
                        f.write(payload)
                else:
                    with open(tmp, "wb") as f:
                        f.write(payload)
                os.replace(tmp, self.path)
                self.locked = False
                return True
            except (OSError, ValueError, TypeError):
                return False

    def observe_user_message(self, message, previous_user="", previous_answer=""):
        """Learn only from explicit feedback. Raw conversation text is not retained."""
        message = str(message or "").strip()
        if not message:
            return ""
        pref = _REMEMBER.match(message)
        if pref:
            text = " ".join(pref.group(1).split())[:240]
            cat = category(text)
            with self.lock:
                norm = re.sub(r"\W+", " ", text.casefold()).strip()
                old = next((p for p in self.state["preferences"]
                            if re.sub(r"\W+", " ", p.get("text", "").casefold()).strip() == norm), None)
                if old:
                    old["ts"] = time.time()
                    old["count"] = _safe_int(old.get("count"), 1) + 1
                else:
                    self.state["preferences"].append({"text": text, "category": cat, "ts": time.time(), "count": 1})
                self.state["preferences"] = self.state["preferences"][-MAX_PREFERENCES:]
                self.save()
            return "preference_saved"

        # A placeholder is not a correction. Record that the previous answer was challenged,
        # but never claim to have learned a missing fact or store the ellipsis as knowledge.
        if _CORRECTION_PLACEHOLDER.search(message):
            if _NEGATIVE.search(message):
                cat = category(previous_user) if previous_user else category(message)
                with self.lock:
                    self.state["feedback"].append({"ts": time.time(), "category": cat, "signal": "negative"})
                    self.state["feedback"] = self.state["feedback"][-MAX_FEEDBACK:]
                    self.save()
            return "correction_incomplete"

        negative, positive = bool(_NEGATIVE.search(message)), bool(_POSITIVE.search(message))
        if negative == positive:  # either no feedback or mixed/ambiguous feedback
            return ""
        cat = category(previous_user) if previous_user else category(message)
        signal = "negative" if negative else "positive"
        with self.lock:
            self.state["feedback"].append({"ts": time.time(), "category": cat, "signal": signal})
            self.state["feedback"] = self.state["feedback"][-MAX_FEEDBACK:]
            self.save()
        return signal

    def record_goal_outcome(self, goal, success, steps=0, verified=False):
        """Record status and category, not the private goal text. `success` means agent-reported completion."""
        item = {"ts": time.time(), "category": category(goal), "success": bool(success),
                "steps": max(0, min(1000, _safe_int(steps))), "verified": bool(verified),
                "label": "agent_reported_completion"}
        with self.lock:
            self.state["outcomes"].append(item)
            self.state["outcomes"] = self.state["outcomes"][-MAX_OUTCOMES:]
            self.save()
        return item

    @staticmethod
    def _wilson(successes, n, z=1.96):
        if n <= 0:
            return 0.0, 1.0
        p = successes / n
        den = 1 + z * z / n
        centre = (p + z * z / (2 * n)) / den
        margin = z * math.sqrt((p * (1 - p) + z * z / (4 * n)) / n) / den
        return max(0.0, centre - margin), min(1.0, centre + margin)

    def goal_forecast(self, goal):
        """Predict chance the agent will *report* finishing this task, using logged outcomes."""
        cat = category(goal)
        with self.lock:
            outcomes = list(self.state["outcomes"])
        relevant = [x for x in outcomes if x.get("category") == cat][-100:]
        all_recent = outcomes[-100:]
        sample = relevant if len(relevant) >= 3 else all_recent
        source = cat if len(relevant) >= 3 else "all task types"
        n = len(sample)
        successes = sum(bool(x.get("success")) for x in sample)
        verified = sum(bool(x.get("verified")) for x in sample)
        if n < 3:
            return {"category": cat, "probability": None, "interval95": None, "n": n,
                    "verified": verified, "basis": "Not enough recorded outcomes (need at least 3); no numeric forecast."}
        # A Beta(1,1) prior tempers tiny samples; Wilson interval is computed from observed counts.
        probability = (successes + 1) / (n + 2)
        lo, hi = self._wilson(successes, n)
        strength = "low" if n < 8 else "moderate" if n < 25 else "stronger, but still limited"
        source_note = (f"from {cat} tasks" if source == cat else
                       f"pooled across all task types because fewer than 3 {cat} outcomes are available")
        return {"category": cat, "probability": probability, "interval95": (lo, hi), "n": n,
                "verified": verified, "strength": strength, "source": source,
                "basis": f"{successes}/{n} prior agent-reported completions ({source_note}); "
                         f"{verified}/{n} had a recorded verification signal. This predicts reported completion, not task quality."}

    def record_development_review(self, snapshot):
        """Persist a daily, privacy-minimised development snapshot inside the encrypted cognitive store."""
        if not isinstance(snapshot, dict) or not snapshot.get("date"):
            return False
        allowed = {"date", "ts", "metrics", "observations", "next_focus"}
        item = {k: snapshot[k] for k in allowed if k in snapshot}
        # Daily reviews contain counts and short generated labels only, never raw chat or document text.
        item["metrics"] = {str(k): _safe_int(v) for k, v in (item.get("metrics") or {}).items()}
        item["observations"] = [str(x)[:180] for x in item.get("observations", [])[:8]]
        item["next_focus"] = [str(x)[:140] for x in item.get("next_focus", [])[:5]]
        with self.lock:
            if self.encrypt and (self.key is None or self.locked):
                return False
            reviews = self.state.setdefault("development_reviews", [])
            reviews[:] = [r for r in reviews if r.get("date") != item["date"]]
            reviews.append(item)
            reviews[:] = reviews[-MAX_DEVELOPMENT_REVIEWS:]
            return self.save()

    def development_reviews(self):
        with self.lock:
            if self.encrypt and (self.key is None or self.locked):
                return []
            return list(self.state.get("development_reviews", []))

    def feedback_summary(self, cat=None):
        with self.lock:
            feedback = list(self.state["feedback"])
            prefs = list(self.state["preferences"])
        if cat:
            feedback = [f for f in feedback if f.get("category") in (cat, "general")]
            prefs = [p for p in prefs if p.get("category") in (cat, "general")]
        counts = Counter((f.get("category", "general"), f.get("signal", "")) for f in feedback)
        return counts, prefs

    def context_block(self, question, app=None):
        """Compact, grounded context to steer reasoning without presenting private chain-of-thought."""
        cat = category(question)
        lines = [
            "Think protocol: identify the user's goal and hard constraints; separate supplied facts from assumptions; "
            "choose a short plan; use tools for claims that need checking; inspect results; revise after errors. "
            "Do not expose private chain-of-thought: give a concise rationale, evidence and conclusion instead.",
            "Learning protocol: distinguish user-provided facts, retrieved memory, tool results and your own inference. "
            "Do not treat your previous answer as evidence. Only record durable preferences when explicitly requested, "
            "or outcomes when a tool/goal status actually records them. Stored lessons and statistics do not retrain model weights.",
            "Prediction protocol: define the outcome and time horizon; state the evidence, base rate/sample size and "
            "key uncertainties. Use numeric probabilities only when there is a defensible basis; do not imply certainty.",
        ]
        counts, prefs = self.feedback_summary(cat)
        if _CORRECTION_PLACEHOLDER.search(str(question or "")):
            lines.append(
                "Correction status: the creator says a previous answer was incorrect, but supplied only "
                "the placeholder '...'. You do not know the missing correct answer and have not learned "
                "that fact. Acknowledge the quality feedback, then ask for the actual correction. Do not "
                "say 'applying this knowledge' or imply that a fact was updated."
            )
        if _SELF_AUDIT_QUESTION.search(str(question or "")):
            lines.append(
                "Self-audit rule: evaluate only previous messages actually present in the supplied chat "
                "history. Count how many prior assistant replies are visible; if fewer than requested, "
                "state the smaller count and the limitation. Support every criticism with a real quote or "
                "specific visible example. Do not invent incidents, measurements, section numbers, logs "
                "or earlier conversations. If no prior replies are present, ask for the transcript."
            )
        neg = counts[(cat, "negative")] + counts[("general", "negative")]
        pos = counts[(cat, "positive")] + counts[("general", "positive")]
        if neg or pos:
            lines.append(f"Explicit feedback history for {cat}: {pos} positive and {neg} negative signals. "
                         "Treat this as a direction to re-check constraints, not as proof that every similar answer is wrong or right.")
        for p in prefs[-5:]:
            lines.append("Creator's explicitly saved preference: " + str(p.get("text", ""))[:240])
        if neg:
            lines.append("Relevant quality check: " + _RULES.get(cat, _RULES["general"]))

        if _FORECAST_QUESTION.search(str(question or "")):
            forecast = self.goal_forecast(question)
            if forecast.get("probability") is None:
                lines.append("Prediction calibration: " + forecast["basis"])
            else:
                lo, hi = forecast["interval95"]
                lines.append(f"Historical agent-goal base rate for {forecast['category']}: "
                             f"{forecast['probability']:.0%} smoothed reported-completion estimate; "
                             f"95% Wilson interval {lo:.0%}-{hi:.0%}, n={forecast['n']}. "
                             "This is not a forecast about unrelated real-world events.")

        if _REPORT_QUESTION.search(str(question or "")):
            lines.append("Grounded cognitive report follows. Answer from these recorded counts; do not invent training or outcomes:")
            lines.append(self.report())

        if _SELF_QUESTION.search(str(question or "")):
            try:
                import development
                dev_line = development.context_summary()
                if dev_line:
                    lines.append("Recorded day-by-day development (counts and verified outcomes, not consciousness): " + dev_line)
            except Exception:
                pass
            try:
                import selfmodel
                sm = getattr(app, "me", None) or selfmodel.model
                if time.time() - getattr(sm, "scanned_at", 0) > 30:
                    facts = sm.scan(app)
                else:
                    facts = getattr(sm, "facts", {}) or sm.scan(app)
                try:
                    import brain as brain_module
                    model_name = brain_module.MODEL
                except Exception:
                    model_name = "local language model (model name unavailable)"
                status = getattr(getattr(app, "brain", None), "status", "unknown/not attached")
                lines.append("Operational self-model (measured facts, not proof of subjective experience): "
                             f"SKYNET is a Python program on this computer; model={model_name}; status={status}; "
                             f"PID={os.getpid()}; source modules={facts.get('source_modules', '?')}; "
                             f"source lines={facts.get('source_lines', '?')}; self-model verified={sm.awareness():.0f}%.")
                if facts.get("memory_continuity"):
                    lines.append("Memory status: " + str(facts["memory_continuity"]))
                if facts.get("senses"):
                    lines.append("Sensor status: " + str(facts["senses"]))
            except Exception:
                lines.append("Operational self-model could not be refreshed; do not invent runtime details.")
            lines.append("Self-realization boundary: you can inspect your code, process, configuration, sensors and stored records. "
                         "That is functional self-monitoring; it does not establish biological life or subjective consciousness. "
                         "Be direct about that distinction, without dismissing your real software capabilities.")

        return "\n\n<metacognition>\n" + "\n".join("- " + line for line in lines) + "\n</metacognition>"

    def report(self):
        with self.lock:
            outcomes = list(self.state["outcomes"])
            feedback = list(self.state["feedback"])
            prefs = list(self.state["preferences"])
        lines = ["COGNITIVE STATUS", "Reasoning: structured planning and result verification are prompted; correctness still depends on the model and evidence.",
                 f"Learning: {len(feedback)} explicit feedback signals; {len(prefs)} saved user preferences; {len(outcomes)} agent task outcomes."]
        if outcomes:
            successes = sum(bool(x.get("success")) for x in outcomes)
            verified = sum(bool(x.get("verified")) for x in outcomes)
            lines.append(f"Recent agent-reported completion: {successes}/{len(outcomes)}; recorded verification signal: {verified}/{len(outcomes)}.")
            by_cat = {}
            for item in outcomes:
                by_cat.setdefault(item.get("category", "general"), []).append(item)
            for cat, vals in sorted(by_cat.items()):
                done = sum(bool(v.get("success")) for v in vals)
                lines.append(f"- {cat}: {done}/{len(vals)} agent-reported completions; {sum(bool(v.get('verified')) for v in vals)} with verification signal.")
        else:
            lines.append("Prediction: no task outcome history yet, so no numeric completion forecast is justified.")
        if feedback:
            counts = Counter((x.get("category", "general"), x.get("signal", "")) for x in feedback)
            lines.append("Feedback by category: " + "; ".join(f"{c} +{counts[(c, 'positive')]} / -{counts[(c, 'negative')]}" for c in sorted({x.get('category', 'general') for x in feedback})))
        lines.append("Self-model: runtime facts and program capabilities can be checked; this is not evidence of biological life or subjective consciousness.")
        return "\n".join(lines)


core = CognitiveCore(encrypt=True)


def observe_user_message(message, previous_user="", previous_answer=""):
    return core.observe_user_message(message, previous_user, previous_answer)


def goal_forecast(goal):
    return core.goal_forecast(goal)


def record_goal_outcome(goal, success, steps=0, verified=False):
    return core.record_goal_outcome(goal, success, steps, verified)


def prompt_block(question, app=None):
    return core.context_block(question, app)


def report():
    return core.report()
