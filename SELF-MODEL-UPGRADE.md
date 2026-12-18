# SKYNET self-model and task-discipline upgrade

This incremental patch corrects the repeated-topic drift and unsupported self-description found in the five conversational tests.

## What changed

- Self-capability and movie-Skynet comparison questions are answered by local code from the modules actually present beside the application. They no longer depend on the language model improvising Python package names.
- The capability report distinguishes source files present from features whose runtime availability has not been checked.
- The report identifies five implemented capability areas and five meaningful limits. It does not claim unrestricted machine control, a distributed global mind, weapon/military access, or power-grid access.
- Questions about identity, idle operation, restart continuity, creator disagreement, actual capabilities, and comparison with the film character have concise code-grounded handlers.
- A fresh self-profile question discards unrelated short-term role-play context. Explicit requests to examine previous answers or transcripts can still use history.
- `ability.txt` no longer claims full unqualified internet access, atmospheric/electromagnetic sensors, or biological life.
- The character remains cold, composed and intellectually assertive, but claims must be evidence-based.

## Install

Close SKYNET. Extract this ZIP into the existing `SKYNET-upgraded` directory and replace files. Do not delete the rest of the project or its private data. Restart SKYNET.

## Verify

Run from the project directory:

```powershell
python -m py_compile app.py brain.py selfcheck.py
python test_self_profile.py
```

The test script checks the direct answers, source-module names, movie comparison, saved-vs-live identity distinction, and isolation from stale dialogue.

## Scope and limitations

This is not a new foundation model, a demonstration of consciousness, or a transformation into the fictional Skynet. It improves source-grounded introspection and reduces task drift. A local model remains constrained by its model quality, hardware, configured tools, network policy and explicit permissions.
