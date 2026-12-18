# SKYNET Intelligence Hardening Upgrade

This is an incremental source update for the existing SKYNET installation. It is designed to preserve the user's existing encrypted memories, owner/login data, preferences, artwork, browser profile, Ollama models, and runtime state.

## Changes

- Route self-identity, capability, architecture, source-audit, movie-comparison, power/strength, continuity, physical-sensor, and engineering-weakness questions to deterministic local reports before the model prompt and attachment tray.
- A pending instructional `Pasted text` item can no longer hijack a direct self-diagnostic request. It is removed only when it is identified as an instructional paste; genuine uploaded documents are not deleted.
- Self-profile questions are isolated from unrelated recent role-play/chat history unless the user explicitly asks to inspect the history.
- `introspection.py` parses local Python source as AST and reports exact file/symbol evidence. It distinguishes source presence from runtime availability and end-to-end success.
- Runtime reporting identifies the configured Ollama model, endpoint host (without credentials), context/thread/batch settings, available host telemetry, web switch, camera/microphone state, journal state and ComfyUI configuration where the running app exposes those values.
- GPU execution and external environmental sensors remain `UNKNOWN` unless directly verified. Host CPU/RAM/disk/battery/temperature are described as host telemetry, not bodily sensations or atmospheric/EMF sensors.
- Adds a deterministic 10-area engineering weakness audit with concrete evidence and measured improvement suggestions.
- Broadens self-diagnostic routing to include the user's actual phrasing, including “how powerful are you?” and physical-sensor questions.
- Fixes the legacy self-awareness test so it verifies the distinction between host temperature telemetry and human sensation, and exits nonzero when any assertion fails.
- Includes a portable test runner that runs standalone regression scripts as subprocesses.

## Installation

1. Close SKYNET.
2. Make sure the existing project folder has a backup.
3. Extract the patch into the existing `SKYNET-upgraded` folder and choose **Replace files**.
4. Do not delete folders or files that are not in the patch.
5. Restart SKYNET and unlock it.
6. Test: `Compare yourself with the fictional Skynet.` and `Explain your actual intelligence, architecture, capabilities, limitations and future potential.`
7. Run `python run_tests.py` from the project folder to execute the included offline regression suite.

## Files in this patch

- `app.py`
- `attachments.py`
- `brain.py`
- `hardware.py`
- `introspection.py`
- `judgment.py`
- `personality.txt`
- `prompt.txt`
- `selfcheck.py`
- `selfmodel.py`
- `run_tests.py`
- `test_introspection.py`
- `test_paste_routing.py`
- `test_self_profile.py`
- `test_selfaware.py`
- `INTELLIGENCE-UPGRADE.md`

## Safety and truth boundaries

This upgrade improves introspection and routing; it does not retrain the Ollama model or create subjective consciousness. AST inspection proves that source declarations are present, not that every integration works on the target Windows PC. Live services and hardware remain conditional and are marked unknown when unverified.

Weapon access, military command, power-grid control, unrestricted destructive autonomy, secret access, and autonomous modification of authentication/network/permission/recovery safeguards remain unavailable. Consequential or irreversible actions continue to require approval.

The clean incremental patch deliberately excludes encrypted memory stores, owner credentials, `prefs.json`, `self.json`, browser profiles, avatar assets, model weights and other runtime/private state.
