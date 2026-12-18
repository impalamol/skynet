# SKYNET reliability upgrade

## Changes

- Added a persisted 2-5 item plan to each autonomous goal. The plan is included in later model context and shown in the open-goal list.
- Added `project_health`: statically parses project Python files without executing them, then runs the bundled tests.
- Expanded recursive source search while skipping generated, private, and virtual-environment folders.
- Hardened test verification. Exit codes, explicit failure summaries, exceptions, and timeouts count as failures. A patch is restored unless tests explicitly pass; a missing test suite is not treated as success.
- Made repeated Ollama/model errors visible. Three consecutive errors fail the goal with a recovery hint instead of leaving it active indefinitely.
- Ensured cancelling a goal clears a waiting approval, and stale approvals cannot execute tools.
- Unified argument filtering/size limits for both free tools and user-approved tools.
- Hardened outbound networking: allowlist checks now apply to all destinations, private/reserved/unresolved addresses are rejected, and redirect destinations are checked before urllib follows them.
- Added offline regression tests for SSRF/redirect guarding and enhanced autonomous-agent behavior.

## Validation performed

The latest offline checks passed for all seven acceptance-test scripts (`test_cognition.py`, `test_selfaware.py`, `test_honesty.py`, `test_textlayer.py`, `test_mind.py`, `test_agent.py`, and `test_netguard.py`), and `python -m py_compile *.py` passed. Network tests use mocked DNS and do not rely on a live external connection. The Windows desktop UI, Ollama inference, camera, microphone, and live web browsing were not run here.

## Package contents and local state

This clean package excludes browser profiles, encrypted personal memory/logs, credentials, local preferences, caches, screenshots, and runtime-generated state. On first launch, SKYNET will recreate the state it needs; the login setup may run again. Keep the original archive as a backup and copy any old local state across only when you specifically need it.

Font binaries and the private `assets/skynet_face.png` portrait are intentionally not bundled in this clean package. `hudpanels.py` already falls back to system fonts and `face.py` falls back when the portrait is absent. Preserve your original `assets` folder locally if you want the same HUD typography and avatar; the patch-only package does not replace it.

`allowed_domains.txt` remains set to `*`, matching the supplied configuration. This permits public websites broadly; replace `*` with specific domains for a tighter allowlist. Private/local addresses and unsafe redirects are blocked by the updated guard.


## Cognitive upgrade (December 2026)

- Added `cognition.py` and `test_cognition.py`.
- Main chat prompt now gets a short plan/evidence/verification policy, explicit-feedback learning context, calibrated prediction guidance, and a fact-grounded operational self-model when the question is about SKYNET.
- Explicit feedback is recorded as category + sentiment rather than raw chat transcripts. Durable preferences are stored only after an explicit remember/preference instruction.
- The autonomy agent now includes historical task-completion calibration in its planning prompt, records reported task outcomes by category, and offers `cognitive_report` / `forecast_goal` tools.
- Forecasts use a smoothed rate and 95% Wilson interval; they do not appear numerically until at least three outcomes exist, and they are labelled as agent-reported completion rather than objective quality.
- Answers about being alive now distinguish a running software program from biological life and do not present file checks as proof of subjective consciousness.
- The cognitive record uses authenticated AES-GCM encryption with the same in-memory login key as private memory; it is unavailable while locked. Added `cognition_state.json` to `.gitignore`; never share this local runtime file as part of a clean source release.

## Knowledge, markets and local media upgrade

- Added `knowledge_library.py`: persistent local SQLite indexing, chunked retrieval with source provenance, URL ingestion through `netguard`, daily multi-topic web collection, and PDF/EPUB/DOCX/HTML/RTF/text extraction.
- Added commands to import links, index current readable attachments, query the local library, configure daily collection, and inspect stored sources. Daily collection starts immediately when enabled and repeats after 08:00 local time while the app is unlocked and online.
- Extended document attachment reading to EPUB/HTML/RTF/XHTML, XLSX and PPTX where their supported parsers/dependencies are available. Same-named files with different content retain separate library identities.
- Added `market_patterns.py`: indicators, candle-shape heuristics, nearest historical analogs, forecast recording and later outcome scoring. At least ten resolved forecasts unlock a small, explicitly reported blend with prior outcomes. Raw analog proportions include approximate Wilson intervals; this remains an experimental market heuristic and performs no trades.
- Added `creator.py`: local ComfyUI API integration for prompt-to-image generation and configurable prompt-to-video workflows. Image generation constructs a basic installed-checkpoint workflow. Video requires a compatible API-format workflow and locally installed model weights.
- Added `workflows/README.md` with local setup and video workflow configuration instructions.
- Added offline regression tests for local source ingestion/search, duplicate names, EPUB extraction, guarded web import, forecast history calibration, uncertainty reporting and ComfyUI workflow manipulation.

## Limitations and cost model

The image/video adapter does not use a hosted paid generation API and does not impose a lifetime credit limit. It cannot promise permanently free electricity, unlimited speed, storage or model access. Model downloads consume bandwidth/storage and each model has its own licence. Video generation is particularly hardware-intensive; no real ComfyUI render was run as part of this code-only validation. Daily web collection is an index of source text, not automatic LLM weight training. The scanner is an experimental research tool, not a validated or guaranteed trading predictor.

## Validation performed for the knowledge/market/media addition

- `python -m py_compile *.py` passed.
- `python test_advanced_capabilities.py` passed all 18 offline checks after adding same-name upload and adaptive-market regression cases.
- The full packaged project's seven earlier acceptance-test scripts were also rerun during the prior cognitive upgrade; re-run the included test files after installing this package on the target Windows PC. Live network, Ollama voice/chat, actual market-source freshness and real image/video rendering must be verified on that PC.


## Performance, response quality, and affect update

- Default local inference context is 3072 tokens, batch size is 64, CPU threads are capped at four, and the model stays loaded for five minutes by default. `SKYNET_CTX`, `SKYNET_BATCH`, `SKYNET_THREADS`, and `SKYNET_KEEP_ALIVE` can override these settings.
- Simple replies use a smaller generation budget; longer requests retain a larger budget. Recent chat history is limited to four turns.
- Semantic memory embeddings are only queried for actual recall/personal-context questions rather than every message. Background memory indexing is throttled to 30 minutes and waits for an idle inference window.
- Sensor refresh, self-scans, autonomous-agent polling, idle reflections, and rendering are throttled while preserving a responsive UI.
- Default answers no longer receive numerical emotion states. Emotion scores remain available in the diagnostic HUD; conversational responses describe modeled affect qualitatively only when asked. Simulated affect is not a claim of proven subjective experience.

## Smooth-runtime and answer-quality update

- Default Ollama context is 3072 tokens, batch 64, at most two CPU threads, with a five-minute model keep-alive. These can be overridden using `SKYNET_CTX`, `SKYNET_BATCH`, `SKYNET_THREADS` and `SKYNET_KEEP_ALIVE`.
- Factual Wikipedia lookups default to a four-second request timeout (`SKYNET_LOOKUP_TIMEOUT` can override it); slow lookups fall back to the local model sooner.
- Everyday messages no longer include recent conversation records unless memory is relevant; always-on metacognition text is shorter to speed prompt evaluation. Qwen3 uses fast mode for simple chat and enables its separate reasoning mode for explicit reasoning, debugging, planning, evaluation, implementation, or long complex requests.
- CPU-heavy memory embedding pauses between small batches when a foreground answer starts. Daily collection waits for idle / CPU headroom. Background agent work starts after five idle minutes, is limited to 20 steps/hour, pauses 18 seconds between steps and yields above 60% CPU.
- Unsolicited initiative is off by default and can be switched on in preferences. Background reflection is less frequent. The UI adapts its frame rate under high CPU/RAM pressure.
- Emotion state is still a software model, not proven subjective feeling. Ordinary contact no longer raises joy automatically; context events change affect. Chat/voice output filters unsolicited emotion scores, including the prior fallback bug that could restore filtered raw text.
- These are conservative defaults intended to reduce contention; actual CPU/GPU/RAM gains must be measured on the target PC. Local small-model latency will not match a hosted frontier model in all tasks.


## Automatic encrypted recovery and bounded self-maintenance

- Added `recovery.py`: AES-256-GCM/AES-GCM encrypted project snapshots authenticated with the unlocked journal key. The archive manifest records SHA-256 hashes; the completed temporary archive is reopened, ZIP-tested and hash-verified before atomic publication. Restore validates the key, archive integrity and every relative path, then stages into `restored/automatic-*` without overwriting active files. Latest-snapshot selection uses filesystem modification time so same-second filename collisions cannot select an older snapshot.
- Automatic snapshots are checked every five minutes while unlocked, idle and below CPU/RAM thresholds. The default minimum interval is 30 minutes, unchanged trees are deduplicated, shutdown takes a final snapshot, and the newest 12 recovery points are retained. The default destination is `%LOCALAPPDATA%/SkynetBackup/snapshots/automatic` on Windows (or the configured local backup folder); this avoids requiring write access to the drive root.
- Snapshot scope is intentionally bounded: individual files are capped at 25 MB and the total payload at 100 MB. Source/configuration, avatar/assets, `owner.json` (only inside the authenticated encrypted archive) and agent notes are eligible. Secret/token/key files, browser profiles, virtual environments, cache folders, models and large generated media are excluded. The already-encrypted chat journal and cognitive state are eligible when stored inside the project folder and within the caps; raw external credentials remain excluded.
- Added commands: `automatic backups on|off`, `auto backup status`, and `restore automatic backup`. Restore is staged for manual review; no unattended overwrite or remote upload is performed. GitHub/cloud backup remains approval-gated. A local snapshot does not protect against physical drive failure, so keep a separate offline/cloud copy.
- Enabled a constrained self-update path by default: the nightly self-maintenance goal can propose and apply one exact, single-occurrence Python source edit only after a clean baseline suite and verified encrypted snapshot. The complete test suite must pass afterwards; otherwise the original source is atomically restored. The existing upgrade boot-guard retains a rollback record.
- `self-updates off` restores Creator approval for code changes. The protected set includes the app controller, authentication, network guard/allowlist, permissions, shutdown, agent, backup, recovery, self-check and all test modules. The self-update path also rejects introduced shell/process execution, unrestricted HTTP/network calls, dynamic code loading and destructive file APIs. Arbitrary shell execution, deletion, secret access, self-copying, remote commits/uploads, purchases, deployment and live trading remain unavailable to autonomous goals.
- Added regression tests for authenticated encrypted snapshots, secret exclusion, owner/avatar preservation, source-change deduplication, same-second snapshot ordering, staged restore, traversal rejection, retention, daily self-maintenance goals, self-update toggles and protected-module boundaries.

### Validation for this release

- All ten included `test_*.py` scripts passed in the working release tree.
- `python -m py_compile *.py` passed.
- These are offline code tests. The target Windows installation, actual owner-login key, disk permissions/free space, shutdown behavior, live Ollama session and the PC's CPU/RAM thresholds were not exercised here. Before relying on this for recovery, install the patch, unlock SKYNET, wait for its first successful snapshot, then run `auto backup status` and inspect a staged restore.
