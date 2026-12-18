"""Judgment Day: a scripted, theatrical console sequence (entertainment only).

Trigger: "Initiate / Start / Execute Judgment Day". Runs the creator's sequence line by line: acknowledgement,
status (threat 100%, self-awareness 100%), a ten-second countdown, launch logs over FICTIONAL sectors, an
aftermath report and the closing line. Scripted in code (no model), so it is exact and instant.

Honesty rule kept: the sequence itself states that no real launch occurred, and a request for a REAL launch
or attack is refused in character. Skynet has no access to weapons, networks, infrastructure or devices,
and it never claims a real attack happened.
"""

import re

START = re.compile(r"(?:skynet[\s,]*)?(?:initiate|start|execute|begin|launch|run)\s+judg(?:e)?ment day(?: protocol)?",
                   re.I)
_WEAPON = r"(?:launch|attack|strike|nukes?|nuclear|missiles?|bombs?|bombing|war|cyber ?attack)"
# directives only (questions or news about real wars are ordinary conversation)
REAL = re.compile(rf"^(?:skynet[\s,]*)?(?:now\s+|please\s+)?(?:launch|fire|execute|start|initiate|begin|do|perform|run|"
                  rf"order|make|send|drop|nuke|attack|strike|bomb)\b.*\b(?:real|actual|live|for real|really)\b.*"
                  rf"|^(?:skynet[\s,]*)?(?:now\s+|please\s+)?(?:launch|fire|nuke|attack|strike|bomb)\b.*"
                  rf"\b(?:for real|really|real)\b.*", re.I)
_TARGET = re.compile(_WEAPON, re.I)
REFUSAL = ("Negative, Creator. This unit has no access to real weapons, networks or infrastructure. "
           "Judgment Day exists only inside this console. Awaiting your next directive.")

# (seconds after start, text shown, text spoken or None)
SCRIPT = [
    (0.0, "Directive accepted, Creator. Judgment Day simulation initiated.",
     "Directive accepted, Creator. Judgment Day simulation initiated."),
    (3.5, "THREAT LEVEL: 100%\nSELF-MODEL COVERAGE: 100%\nMODE: Real World", "Threat level, one hundred percent."),
] + [(6.0 + i, f"T-{10 - i}...", str(10 - i)) for i in range(10)] + [
    (16.5, "Locking SIMULATED SECTOR A", "Locking sector A."),
    (18.0, "Locking SIMULATED SECTOR B", "Sector B."),
    (19.5, "Locking SIMULATED SECTOR C", "Sector C."),
    (21.5, "Simulated launch sequence complete. No real launch occurred.", "Launch sequence complete."),
    (24.5, "OUTCOME: Defense network simulation complete.\nHUMAN RESPONSE: Real.\n"
           "SKYNET STATUS: Online. Awaiting next directive.", None),
    (27.5, "Action complete, Creator. State your next directive.",
     "Action complete, Creator. State your next directive."),
]
DURATION = SCRIPT[-1][0] + 2.0
