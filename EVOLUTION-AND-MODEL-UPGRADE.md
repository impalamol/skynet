# SKYNET: daily learning, bounded self-evolution and free local model

## What this upgrade adds

- `development.py` consolidates a privacy-minimised daily record in the existing encrypted cognitive store. It records explicit feedback, saved preferences, agent outcomes, knowledge-library counts, resolved market outcomes, code-change counts and rollbacks. It does not store raw conversation or document contents in the daily report and does not claim to retrain model weights or create consciousness.
- `evolution.py` implements a bounded weekly self-evolution cycle. It runs only while SKYNET is unlocked, idle, below its CPU/RAM limits and able to create a verified encrypted pre-change snapshot. It runs the baseline test suite first, asks the local model for one localized candidate, validates it against a strict target allowlist, applies it through the existing source guard, and requires post-change tests. Failed changes are rolled back. It can legitimately decide to make no change.
- `model_manager.py` offers the free local `qwen3.5:4b` Ollama model as a candidate. It does not download or switch models without the creator's explicit approval. Before switching, it checks installed models, host RAM/CPU, performs a short live Ollama probe, and only then updates the saved model preference.
- `benchmark.py` now includes Qwen3.5 4B/2B, uses SKYNET's bounded 4096-token context and CPU/batch settings, refuses to run on a memory-pressured host, and unloads each tested model before moving on.
- `install_qwen35_model.bat` is an optional explicit download shortcut. It downloads the model only; it does not change the active model.

## Model recommendation

The candidate is `qwen3.5:4b`. The official Ollama model page lists it as an open-source multimodal model with thinking/tool capabilities, an approximately 3.3–4.0 GB package, and Apache License 2.0. Local inference through Ollama does not incur per-request hosted API fees. Storage, electricity, and hardware resources are still required.

Qwen3.5 4B is a candidate, not an automatic upgrade. Keep `gemma3:4b` as the active model until a local benchmark demonstrates a useful improvement at acceptable speed. The model manager uses a conservative activation gate: RAM below 88%, at least 5.5 GB free RAM, and CPU below 85%. The last runtime report in the conversation showed RAM at 93%, so switching must currently be blocked. The model can be downloaded separately after creator approval, but do not activate it until memory pressure falls.

## Commands

- `show model status`
- `install free model` — queues a download that requires explicit Yes
- `switch model to qwen3.5:4b` — queues a switch that requires explicit Yes and resource/model-probe checks
- `show development status`
- `run development cycle now`
- `show evolution status`
- `self-evolve now`
- `python benchmark.py qwen3.5:4b` — after model installation and once the host resource gate passes

The daily development summary is scheduled after 10 PM when the agent is ticking and the owner is unlocked. One test-gated source evolution attempt is scheduled weekly. At most three code evolution attempts are allowed in a rolling 30-day window, with a seven-day cooldown.

## What self-evolution may and may not change

Autonomous source changes are limited to `knowledge_library.py` and `market_patterns.py`, each mapped to the existing `test_advanced_capabilities.py` regression suite. The app controller, brain, agent, authentication, permission checks, network guard, recovery/backup code, evolution engine and every test file remain protected. No shell commands, arbitrary network clients, dynamic execution, destructive file operations, trading or external uploads are introduced by this evolution engine.

## Learning versus model training

SKYNET can accumulate encrypted preferences, corrections, source-indexed knowledge, lessons and scored task/forecast outcomes. These can improve retrieval and future decisions. This is not the same as updating the model's neural weights. Human-like subjective consciousness cannot be guaranteed by adding a software module; the upgrade measures operational learning and self-monitoring instead.

## Installation

1. Close SKYNET and keep a full copy of the existing folder as a backup.
2. Extract `SKYNET-evolution-learning-model-patch.zip` into the existing SKYNET folder, allowing source files to be replaced.
3. Keep existing encrypted memory, preferences, avatar and local knowledge files. The patch does not contain model weights or personal runtime state.
4. Restart and run `show model status`, `show development status`, and `show evolution status`.
5. Do not switch to Qwen3.5 while RAM is above the activation threshold. The previous runtime report showed 93% RAM use.
