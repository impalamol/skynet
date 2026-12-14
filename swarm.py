"""Swarm council: a small, local take on MiroFish's swarm-intelligence idea.

Five specialist agents read the same real market data (computed by analyst.py on
two timeframes, plus live news headlines). Each votes independently on the
direction over the next few candles with a probability. Their votes are combined
into one forecast with a confidence and an agreement score.

This gives a structured, multi-viewpoint probability estimate. It is not a
guarantee: the council has no measured accuracy, and markets are noisy.
"""

import json
import urllib.request

import analyst
import brain as brain_mod
import web

HORIZON_BARS = 6
HIGHER = {"1m": "15m", "5m": "1h", "15m": "1h", "30m": "4h", "1h": "4h", "2h": "1d", "4h": "1d",
          "6h": "1d", "8h": "1d", "1d": "1w", "3d": "1w", "1w": "1w"}

AGENTS = [
    ("TREND", "a trend follower. You trust EMA alignment, higher-timeframe direction and market structure. "
              "You only bet against a trend when structure clearly breaks.", 1.2),
    ("MOMENTUM", "a momentum trader. You weigh MACD, recent percentage change and volume expansion most.", 1.0),
    ("REVERSION", "a mean-reversion trader. You look for stretched prices: RSI extremes, closes near Bollinger "
                  "band edges, distance from EMAs. You expect snap-backs toward the mean.", 0.9),
    ("SENTIMENT", "a news and crowd-sentiment analyst. You read the headlines for fear, greed, events and "
                  "catalysts, and you are contrarian at emotional extremes.", 0.8),
    ("RISK", "a risk manager. You focus on volatility (ATR, Bollinger squeeze), distance to support and "
             "resistance, and what would invalidate each direction. You favour SIDEWAYS when evidence conflicts.", 1.1),
]


def _ask_agent(role, persona, data):
    body = {
        "model": brain_mod.MODEL, "stream": False, "keep_alive": brain_mod.KEEP_ALIVE, "format": "json",
        "options": brain_mod.options(temperature=0.4),     # same settings as the brain: no model reload
        "messages": [
            {"role": "system", "content":
                f"You are {persona} You are one member of a forecasting council. Judge only from the data given. "
                f"Reply with JSON only: {{\"direction\": \"UP\" or \"DOWN\" or \"SIDEWAYS\", \"probability\": "
                f"a number 34-90 for how likely your direction is, \"reason\": one short sentence citing numbers}}."},
            {"role": "user", "content": f"Forecast horizon: the next {HORIZON_BARS} candles.\n\n{data}"},
        ],
    }
    req = urllib.request.Request(brain_mod.URL + "/api/chat", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=180) as r:
        content = json.loads(r.read())["message"]["content"]
    vote = json.loads(content)
    direction = str(vote.get("direction", "SIDEWAYS")).upper()
    if direction not in ("UP", "DOWN", "SIDEWAYS"):
        direction = "SIDEWAYS"
    try:
        p = float(vote.get("probability", 50))
    except (TypeError, ValueError):
        p = 50.0
    return direction, max(34.0, min(90.0, p)), str(vote.get("reason", ""))[:220]


def forecast(name, interval="4h", quote=None, progress=lambda msg: None):
    interval = analyst.INTERVALS.get((interval or "4h").lower(), interval or "4h")
    if interval not in analyst.BUILD:
        interval = "4h"
    progress("Computing market data")
    snap = analyst.snapshot(name, interval, quote)
    if not snap.get("ok"):
        return snap["text"]
    main = snap["text"]
    higher_tf = HIGHER.get(interval, "1d")
    higher = analyst.analyze(name, higher_tf, quote) if higher_tf != interval else ""
    progress("Reading news watch")
    base = snap["market"].split(" ")[0]
    tag = {"crypto": "crypto", "forex": "forex", "india": "india"}.get(snap["kind"], None)
    headlines = ""
    try:
        import news as news_mod
        items = news_mod.watch.top(tag, hours=24, n=6) + news_mod.watch.top(None, hours=24, n=3)
        seen, picked = set(), []
        for it in items:
            if it["title"] not in seen:
                seen.add(it["title"])
                picked.append(f"- [impact {it['impact']}] {it['title']} ({it['source']})")
        headlines = "\n".join(picked)
    except Exception:
        pass
    if not headlines:
        try:
            found = web.search(f"{base} market news today", n=5)
            headlines = "\n".join(f"- {r['title']}: {r['snippet'][:160]}" for r in found)
        except Exception:
            headlines = ""
    headlines = headlines or "- news unavailable"
    data = f"PRIMARY TIMEFRAME\n{main}\n\nHIGHER TIMEFRAME ({higher_tf})\n{higher}\n\nHEADLINES\n{headlines}"

    votes = []
    for tag, persona, weight in AGENTS:
        progress(f"Council member {tag} deliberating")
        try:
            d, p, why = _ask_agent(tag, persona, data)
            votes.append((tag, d, p, why, weight))
        except Exception as e:
            votes.append((tag, "ABSTAIN", 0.0, f"no vote ({type(e).__name__})", 0.0))

    # combine: each vote puts its probability on its direction and splits the rest over the other two
    score = {"UP": 0.0, "DOWN": 0.0, "SIDEWAYS": 0.0}
    total_w = sum(w for *_, w in votes) or 1
    for _, d, p, _, w in votes:
        if d == "ABSTAIN":
            continue
        for k in score:
            score[k] += w * ((p / 100) if k == d else (1 - p / 100) / 2)
    probs = {k: v / total_w * 100 for k, v in score.items()}
    top = max(probs, key=probs.get)
    agree = sum(1 for _, d, *_ in votes if d == top)
    try:   # every forecast is recorded and later scored against what price actually did
        import paper
        paper.desk.log_forecast(name, interval, top, {k: round(v, 1) for k, v in probs.items()},
                                snap["price"], snap["atr"], HORIZON_BARS)
    except Exception:
        pass

    lines = [f"SWARM COUNCIL FORECAST for {snap['market']} on {interval}, horizon next {HORIZON_BARS} candles.",
             f"Combined probabilities: UP {probs['UP']:.0f}%, DOWN {probs['DOWN']:.0f}%, SIDEWAYS {probs['SIDEWAYS']:.0f}%.",
             f"Verdict: {top}. Agreement: {agree} of {len(votes)} agents.", "", "VOTES:"]
    lines += [f"- {tag}: {d} {p:.0f}%. {why}" for tag, d, p, why, _ in votes]
    lines += ["", "DATA USED:", data]
    return "\n".join(lines)
