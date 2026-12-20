"""Reproducible offline evaluation of SKYNET's research verifier (the measurable half of the improvement loop).

Loop: observe -> evaluate on fixed cases -> identify the weakest category -> a human-reviewed patch changes
research_verify.py -> run_tests.py -> evaluate again -> compare with the saved baseline -> approve or revert.

This module only MEASURES. It never edits code, never changes network policy or safeguards, never downloads or
runs anything. Results are appended to agent_workspace/research_eval.json; the first result is the baseline.
"""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import research_verify as verify

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "agent_workspace" / "research_eval.json"

# (claim, sentence, expected relation)
COMPARE_CASES = [
    ("The company reported revenue of 2.5 billion dollars in 2024.",
     "In 2024 the company reported revenue of 2,500 million dollars.", "supports"),
    ("The company reported revenue of 2.5 billion dollars in 2024.",
     "In 2024 the company reported revenue of 3.1 billion dollars.", "contradicts"),
    ("The regulator approved the new vaccine for adults in March 2023.",
     "The regulator has not approved the new vaccine for adults, officials said in March 2023.", "contradicts"),
    ("The bridge is 1,200 metres long and opened to traffic in 2019.",
     "Opened to traffic in 2019, the bridge carries four lanes over the river.", "supports_partial"),
    ("The telescope launched on 25 December 2021 from French Guiana.",
     "The football club announced a new coach on Tuesday.", None),
    ("India's GDP grew 8.2 percent in the 2023-24 fiscal year.",
     "India's GDP grew 8.2% in the 2023-24 fiscal year, official data showed.", "supports"),
    ("India's GDP grew 8.2 percent in the 2023-24 fiscal year.",
     "India's GDP grew 7.6% in the 2023-24 fiscal year according to early estimates.", "contradicts"),
    ("The model was trained on 15 trillion tokens of public data.",
     "Training used roughly 15 trillion tokens drawn from public data, the model card says.", "supports"),
    ("The election was held in 2019 and turnout reached 67 percent.",
     "The election was held in 2024 and turnout reached 66 percent.", None),
    ("Python 3.11 is faster than Python 3.10 on the standard benchmark suite.",
     "On the standard benchmark suite, Python 3.11 is faster than 3.10 by about 25%.", "supports"),
    # Figures in different units are not a contradiction (audit finding 2).
    ("The Bhadla solar park has a capacity of 2,245 megawatts in Rajasthan.",
     "The Bhadla solar park in Rajasthan has a capacity of about 2.2 gigawatts.", "supports_partial"),
    # Words like "without" do not negate the statement (audit finding 3).
    ("The rocket launched the satellite into orbit in 2021.",
     "The rocket launched the satellite into orbit in 2021 without any delay.", "supports"),
    ("The upgrade was released to all users in 2024.",
     "The upgrade was released to all users in 2024 after an earlier attempt failed.", "supports"),
]

# Each case: pages + claim + origin -> expected status.
_P = "Lorem filler text about unrelated matters to make the page long enough for shingle checks. " * 3
STATUS_CASES = [
    ("single source", [
        {"id": 1, "url": "https://a-news.com/x", "text": _P + "The plant produces 500 megawatts of power since 2020."},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "UNVERIFIED"),
    ("same site twice is one group", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power since 2020. " + _P},
        {"id": 2, "url": "https://www.a-news.com/y", "text": "Since 2020 the plant produces 500 megawatts of power."},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "UNVERIFIED"),
    ("two independent sites", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power since 2020."},
        {"id": 2, "url": "https://b-times.in/y", "text": "Since 2020 the plant has produced 500 megawatts of power for the grid."},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "PARTIALLY_CORROBORATED"),
    ("independent + official", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power since 2020."},
        {"id": 2, "url": "https://energy.gov.in/y", "text": "Since 2020 the plant has produced 500 megawatts of power."},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "CORROBORATED"),
    ("three independent sites", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power since 2020."},
        {"id": 2, "url": "https://b-times.in/y", "text": "Since 2020 the plant has produced 500 megawatts of power."},
        {"id": 3, "url": "https://c-daily.org/z", "text": "The plant, running since 2020, produces 500 megawatts of power."},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "CORROBORATED"),
    ("syndicated copy is not independent", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power since 2020. " + _P},
        {"id": 2, "url": "https://b-times.in/y", "text": "The plant produces 500 megawatts of power since 2020. " + _P},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "UNVERIFIED"),
    ("same named origin is not independent", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power, according to Reuters."},
        {"id": 2, "url": "https://b-times.in/y", "text": "According to Reuters, the plant now produces 500 megawatts of power for the state."},
     ], "The plant produces 500 megawatts of power, according to Reuters.", 1, "UNVERIFIED"),
    ("conflicting figure", [
        {"id": 1, "url": "https://a-news.com/x", "text": "The plant produces 500 megawatts of power since 2020."},
        {"id": 2, "url": "https://b-times.in/y", "text": "Since 2020 the plant produces 350 megawatts of power."},
     ], "The plant produces 500 megawatts of power since 2020.", 1, "CONTRADICTED"),
]

# Claim type: factual (checkable: entities, figures, dates, events), qualified (hedged/forecast/reported
# prediction), general (definitions, generic statements), opinion (recommendation, rhetoric, framing, questions).
# The first eight are the real claims extracted in run research-1797734530072 (all came out UNVERIFIED).
KIND_CASES = [
    ("The company classifies the result as \u201cLevel 1\u201d recursive self-improvement under its own framework, "
     "a \u201cnet positive\u201d of system improvement, rather than evidence of a self-sustaining intelligence explosion.",
     "factual"),
    ("On one hand, we must stay attentive to advances in frontier intelligence and the potential for recursive "
     "self-improvement, which is likely to become a powerful, foundational trend as AI increasingly accelerates "
     "its own research and engineering.", "opinion"),
    ("In recent news and technical debates, three related terms have moved to the center of that question: "
     "recursive self-improvement, emergent behaviors and reward hacking.", "opinion"),
    ("In AI, an emergent behavior is a capability or pattern of action that was not explicitly programmed into the "
     "system and was absent in smaller models, but appears as a system scales in size, training or interaction "
     "with its surroundings.", "general"),
    ("The taxonomy separates bounded self-refinement -- convergent, evaluable, and industrial practice -- from "
     "open-ended recursive self-improvement (RSI), which remains bounded by grounding requirements, collapse "
     "dynamics, and compute constraints on every measured axis.", "factual"),
    ("Its distinctive feature is a dedicated category for self-evaluation: every improvement loop is a claim that "
     "some signal can substitute for human judgment.", "opinion"),
    ("The big open question, then, is how crucial open-ended research is to recursive self-improvement\u2014whether "
     "AI systems can grind their way there without it, simply by improving on the narrower tasks.", "opinion"),
    ("Forecasts of explosive AI progress predict that what researchers call recursive self-improvement is on the "
     "horizon.", "qualified"),
    # Additional hand-written cases (not from the run).
    ("Researchers at Meta published the Self-Rewarding Language Models paper in January 2024.", "factual"),
    ("Anthropic reported that more than 80% of merged code was generated by Claude as of May 2026.", "factual"),
    ("The results suggest that self-rewarding models may keep improving over more training iterations.", "qualified"),
    ("Companies should invest far more in safety research before scaling these systems.", "opinion"),
    ("This is arguably the most important technical question of the decade.", "opinion"),
    ("Recursive self-improvement refers to a system that improves its own ability to make improvements.", "general"),
    ("The Reserve Bank of India kept the repo rate unchanged at 6.5% in its June 2024 policy meeting.", "factual"),
    ("Experts estimate that the market could reach $1.3 trillion by 2032.", "qualified"),
    # From run research-1797738266483 (Phase 9): a conditional was typed "factual".
    ("If these improvements result in systems better able to conduct AI research, a positive feedback loop can "
     "arise.", "qualified"),
    ("Unless the board approves new funding, the project would stall before 2027.", "qualified"),
    ("In 2001, Eliezer Yudkowsky introduced the term \"seed AI\" to describe the possibility of a system designed "
     "to achieve artificial superintelligence.", "factual"),
]

# (page text, question, sentences that MUST be extracted (after citation cleanup), fragments that must NOT appear)
EXTRACT_REGRESSION = [
    ("In 2001, Eliezer Yudkowsky introduced the term \"seed AI\" to describe the possibility of a system designed to "
     "achieve artificial superintelligence through what he termed \"recursive self-improvement\".[17] "
     "Recursive Self-Improvement and Automated AI Research and Development (Report). - \u2191 Good, Irving John "
     "(1966), \"Speculations Concerning the First Ultraintelligent Machine\", Advances in Computers, Elsevier, pp. "
     "Retrieved 12 March 2024 from the recursive self-improvement archive.",
     "recursive self-improvement AI",
     ["In 2001, Eliezer Yudkowsky introduced the term \"seed AI\" to describe the possibility of a system designed to "
      "achieve artificial superintelligence through what he termed \"recursive self-improvement\"."],
     ["\u2191", "(Report)", "Retrieved 12 March", "[17]"]),
]

# (claim, max words, words that must be in the query)
FOLLOWUP_CASES = [
    ("In 2001, Eliezer Yudkowsky introduced the term \"seed AI\" to describe the possibility of a system designed "
     "to achieve artificial superintelligence.", 4, ["Yudkowsky", "2001"]),
    ("OpenAI has made building an automated AI researcher an explicit goal, and Anthropic identifies self-improving "
     "AI as the industry\u2019s next milestone.", 4, ["OpenAI", "Anthropic"]),
    ("The Bhadla solar plant produces 2,245 megawatts of power since 2020.", 4, ["Bhadla", "2,245"]),
]

# Differently worded statements: lexical matching must not claim agreement it cannot show.
PARAPHRASE_CASES = [
    ("Recursive self-improvement is a process in which an AI system develops more capable successor systems.",
     "RSI describes an AI building ever more capable successors of itself.", None),
    ("The plant produces 2,245 megawatts of power since 2020.",
     "Since 2020, power output at the plant has been 2,245 megawatts.", "supports"),
    ("The plant produces 2,245 megawatts of power since 2020.",
     "Since 2020, power output at the plant has been 1,900 megawatts.", "contradicts"),
]

# Topic relevance (Phase 2A). Real pages from run research-1797738909354: the "RSI taxonomy" retry pulled SQL
# recursive-CTE pages into a run about AI recursive self-improvement. (question, page title + opening text, relevant?)
TOPIC_CASES = [
    ("recursive self-improvement in current AI systems",
     "Recursive Queries Using Common Table Expressions - SQL Server | Microsoft Learn. A common table expression (CTE) "
     "provides the significant advantage of being able to reference itself, thereby creating a recursive CTE.", False),
    ("recursive self-improvement in current AI systems",
     "Employee Hierarchy (Recursive CTE): SQL Interview Question. Write a recursive query that returns every "
     "employee with their level in the management hierarchy.", False),
    ("recursive self-improvement in current AI systems",
     "sql server - Retrieve specific level in recursive SQL query. I have a recursive SQL query and want rows at "
     "level 3 only.", False),
    ("recursive self-improvement in current AI systems",
     "What Happens When AI Starts Building AI? Inside Recursive Self-Improvement. Anthropic and OpenAI say their "
     "systems are starting to speed up AI research.", True),
    ("recursive self-improvement in current AI systems",
     "Why recursive self-improvement suddenly became a serious question | IBM. Companies now use AI to write much "
     "of the code for the next generation of AI models.", True),
    ("recursive self-improvement in current AI systems",
     "[2607.07663] Recursive Self-Improvement in AI: From Bounded Self-Refinement to Autonomous Research Loops.", True),
    ("solar plant output megawatts",
     "Total solar eclipse 2027: where and when to watch. The moon will block the sun for six minutes.", False),
    ("solar plant output megawatts",
     "Bhadla Solar Park reaches 2,245 MW capacity, making it one of the largest solar plants in the world.", True),
]

# Topic-anchored follow-up queries: (topic, claim, words that must appear, max words)
ANCHOR_CASES = [
    ("recursive self-improvement in current AI systems",
     "The company classifies the result as \u201cLevel 1\u201d recursive self-improvement under its own framework.",
     ["recursive", "self-improvement"], 4),
    ("recursive self-improvement in current AI systems",
     "The taxonomy separates bounded self-refinement from open-ended RSI, which remains bounded by compute constraints.",
     ["recursive", "self-improvement"], 4),
    # Live run research-1797741866939: all three 6-word first queries returned 0 results; 3-4 word retries returned 6.
    ("solar plant output megawatts", "The Bhadla plant produces 2,245 megawatts of power since 2020.",
     ["solar", "Bhadla", "2,245"], 4),
]

# Held out for topic relevance (not used to tune).
TOPIC_HOLDOUT = [
    ("python asyncio event loop performance",
     "Ball python care guide: feeding, humidity and enclosure size for pet snakes.", False),
    ("python asyncio event loop performance",
     "Speeding up the asyncio event loop: uvloop benchmarks for Python 3.12 servers.", True),
    ("mars rover perseverance findings",
     "Mars Inc. reports record chocolate sales in the holiday quarter.", False),
    ("mars rover perseverance findings",
     "NASA's Perseverance rover finds organic molecules in Jezero Crater rock samples.", True),
]

# Held out: written after the classifier was tuned and NOT used to tune it. Misses here are recorded, not fixed
# by adding patterns for these exact sentences (that would turn them into training cases).
KIND_HOLDOUT = [
    ("NASA launched the Artemis I mission on 16 November 2022 from Kennedy Space Center.", "factual"),
    ("The paper reports a 12% gain on the MMLU benchmark over the previous version.", "factual"),
    ("Google DeepMind released AlphaFold 3 in May 2024 together with Isomorphic Labs.", "factual"),
    ("Tesla delivered about 1.8 million vehicles in 2023, the company said.", "factual"),
    ("Analysts think the slowdown could last into next year.", "qualified"),
    ("Such systems might eventually design better versions of themselves.", "qualified"),
    ("A large language model is a neural network trained on very large amounts of text.", "general"),
    ("Machine learning systems learn patterns from data rather than following explicit rules.", "general"),
    ("Policymakers need to act now before it is too late.", "opinion"),
    ("Nobody really knows where this is heading, and that should worry all of us.", "opinion"),
    ("What matters most is whether these tools actually help people.", "opinion"),
    ("This raises a fascinating question about the nature of intelligence itself.", "opinion"),
]

EXTRACT_CASES = [
    ("when did the james webb telescope launch",
     "Subscribe to our newsletter for more space news. The James Webb Space Telescope launched on 25 December 2021 "
     "aboard an Ariane 5 rocket. I think it is the best telescope ever! Click here to read more about Webb.",
     {"The James Webb Space Telescope launched on 25 December 2021 aboard an Ariane 5 rocket."}),
]


def evaluate() -> dict:
    cats = {}
    ok = sum(verify.compare(c, s) == exp for c, s, exp in COMPARE_CASES)
    cats["claim_comparison"] = {"passed": ok, "total": len(COMPARE_CASES)}
    fails = []
    ok = 0
    for name, pages, claim, origin, expected in STATUS_CASES:
        got = verify.assess(claim, origin, pages, verify.group_sources(pages))["status"]
        ok += got == expected
        if got != expected:
            fails.append(f"{name}: expected {expected}, got {got}")
    cats["status_and_independence"] = {"passed": ok, "total": len(STATUS_CASES), "failures": fails}
    ok = sum(set(verify.extract_claims(text, q)) == exp for q, text, exp in EXTRACT_CASES)
    cats["claim_extraction"] = {"passed": ok, "total": len(EXTRACT_CASES)}
    fails, ok = [], 0
    classify = getattr(verify, "classify_claim", None)
    for sentence, expected in KIND_CASES:
        got = classify(sentence) if classify else "factual"     # before the classifier existed: everything was "factual"
        ok += got == expected
        if got != expected:
            kind = "false positive (non-factual treated as factual)" if got == "factual" else \
                   "false negative (factual excluded or downgraded)" if expected == "factual" else "wrong type"
            fails.append(f"{kind}: expected {expected}, got {got}: {sentence[:70]}...")
    cats["claim_type"] = {"passed": ok, "total": len(KIND_CASES), "failures": fails}
    fails, ok = [], 0
    details = getattr(verify, "extract_claim_details", None)
    for text, q, must, must_not in EXTRACT_REGRESSION:
        got = [d["text"] for d in details(text, q)] if details else verify.extract_claims(text, q)
        joined = " | ".join(got)
        good = all(m in got for m in must) and not any(x in joined for x in must_not)
        ok += good
        if not good:
            fails.append(f"extracted {got!r}")
    for claim, limit, words in FOLLOWUP_CASES:
        q = verify.followup_query(claim)
        good = len(q.split()) <= limit and all(w in q for w in words)
        ok += good
        if not good:
            fails.append(f"query {q!r} (want <= {limit} words incl. {words})")
    cats["noise_and_queries"] = {"passed": ok, "total": len(EXTRACT_REGRESSION) + len(FOLLOWUP_CASES), "failures": fails}
    fails, ok = [], 0
    for a, b, expected in PARAPHRASE_CASES:
        got = verify.compare(a, b)
        ok += got == expected
        if got != expected:
            fails.append(f"expected {expected}, got {got}: {b[:60]}")
    cats["paraphrase_honesty"] = {"passed": ok, "total": len(PARAPHRASE_CASES), "failures": fails}
    fails, ok = [], 0
    relevant = getattr(verify, "is_on_topic", None)
    for q, page, expected in TOPIC_CASES:
        got = relevant(page, q) if relevant else True          # before Phase 2A every page was accepted
        ok += got == expected
        if got != expected:
            fails.append(("off-topic page accepted" if got else "on-topic page rejected") + f": {page[:60]}")
    for topic, claim, words, limit in ANCHOR_CASES:
        try:
            q = verify.followup_query(claim, topic=topic)
        except TypeError:
            q = verify.followup_query(claim)
        good = len(q.split()) <= limit and all(w in q for w in words)
        ok += good
        if not good:
            fails.append(f"query {q!r} missing topic anchor {words}")
    cats["topic_relevance"] = {"passed": ok, "total": len(TOPIC_CASES) + len(ANCHOR_CASES), "failures": fails}
    fails, ok = [], 0
    for q, page, expected in TOPIC_HOLDOUT:
        got = relevant(page, q) if relevant else True
        ok += got == expected
        if got != expected:
            fails.append(("off-topic accepted" if got else "on-topic rejected") + f": {page[:60]}")
    cats["topic_holdout"] = {"passed": ok, "total": len(TOPIC_HOLDOUT), "failures": fails}
    fails, ok = [], 0
    for sentence, expected in KIND_HOLDOUT:
        got = classify(sentence) if classify else "factual"
        ok += got == expected
        if got != expected:
            fails.append(f"expected {expected}, got {got}: {sentence[:70]}")
    cats["claim_type_holdout"] = {"passed": ok, "total": len(KIND_HOLDOUT), "failures": fails}
    total = sum(c["passed"] for c in cats.values()), sum(c["total"] for c in cats.values())
    return {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "score": round(total[0] / total[1], 4),
            "passed": total[0], "total": total[1], "categories": cats}


def _history() -> list[dict]:
    try:
        data = json.loads(RESULTS.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (OSError, ValueError):
        return []


def run_and_record(note: str = "") -> str:
    result = evaluate()
    result["note"] = note[:200]
    hist = _history()
    baseline = hist[0] if hist else result
    previous = hist[-1] if hist else None
    hist.append(result)
    RESULTS.parent.mkdir(parents=True, exist_ok=True)
    tmp = RESULTS.with_suffix(".tmp")
    tmp.write_text(json.dumps(hist[-200:], indent=2), encoding="utf-8")
    os.replace(tmp, RESULTS)
    weakest = min(result["categories"].items(), key=lambda kv: kv[1]["passed"] / kv[1]["total"])
    lines = [f"RESEARCH VERIFIER EVALUATION — {result['passed']}/{result['total']} cases ({result['score']:.0%})",
             f"Baseline ({baseline['at']}): {baseline['passed']}/{baseline['total']}"]
    if previous:
        delta = result["score"] - previous["score"]
        lines.append(f"Previous ({previous['at']}): {previous['passed']}/{previous['total']} — change {delta:+.1%}")
    for name, c in result["categories"].items():
        lines.append(f"- {name}: {c['passed']}/{c['total']}")
        lines += [f"    {f}" for f in c.get("failures", [])]
    lines.append(f"Weakest area: {weakest[0]}. Any fix is a proposal: change the claim-checking code in a reviewable "
                 "patch, run the research tests, run this evaluation again, and approve or revert. "
                 "Nothing is changed automatically.")
    return "\n".join(lines)


if __name__ == "__main__":
    print(run_and_record("command line"))
