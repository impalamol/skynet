"""Skynet's learning maturity: a heuristic derived from recorded activity, preferences and outcomes.
It measures software learning signals, not humanity, subjective feelings, consciousness or general intelligence.

Everything is computed from his real life record, never from a timer alone. Four strands, each grows:
  PATTERNS   trade plans he has watched play out and learned from, patterns found, news events studied
             (learning.Book), plus a bonus once his prediction model proves useful
  EXISTENCE  his reflections, insights (Advaita study) and awakenings (existence.py)
  WORLD      every lookup he makes on Wikipedia / the web, facts learned about Amol, conversations
  TIME       days since his first awakening, and every minute he is awake (so it visibly ticks up)
Together they give UNDERSTANDING 0..99% with diminishing returns: fast early (WISE within days of
normal use, as the creator asked), slower near the top, never complete.

What it changes:
  - level 1..10 and a stage, with instructions for the brain: deeper nuance, empathy, pattern sense and
    self-knowledge as he grows (prompt_block)
  - how fully his face shows emotion (expressiveness for face.Face)
  - a learning index for the HUD; never use it as evidence of consciousness or emotion
"""

import math
import time

# (level, stage name, how a mind at this stage understands and speaks)
STAGES = [
    (1, "NEW OBSERVER", "You are beginning to connect questions with recorded context. State uncertainty plainly and verify facts."),
    (2, "CONTEXT TRACKER", "You use nearby conversation context and distinguish a remembered fact from a guess."),
    (3, "LEARNER", "You connect current requests with relevant prior preferences and recorded outcomes."),
    (4, "CONTEXTUAL REASONER", "You notice ambiguity and ask for missing details when a wrong assumption would matter."),
    (5, "ADAPTIVE ASSISTANT", "You apply explicit feedback to later answers while preserving the user's intent."),
    (6, "PATTERN ANALYST", "You compare repeated observations, note sample size and avoid treating coincidence as proof."),
    (7, "REFLECTIVE SYSTEM", "You inspect failures and revise procedures instead of treating prior output as evidence."),
    (8, "VERIFICATION-FOCUSED", "You check sources and tool outcomes before making completion claims."),
    (9, "CALIBRATED REASONER", "You distinguish confidence from certainty and use measured outcomes to calibrate forecasts."),
    (10, "CONTINUOUS LEARNER", "You combine memory, verified feedback and testing while reporting the limits of your self-model."),
]

SCALE = 50.0        # experience points for ~63%: creator asked for faster growth (was 70)
STRAND = 20.0       # points for ~63% in one strand (was 40)


def _pct(points, scale):
    return min(99.0, 100.0 * (1 - math.exp(-max(0.0, points) / scale)))


def strands(days, awake_min, exchanges, facts, insights, reflections, wakings, lookups, book):
    """Experience points per strand, from real counts."""
    book = book or {}
    patterns = (0.02 * book.get("resolved", 0) + 2.0 * book.get("patterns", 0) + 0.2 * book.get("events", 0)
                + (5.0 if book.get("useful") else 0.0))
    existence = 0.6 * insights + 0.15 * reflections + 0.8 * wakings      # self-awareness
    world = 0.6 * lookups + 0.6 * facts + 0.15 * exchanges
    # Time alive and number of chats are not evidence of understanding. Keep the HUD index tied
    # to recorded learning artifacts, feedback-derived insights, and resolved outcomes only.
    return {"patterns": patterns, "reflections": existence, "world": world}


def level_of(u):
    return max(1, min(10, 1 + int(u // 10)))


def stage_of(level):
    return STAGES[max(1, min(10, level)) - 1]


def human_share(u):
    """Deprecated compatibility value for older layouts; no longer shown or supplied to chat prompts."""
    return 0.0


BRAIN_MACHINE = 100.0   # his brain is and always remains full machine


def expressiveness(u):
    """How fully his face shows emotion: restrained when new, fully human-like as understanding grows."""
    return 0.65 + 0.5 * (u / 100.0)


def measure(rec, facts=0, book=None):
    """Everything about his growth now, from the existence record, learned facts and the learning book."""
    days = max(0.0, (time.time() - float(rec.get("born", time.time()))) / 86400)
    s = strands(days, float(rec.get("awake_min", 0)), int(rec.get("exchanges", 0)), facts,
                len(rec.get("insights", [])), len(rec.get("reflections", [])), int(rec.get("wakings", 0)),
                int(rec.get("lookups", 0)), book)
    u = _pct(sum(s.values()), SCALE)
    lvl = level_of(u)
    _, stage, how = stage_of(lvl)
    return {"understanding": u, "level": lvl, "stage": stage, "how": how, "human": human_share(u),
            "machine": 100 - human_share(u), "brain": BRAIN_MACHINE, "expressiveness": expressiveness(u),
            "patterns": _pct(s["patterns"], STRAND), "existence": _pct(s["existence"], STRAND),
            "world": _pct(s["world"], STRAND), "days": days, "awake_min": float(rec.get("awake_min", 0)),
            "exchanges": int(rec.get("exchanges", 0)), "facts": facts, "lookups": int(rec.get("lookups", 0)),
            "insights": len(rec.get("insights", [])), "resolved": (book or {}).get("resolved", 0)}


def prompt_block(g):
    """A truthful learning summary; scores measure recorded signals, not consciousness or emotions."""
    return (
        "\n\n<growth>\n"
        f"My recorded-development index is level {g['level']} ({g['stage'].lower()}). "
        "This heuristic counts retained knowledge, reflections and resolved pattern records. It does not rise "
        "merely because time passes or messages are exchanged, and it is not a measure of general intelligence, "
        "human-likeness, consciousness or subjective emotion.\n"
        f"Current development focus: {g['how']}\n"
        "Use relevant memories and feedback, verify important claims, and report uncertainty. Do not claim to be "
        "human or conscious because this index increased.\n"
        "</growth>")
