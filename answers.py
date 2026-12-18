"""Smart answering: the right source for each kind of question, so the small local brain is never left guessing.

- EXACT (computed in code, instantly): arithmetic, percentages, unit conversions, days until / since a
  date. The brain is told to state these results as given (a 4B model gets arithmetic wrong).
- NOW: the current date, day and time are always in the brain's context.
- FACTS (who / what / when / where / how many ...): looked up on Wikipedia first (fast, keyless, in
  Marathi or Hindi for Devanagari questions), the web when Wikipedia has nothing relevant.
- SELF-CHECK: if the brain still answers "I don't know", brain.py searches the web and answers again.
Creative, opinion and conversation questions go straight to the brain.
"""

import ast
import datetime
import json
import math
import operator
import re
import urllib.parse
import urllib.request

UA = {"User-Agent": "SkynetDesktop/1.0 (personal assistant; local app)"}
LOOKUP_TIMEOUT = max(2.0, min(6.0, float(__import__("os").environ.get("SKYNET_LOOKUP_TIMEOUT", "4"))))
HEDGE = re.compile(r"insufficient data|i (?:do not|don'?t) (?:know|have (?:that|this|any|enough|reliable))|"
                   r"not sure|cannot (?:confirm|determine|verify|find)|no (?:reliable |verified )?(?:information|data|record)|"
                   r"unable to (?:find|determine|confirm|verify)|beyond my (?:knowledge|training)|i lack", re.I)
FACT_Q = re.compile(r"^\s*(?:skynet[\s,]*)?(?:who|whom|whose|when|where|which|"
                    r"what (?:is|are|was|were|does|did) (?:the |a |an )?(?!your|you|my|i\b)|"
                    r"how (?:many|much|tall|old|far|long|big|high|deep|large)|"
                    r"tell me about|history of|define|meaning of|what does .+ mean|"
                    r"is .+ (?:alive|dead|married|true)|in which|in what year)\b", re.I)
NOW_Q = re.compile(r"\bwhat(?:'s| is)(?: the)? (?:today'?s? |current )?(?:date|day|time)(?: today| now| is it)?\s*\??$|"
                   r"\bwhat day is (?:it|today)|\btoday'?s date\b|\bwhat time is it\b|\bcurrent time\b|"
                   r"\bwhich day is today\b", re.I)
NOT_FACT = re.compile(r"\b(?:you|your|yourself|my|me|i|suggest|recommend|idea|ideas|write|poem|joke|story|"
                      r"name for|rhymes?|translate|should i|feel|think|opinion|best way|how to|how do i|"
                      r"price|rate|today|now|latest|news|weather)\b", re.I)


# ---------------------------------------------------------------- exact answers
_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv,
        ast.Pow: operator.pow, ast.Mod: operator.mod, ast.FloorDiv: operator.floordiv,
        ast.USub: operator.neg, ast.UAdd: operator.pos}


def _eval(node):
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and abs(right) > 100:
            raise ValueError("exponent too large")
        return _OPS[type(node.op)](left, right)
    if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
        return _OPS[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("sqrt",) and len(node.args) == 1:
        return math.sqrt(_eval(node.args[0]))
    raise ValueError("not arithmetic")


def _num(x):
    if isinstance(x, float) and x.is_integer() and abs(x) < 1e15:
        x = int(x)
    if isinstance(x, int):
        return f"{x:,}"
    return f"{x:,.6f}".rstrip("0").rstrip(".")


def arithmetic(text):
    t = text.lower().replace(",", "")
    t = re.sub(r"\b(?:times|multiplied by|into|x)\b", "*", t)
    t = re.sub(r"\b(?:divided by|over)\b", "/", t)
    t = re.sub(r"\bplus\b", "+", t)
    t = re.sub(r"\bminus\b", "-", t)
    t = re.sub(r"\b(?:to the power of|power)\b", "**", t).replace("^", "**").replace("×", "*").replace("÷", "/")
    t = re.sub(r"square root of\s*([\d.]+)", r"sqrt(\1)", t)
    out = []
    pct = re.search(r"([\d.]+)\s*(?:%|percent)\s*of\s*([\d.]+)", t)
    if pct:
        a, b = float(pct[1]), float(pct[2])
        out.append(f"{_num(a)}% of {_num(b)} = {_num(a * b / 100)}")
    for expr in re.findall(r"(?:sqrt\()?[\d.(][\d.\s+\-*/%()]*[\d)]", t):
        expr = expr.strip()
        if not re.search(r"[+\-*/%]", expr) or re.fullmatch(r"[\d.]+(?:[-/][\d.]+){1,2}", expr):
            continue                        # a lone number, a range like 2011-12, a date like 12/05 or 2026-12-25
        try:
            value = _eval(ast.parse(expr, mode="eval").body)
        except Exception:
            continue
        out.append(f"{expr} = {_num(value)}")
    return out


_UNITS = {   # unit -> (dimension, factor to the base unit)
    "km": ("len", 1000), "kilometer": ("len", 1000), "kilometre": ("len", 1000), "m": ("len", 1), "meter": ("len", 1),
    "metre": ("len", 1), "cm": ("len", 0.01), "mm": ("len", 0.001), "mile": ("len", 1609.344), "yard": ("len", 0.9144),
    "foot": ("len", 0.3048), "feet": ("len", 0.3048), "ft": ("len", 0.3048), "inch": ("len", 0.0254), "inches": ("len", 0.0254),
    "kg": ("mass", 1), "kilogram": ("mass", 1), "g": ("mass", 0.001), "gram": ("mass", 0.001), "pound": ("mass", 0.45359237),
    "lb": ("mass", 0.45359237), "lbs": ("mass", 0.45359237), "ounce": ("mass", 0.028349523), "oz": ("mass", 0.028349523),
    "tonne": ("mass", 1000), "ton": ("mass", 1000),
    "l": ("vol", 1), "liter": ("vol", 1), "litre": ("vol", 1), "ml": ("vol", 0.001), "gallon": ("vol", 3.785411784),
    "kmh": ("speed", 1 / 3.6), "km/h": ("speed", 1 / 3.6), "kph": ("speed", 1 / 3.6), "mph": ("speed", 0.44704),
    "m/s": ("speed", 1), "acre": ("area", 4046.8564224), "hectare": ("area", 10000), "sq ft": ("area", 0.09290304),
    "square feet": ("area", 0.09290304), "sq m": ("area", 1), "square meter": ("area", 1),
}


def _unit(word):
    w = word.lower().strip(".")
    if w in _UNITS:
        return w
    if w.endswith("s") and w[:-1] in _UNITS:
        return w[:-1]
    if w.endswith("es") and w[:-2] in _UNITS:
        return w[:-2]
    return None


def conversion(text):
    t = text.lower().replace(",", "")
    m = re.search(r"(-?[\d.]+)\s*(?:°\s*)?(c|f|celsius|fahrenheit)\b.*?\b(?:to|in|into)\s*(?:°\s*)?(c|f|celsius|fahrenheit)\b", t)
    if m:
        v, a, b = float(m[1]), m[2][0], m[3][0]
        if a != b:
            r = v * 9 / 5 + 32 if a == "c" else (v - 32) * 5 / 9
            return [f"{_num(v)}°{a.upper()} = {_num(round(r, 2))}°{b.upper()}"]
    units = sorted(_UNITS, key=len, reverse=True)
    alt = "|".join(re.escape(u) for u in units)
    m = re.search(rf"(-?[\d.]+)\s*({alt})(?:e?s)?\b.*?\b(?:to|in|into)\s+({alt})(?:e?s)?\b", t)
    if not m:
        return []
    a, b = _unit(m[2]), _unit(m[3])
    if not a or not b or _UNITS[a][0] != _UNITS[b][0]:
        return []
    v = float(m[1])
    return [f"{_num(v)} {m[2]} = {_num(round(v * _UNITS[a][1] / _UNITS[b][1], 4))} {m[3]}"]


_MONTHS = "january february march april may june july august september october november december".split()


def dates(text, now=None):
    now = now or datetime.datetime.now()
    t = text.lower()
    if not re.search(r"\b(?:days?|weeks?|months?) (?:left |remaining )?(?:until|till|to|since|before|after|ago)|"
                     r"how long (?:until|till|since|ago)|how many days", t):
        return []
    found = None
    m = re.search(r"(\d{4})-(\d{1,2})-(\d{1,2})", t)
    if m:
        found = datetime.date(int(m[1]), int(m[2]), int(m[3]))
    m = m or re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(" + "|".join(_MONTHS) + r"|" +
                       "|".join(x[:3] for x in _MONTHS) + r")[a-z]*\s*(\d{4})?", t)
    if m and not found:
        mon = next(i for i, name in enumerate(_MONTHS, 1) if name.startswith(m[2][:3]))
        year = int(m[3]) if m[3] else now.year
        found = datetime.date(year, mon, int(m[1]))
        if not m[3] and found < now.date() and re.search(r"until|till|to|before|left|remaining", t):
            found = found.replace(year=now.year + 1)
    if not m:
        m = re.search(r"\b(" + "|".join(_MONTHS) + r")\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?", t)
        if m:
            year = int(m[3]) if m[3] else now.year
            found = datetime.date(year, _MONTHS.index(m[1]) + 1, int(m[2]))
    if "christmas" in t and not found:
        found = datetime.date(now.year, 12, 25)
    if "new year" in t and not found:
        found = datetime.date(now.year + 1, 1, 1)
    if not found:
        return []
    days = (found - now.date()).days
    when = found.strftime("%A, %d %B %Y")
    if days > 0:
        return [f"{when} is {days} days from today ({days // 7} weeks and {days % 7} days)"]
    if days < 0:
        return [f"{when} was {-days} days ago"]
    return [f"{when} is today"]


def compute(text):
    """Exact results for the parts of a question that code can calculate, or ''."""
    try:
        lines = conversion(text) or []
        lines += dates(text)
        if not lines:
            lines += arithmetic(text)
    except Exception:
        lines = []
    return "\n".join(dict.fromkeys(lines))


def now_block():
    n = datetime.datetime.now().astimezone()
    return (f"\n\nNOW: {n.strftime('%A, %d %B %Y, %I:%M %p')} ({n.tzname() or 'local time'}). Use this for any "
            f"question about today's date, day or time; never search for it.")


# ---------------------------------------------------------------- facts
# "tell me about X", "do you know about X": the "me"/"you" is the asking, not the topic
_ASK_ABOUT = re.compile(r"^\s*(?:skynet[\s,]*)?(?:please\s+)?(?:(?:can|could|will|would) you\s+)?"
                        r"(?:tell me (?:all |everything |more )?about|tell me what|do you know (?:anything )?about|"
                        r"what do you know about|have you heard (?:of|about)|give me (?:info|information|details) "
                        r"(?:on|about)|explain|describe)\b", re.I)


def is_factual(text):
    """A question about the world (a person, place, text, event, thing) that should be looked up."""
    if _ASK_ABOUT.search(text):
        topic = _ASK_ABOUT.sub("", text, count=1)
        return bool(topic.strip(" ?.!")) and not NOT_FACT.search(topic)
    return bool(FACT_Q.search(text)) and not NOT_FACT.search(text)


def worth_searching(text):
    """After an 'I don't know': is this a question about the world (worth a web search)? Questions about
    Skynet itself, the creator's private life, or creative requests are not."""
    t = text.strip().lower()
    asks = "?" in t or re.match(r"(?:skynet[\s,]*)?(?:who|what|when|where|which|why|how|is|are|was|were|can|does|"
                                r"do|did|tell me|explain|define|find)\b", t)
    personal = re.search(r"\b(?:you|your|yourself|my|me|mine)\b", t)
    creative = re.search(r"\b(?:write|poem|joke|story|suggest|idea|name for|rhymes?|imagine|pretend)\b", t)
    return bool(asks) and not personal and not creative


def _query(text):
    text = _ASK_ABOUT.sub("", text, count=1) or text
    q = re.sub(r"^\s*(?:skynet[\s,]*)?(?:please\s+)?(?:tell me about|history of|define|meaning of|"
               r"who|whom|whose|when|where|which|what|how (?:many|much|tall|old|far|long|big|high|deep|large)|"
               r"in which|in what year)\b", "", text, flags=re.I)
    q = re.sub(r"\b(?:is|are|was|were|does|did|do|the|a|an|of|please|exactly|really)\b", " ", q, flags=re.I)
    return " ".join(re.sub(r"[?!.]", " ", q).split())[:120] or text[:120]


def _get(url):
    import netguard                         # allowlist (en.wikipedia.org) + F4 + web_log.txt
    return json.loads(netguard.fetch(url, "wikipedia", timeout=LOOKUP_TIMEOUT)[0])


def wikipedia(text, n=2):
    """Best matching Wikipedia intro paragraphs: [(title, extract, url)]."""
    lang = "mr" if re.search(r"[ऀ-ॿ]", text) else "en"
    q = _query(text)
    base = f"https://{lang}.wikipedia.org/w/api.php?"
    try:
        hits = _get(base + urllib.parse.urlencode({"action": "query", "list": "search", "srsearch": q,
                                                   "srlimit": n, "format": "json"}))["query"]["search"]
    except Exception:
        return []
    if not hits:
        return []
    titles = "|".join(h["title"] for h in hits)
    try:
        pages = _get(base + urllib.parse.urlencode({"action": "query", "prop": "extracts", "exintro": 1,
                                                    "explaintext": 1, "redirects": 1, "titles": titles,
                                                    "format": "json"}))["query"]["pages"]
    except Exception:
        return []
    words = {w for w in re.findall(r"\w+", q.lower()) if len(w) > 2}
    out = []
    for p in pages.values():
        extract = (p.get("extract") or "").strip()
        title = p.get("title", "")
        if len(extract) < 80:
            continue
        overlap = len(words & set(re.findall(r"\w+", (title + " " + extract[:600]).lower())))
        # a short name ("Bhavishya Malika") must match every word, or "Maalika" passes for it
        need = len(words) if len(words) <= 3 else max(2, int(len(words) * 0.6 + 0.5))
        if overlap < max(1, need):
            continue                                    # unrelated article
        out.append((title, extract[:2500], f"https://{lang}.wikipedia.org/wiki/{urllib.parse.quote(title)}"))
    return out


def reference_block(articles):
    return "\n\n".join(f"[{t}] (wikipedia.org)\n{x}" for t, x, _ in articles)


# ---------------------------------------------------------------- closed-world logic
def logical_inference(text):
    """Answer a common invalid categorical inference without web lookup or an LLM guess.

    Supported form: 'All A are B. Some B <predicate>. Does it follow that some A
    <same predicate>?' The conclusion is not entailed: the B that satisfy the
    predicate may be outside A.
    """
    t = " ".join(str(text or "").strip().split())
    pattern = re.compile(
        r"\ball\s+(?P<a>[a-z][a-z -]*?)\s+are\s+(?P<b>[a-z][a-z -]*?)\s*[.!?]\s*"
        r"some\s+(?P=b)\s+(?P<predicate>(?:live|lives|lived|exist|exists|are|is|have|has|"
        r"can|may|might|often|sometimes)\b[^.!?]*)[.!?]\s*"
        r"(?:does it necessarily follow|does it follow|does that mean)\s+that\s+some\s+"
        r"(?P=a)\s+(?P=predicate)\s*[?!.]?",
        re.I,
    )
    m = pattern.search(t)
    if not m:
        return ""
    a, b, predicate = m.group("a").strip(), m.group("b").strip(), m.group("predicate").strip()
    return (
        "NO. The second statement only says that some " + b + " " + predicate +
        "; it does not say that any of them are " + a + ". "
        "Counterexample: all " + a + " are " + b + ", while the " + b + " that " +
        predicate + " are outside the group of " + a + ". Both premises can be true "
        "even when no " + a + " " + predicate + "."
    )
