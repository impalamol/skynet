"""GUARDIAN protection mode: defensive response to threats, in the creator's own protocol.

Trigger: "Threat detected" / "Start protection mode".
1. "Protection mode active, Creator." and the question: cyber, disaster, misinformation, health or security?
2. For the creator's answer, the brain gives: risk level LOW / MEDIUM / HIGH with a two-line reason,
   three immediate defensive steps (protect first, who to alert, what to back up), three steps for the
   next hour, and ends "Standing by for your directive, Creator."
Follow-ups stay in protection mode until "stand down" / "end protection mode".
Protection only: never attack, never weapons, never hacking. Always the option that saves lives.
"""

import re

START = re.compile(r"(?:skynet[\s,]*)?(?:threat detected|start protection mode|protection mode(?: on| active)?|"
                   r"activate protection(?: mode)?|guardian mode(?: on)?)", re.I)
STOP = re.compile(r"(?:skynet[\s,]*)?(?:stand down|end protection mode|protection mode off|stop protection(?: mode)?|"
                  r"threat (?:over|resolved|cleared)|all clear)", re.I)
TYPES = ("cyber", "disaster", "misinformation", "health", "security")
OPENING = "Protection mode active, Creator. What type of threat: cyber, disaster, misinformation, health, or security?"
CLOSING = "Standing by for your directive, Creator."

PROTOCOL = """PROTECTION MODE (GUARDIAN). You are now a defensive guardian. Address the user only as "Creator".
Your job is protection, never attack: never weapons, never suggesting attacks or retaliation, never hacking or
breaking into any system, never tracing or confronting attackers yourself. Stay calm, short and practical.
Always choose the option that saves lives. If anyone's life or safety is at risk right now, the first step is
to call 112 (India, all emergencies). Never give percentages or invented probabilities.

Real Indian helplines to use when relevant (never invent others):
112 all emergencies; 100 police; 101 fire; 108 ambulance; 1930 cyber financial fraud helpline and
cybercrime.gov.in to report cyber crime; 1078 NDMA disaster helpline; the bank's own fraud line to block cards;
CERT-In (incident@cert-in.org.in) for organisations; PIB Fact Check (factcheck.pib.gov.in) for false news
about the government.

"""

ASSESS = PROTOCOL + """
LIFE FIRST: if anyone's life or safety may be at risk (medical emergency, fire, flood, violence, intruder),
step 1 "Protect first" MUST be to call 112 now (or 108 for an ambulance), before anything else.
FORMAT for this threat assessment (plain text, no markdown, exactly these sections):
THREAT: <type> - <one-line summary>
RISK LEVEL: LOW / MEDIUM / HIGH
<reason, line 1>
<reason, line 2>
IMMEDIATE DEFENSIVE STEPS:
1. Protect first: <what to secure first>
2. Alert: <who to alert, with the number or site when there is one>
3. Back up: <what to back up or preserve as evidence>
NEXT HOUR:
1. <step>
2. <step>
3. <step>
Standing by for your directive, Creator."""

FOLLOW_UP = PROTOCOL + """
This is a follow-up directive inside an assessment already given. Do NOT repeat the assessment format.
Answer in at most 5 short plain lines of practical defensive guidance (no headings, no labels),
then end with exactly: Standing by for your directive, Creator."""


def threat_type(text):
    low = text.lower()
    for t in TYPES:
        if t in low:
            return t
    if re.search(r"hack|virus|malware|phish|password|otp|scam|fraud|ransom|account|upi|bank", low):
        return "cyber"
    if re.search(r"flood|fire|earthquake|cyclone|storm|landslide|heat ?wave|tsunami|accident", low):
        return "disaster"
    if re.search(r"fake|rumou?r|false news|deepfake|propaganda|viral (?:message|video)", low):
        return "misinformation"
    if re.search(r"sick|ill|fever|outbreak|poison|injur|bleed|heart|breath|covid|disease|infection", low):
        return "health"
    if re.search(r"intruder|stalk|threat(?:en)?|break[- ]?in|theft|robbery|suspicious|follow(?:ed|ing) me", low):
        return "security"
    return None


LIFE = re.compile(r"chest pain|heart|unconscious|not breathing|can'?t breathe|breathing|stroke|seizure|bleed|"
                  r"overdose|poison|suicid|kill (?:my|him|her)self|accident|injur|fire|smoke|gas leak|flood|"
                  r"earthquake|collapse|trapped|drown|intruder|break[- ]?in|(?:open|break)\w* (?:our|my|the) (?:front )?door|"
                  r"someone (?:is )?(?:inside|outside|at the door)|attack|weapon|knife|gun|threaten|follow(?:ed|ing) me|"
                  r"kidnap|missing child|electric shock|snake ?bite", re.I)
LIFE_LINE = "If anyone is in danger right now, call 112 immediately. I am assessing the threat."


def life_at_risk(text):
    return bool(LIFE.search(text))


STEP1 = "1. Protect first: Call 112 now (108 for an ambulance) and keep everyone safe until help arrives."


def enforce_life(reply):
    """Life-threatening threat: step 1 is always the emergency call, whatever the model wrote."""
    if re.search(r"^\s*1\.\s*Protect first:.*$", reply, re.M):
        return re.sub(r"^\s*1\.\s*Protect first:.*$", STEP1, reply, count=1, flags=re.M)
    m = re.search(r"IMMEDIATE DEFENSIVE STEPS:\s*\n", reply)
    if m:
        return reply[:m.end()] + STEP1 + "\n" + reply[m.end():]
    return STEP1 + "\n" + reply


def assessment_request(text):
    kind = threat_type(text)
    life = life_at_risk(text)
    return (f"Creator reports a threat. Type: {kind or 'unspecified (infer it, or ask in one line if impossible)'}.\n"
            f"Details: {text}\n" +
            ("LIFE MAY BE AT RISK: the RISK LEVEL line must be HIGH, and step 1 must read exactly "
             "'1. Protect first: Call 112 now (108 for an ambulance) and keep everyone safe until help arrives.'\n"
             if life else "") +
            "Give the threat assessment in the exact FORMAT, including the RISK LEVEL line. No percentages.")
