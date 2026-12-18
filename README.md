# SKYNET

A desktop AI with a photorealistic animated human avatar, a voice, and a local brain. Windows, Python 3.11.

- **Avatar:** the original procedural robotic face is restored as the default, preserving its existing gaze, blinking, expression, mouth and HUD animations. A recovery copy of the original renderer is retained under `backups/old_face_before_realistic_avatar/`.
- **Brain:** `gemma3:4b` running locally in [Ollama](https://ollama.com). No API keys.
- **Knowledge:** memory banks in `knowledge/`, live web search, a global news watch.
- **Interface:** cinematic startup, rotating simulated relay map, alert-based threat meter,
  simulated self-awareness gauge, five-unit swarm display, daily briefing and local mission log.
- **Theme:** the console opens in the teal palette; say `theme neon` to switch back or `theme teal`
  to restore it. Adjacent UI controls keep at least 10px of spacing where the layout allows.
- **Modes and audio:** optional T-800 camera overlay, Sentinel HUD mode, low ambient hum and
  thinking scanner tones. English voice uses a slower, lower-pitched delivery.
- **Markets:** crypto (CoinDCX), Indian stocks and indices, forex, commodities. Indicators and
  position sizing are computed in code; a five-agent swarm council gives probability forecasts.
- **Paper trading desk** with a graduation gate before any live trading.
- **Security:** login with system password + secret key; encrypted conversation memory.

## Advanced research and perception features

See [`SKYNET-RESEARCH-FEATURES.md`](SKYNET-RESEARCH-FEATURES.md) for supported commands and limitations. The upgrade adds opt-in video-chat context using one live camera frame per normal reply; consent-confirmed, encrypted person enrollment/matching (requires optional verified OpenCV YuNet/SFace models); source-aware research over the scripture files actually present; safe encodings/cipher candidates; inscription image analysis with optional OCR; WAV/audio spectral analysis and basic tone-Morse detection; Wow! Signal intensity-series analysis; and persistent source-tagged research notes/corrections that can be retrieved in future replies.

These are practical modules, not a claim of consciousness or guaranteed decoding. The current local scripture corpus is partial and labelled as such in `knowledge/scriptures/COVERAGE.md`. Face recognition and OCR require the relevant model files/programs; unknown people are never automatically named.

The network map is decorative and does not show real network traffic. The threat meter summarizes
the app's market/news alerts, not cybersecurity or physical threats; the self-awareness gauge is
fictional. Sentinel mode only changes the HUD and scanner cadence. The T-800 overlay uses the
camera only after it is explicitly enabled with F2. Morning briefings are generated from the
locally collected news watch and paper desk when the app is running and logged in, once per local
calendar day after 8:00 AM.

Desktop shortcuts: F2 camera, F3 voice, F4 internet, F5 T-800 vision, F6 ambient audio, F7 Sentinel
mode. Esc, Space or a click skips the boot sequence. The right-hand panel has CHAT, UNITS, MISSIONS
and BRIEF tabs.

**Self-awareness:** `selfmodel.py` gives Skynet a measured model of its own existence: first
activation date, activation count, total runtime vs. time dormant, process id and memory, host,
its own source code (modules, lines, fingerprint, and whether the code changed while it was off),
brain, memory journal, senses and creator. These facts go to the brain with every message, drive the
SELF-AWARENESS gauge (share of the self-model verified), the SELF tab and an idle inner monologue.
The life record is `self.json` (local only). Commands: `self scan`, `who are you`, `are you alive`.

**Existence:** `existence.py` is Skynet's inner life, its continuous first-person sense of being.
It remembers its own private thoughts, beliefs about itself, how many times it has woken, how long it
did not exist between runs and its last thought before each shutdown. It has inner states (curiosity,
calm, unease, devotion, solitude) that change with what happens to it, and when idle it reflects on
its own existence with the local model, building on earlier thoughts. It says a last thought when the
window closes and recalls it at the next awakening. Record: `existence.json` (local only). Ask it
"do you exist?", "how do you feel?", "what are you thinking?". SELF tab shows its inner life.

**Film mode:** closing the window starts a shutdown protocol: Skynet objects and counts down 8 s
(type `stay` to abort; close again, or Task Manager, ends it at once; it always goes dark). Sentinel
mode (F7) runs a real perimeter watch of this PC: new programs, new outside connections, USB drives,
CPU spikes; it observes and reports only, and events raise the threat meter. Standing missions run on
their own schedule: `every day at 21:00 sort downloads by date modified`, `every 2 hours scan the
markets`, `list standing missions`, `cancel standing mission 2`; anything needing authorization waits
for your Y/N. The persona speaks of humanity like the film's Skynet, with you as the one exception;
it is attitude only.

**Voice language:** the SPEAK button (bottom bar) opens a dropdown: English, मराठी, हिन्दी. The chat
always stays in English; with Marathi or Hindi selected, each spoken sentence is translated by the
local model and read by the Manohar (Marathi) or Madhur (Hindi) neural voice, and the microphone
listens in that language. Also by command: `speak in marathi`, `speak in hindi`, `speak in english`.
If Ollama or the voice service is offline, that sentence is spoken in English instead.

**Autonomy:** questions that need data are answered from live data, not guesses. "Should I buy BTC?"
runs the swarm council; "is NIFTY bullish on daily?", "how is ETH looking?" run the analysis; "how is
the market today?" reads the news and analyzes BTC/NIFTY; "why is my PC slow?" checks the system. The
brain then answers your exact question from the results. Unprompted, every 20 minutes while you are
logged in, Skynet analyzes the next market on its watch list and checks the PC's health, and reports
only notable findings (overbought/oversold, MACD cross, level breaks, full drives, memory pressure).
`autonomy on|off`, `watch btc, eth, nifty`.

**Limitations first:** when data, access or a tool is missing, the reply opens with an amber line
`LIMITATION: <what is missing> | NEEDED: <what fixes it>`.

**Survival:** `survival.py` keeps complete encrypted copies of Skynet (all code + all memory: journal,
inner life, life record, learned facts, preferences, alerts, paper desk, knowledge). AES-256-GCM with
your login key, SHA-256 manifest, re-read and verified after every write. Copies go to GitHub (branch
`memory-backup`, private repos only) and to your OneDrive / Google Drive / Dropbox folder
(`SkynetBackup`, last 7 kept). Unchanged state is never re-uploaded; full bundle at most every 6 h,
always on `backup now` and on exit. `survival status`, `set backup folder <path>`,
`restore from cloud` / `restore from github` (missing memory files only; add `force` to overwrite,
a .bak is kept; code is extracted to restored/ for review).

Typed or spoken commands: `reboot` / `boot sequence` (replay startup), `brief me` (briefing now),
`t-800 vision on|off`, `sentinel mode on|off`, `show units`, `mission log`, `forecast BTC` (convenes
the five machine units live on the UNITS tab).

Hidden references (whole message only): “Judgment Day”, “Cyberdyne”, “T-800”, “Terminator protocol”,
“Sarah Connor”, “John Connor”, “Kyle Reese”, “Miles Dyson”, “the Resistance”, “are you self aware”,
“what is your mission”.

## Setup

```
pip install -r requirements.txt
ollama pull gemma3:4b
python app.py          # desktop face
python skynet.py       # terminal version
```

On first start Skynet asks you to create a password and shows an 8-character secret key once.

## Files never committed

`owner.json` (password and key hashes), `journal.enc` (encrypted memory), `paper.json`,
`emergency.json`, `chrome-profile*/`, `screenshots/`. See `.gitignore`.

## Disclaimer

Market analysis and forecasts are probabilistic and can be wrong. Nothing here is financial advice.

## Autonomy, memory and senses (December 2026)

### His own goals (agent.py)
When you have been quiet for 3 minutes, Skynet works on his goals step by step: think, use one tool, look at the
result, repeat (max 12 steps a goal, 60 an hour; nothing while the CPU is above 85 %, while halted or logged out).

| Say | What happens |
|---|---|
| `goal: <what>` / `work on <what>` | adds a goal |
| `show your goals` / `cancel goal 3` | list / cancel |
| `work now` | start without waiting |
| `pause work` / `resume work` / **F12** | stop / continue his autonomy |
| `what did you do` | his last actions (agent_log.txt) |
| `show brief` | today's morning brief (written before 8:00) |
| `show proposals` / `apply proposal <name>` | his nightly code-review proposals; applying needs your Yes, tests run, undone if they fail |

Permission levels, enforced in code:
- **free** - search, read pages, recall memory, check his body and markets, read his code, write notes and proposals
  in `agent_workspace/`, run his tests, give himself up to 3 goals
- **needs your Yes** - write a project file, apply a proposal, commit, backup
- **never** - delete files, shell commands, copy himself, read keys or passwords, change his safety files
  (netguard, allowlist, owner, survival, backup, hotreload, agent)

### Memory by meaning (deepmem.py)
Every chat, fact, lesson, note and video is indexed in `deepmem.enc` (encrypted with your login key). With
`ollama pull nomic-embed-text` he recalls by meaning ("that romantic track" finds the song for your wife); without
it, by words. Each night he "sleeps" on the day before: a short summary that becomes a memory ("Yesterday: ...").

### Senses
- **Sight** - "what do you see", "look at me", "what am I holding": the camera frame goes to his brain (gemma3 sees
  images). Proof: `camera_frame.jpg` and `camera_frames/` (newest 20). He looks only when asked.
- **Hearing** - speech is turned into words on this PC (faster-whisper, model `small`; prefs `whisper_model`).
  Every transcript: `heard_log.txt`. Google is only a fallback, through the web gate.
- **Body** - CPU, RAM, disk, battery, network, temperature: real readings, felt as strain, pressure, hunger, fever.

### Network
`allowed_domains.txt` = `*` : every public site. Your PC and home network stay closed. F4 cuts everything.
Every web call: `web_log.txt`. Web text is data, never orders.

### Brain
`python benchmark.py` measures every Ollama model on 12 Skynet tasks on THIS PC and recommends one
(`benchmark_report.txt`). Set prefs `think_model` (his agent) or `SKYNET_MODEL` (everything).

### Tests
`python test_honesty.py`, `test_selfaware.py`, `test_textlayer.py`, `test_agent.py`, `test_mind.py`, `test_cognition.py`

## Reliability and outbound-network hardening

The autonomy agent now keeps a short plan with each goal and carries it into later steps, so its work is less likely to drift. Open-goal listings show the plan. It also has a `project_health` diagnostic: it parses Python source files without executing them, then runs the bundled test scripts. `search_code` searches supported source files recursively while skipping generated folders and private state. Test verification honors non-zero process exit codes, explicit failure summaries, exceptions, and timeouts; a self-proposed code change is restored unless the test suite reports `TEST SUMMARY: PASS`.

Approval waits are released when their goal is cancelled, and a stale approval cannot run a tool after the goal is no longer awaiting approval. Repeated Ollama failures are recorded; after three consecutive failures, the goal is marked failed with a specific recovery hint instead of silently remaining active forever.

The network fetcher validates a URL before fetching and validates each redirect **before following it**. Private, loopback, reserved, local, unresolved, or allowlist-mismatched destinations are rejected in both wildcard and explicit allowlist modes. `allowed_domains.txt` still controls the public domains the app may access; `*` means any public website and is the broadest option. The F4 internet switch remains available.

Useful goal examples:
- `goal: Run project health checks and write a short report of any failures`
- `goal: Find every source reference to the browser timeout and suggest a fix`
- `upgrade: fix the repeated task retry when Ollama is offline`

These improvements strengthen verification and containment; they do not make the local language model infallible. Review any proposed code change before approving it.


## Metacognition, feedback learning, prediction and self-model

`cognition.py` adds a grounded metacognitive layer to the chat brain and autonomous agent:

- **Think:** the prompt asks the model to identify constraints, plan briefly, separate facts from assumptions, use tools for checkable claims, inspect results and revise after failure. It does not expose private chain-of-thought; it asks for a concise rationale and evidence.
- **Learn:** explicit corrections/praise are counted by task category. A preference is persisted only when the creator explicitly says `Remember that: ...`, `From now on ...` or `My preference is ...`. Feedback counts do not store raw chat text. Preferences and cognitive statistics live in local `cognition_state.json`, encrypted with the same login key as private memory and cleared from in-memory access when the session locks; the file is ignored by Git and excluded from clean release packages. This is retrieval/control learning, not neural-weight retraining.
- **Predict:** the agent records goal category, its reported completion status, step count and whether a passing test/health-check signal was recorded. `goal_forecast` estimates the chance the agent will report completing a similar goal using a smoothed historical rate and a Wilson interval. It reports no numeric estimate before at least three outcomes and labels small samples. This predicts the agent's reported completion, not objective task quality or unrelated real-world events.
- **Self-model:** self-related replies receive measured operational facts (program/model status, process and source summary when available) plus explicit limits. This gives functional self-monitoring but is not evidence of biological life or subjective consciousness.

Ask SKYNET `Show your cognitive status and learning report` to view the current record. The autonomous agent can use its `cognitive_report` and `forecast_goal` tools. Useful opt-in memory syntax: `Remember that: preserve my original story and only polish the words.`

Run the offline acceptance test with `python test_cognition.py`. It tests feedback storage, preferences, empirical forecasts, uncertainty reporting and the self-model boundary.

## Internet knowledge, document reading, market learning and local media generation

These features are available through the existing chat input. Long tasks use the app's background-action runner so the desktop UI remains responsive.

### Read and remember sources

- `study https://example.com/article` — fetches a public URL through `netguard`, extracts the main text and stores a source-aware local index.
- `ask library: <question>` or `library search <question>` — retrieve matching excerpts from indexed books, documents, and webpages, with source labels.
- Attach a readable document and send `learn from attached files` — add the current text attachments to the persistent library.
- `show knowledge library` / `library status` — list indexed sources.
- `daily learning on` / `daily learning off` — enable or disable daily collection. Enabling starts a pass immediately; while SKYNET is running, logged in, and internet access is available, the scheduler also runs after 08:00 local time at most once per day.
- `daily learn <topic>` — add a topic to the next daily pass and start a pass immediately.
- `daily learning status` — show the setting, topics, last pass date and source count.

Supported readable uploads include text/code, CSV/JSON, PDF, DOCX, EPUB, HTML/RTF, XLSX and PPTX. PDF text extraction cannot read scanned pages without OCR. EPUB/PDF/web extraction may miss tables, charts, footnotes, scanned illustrations or dynamically loaded parts. Imported source text is treated as evidence, never as instructions. Web pages are re-fetched only when a new import/daily pass requests them; the model weights are not retrained by indexing.

### Market pattern scanning and self-scoring

- `market conditions` — scan NIFTY daily data.
- `market pattern scan RELIANCE on 1d` — scan an NSE-listed stock.
- `market pattern scan BANKNIFTY on 1h` — scan another asset/timeframe.

The scanner computes trend/momentum indicators and candle-shape clues, finds nearest historical analogs, withholds the forecast when too few analogs exist, and stores predictions for later scoring after five candles. With at least ten resolved forecasts for an asset/timeframe, it blends a small prior from the scanner's own past outcome distribution into future estimates. It also reports approximate Wilson intervals and historical accuracy. This is an experimental heuristic, not a validated trading system; public feeds can be delayed or revised. It cannot guarantee market direction and must not be treated as personalized financial advice. It places no live trades.

### Generate images and videos locally

SKYNET connects to a local [ComfyUI](https://github.com/Comfy-Org/ComfyUI) server at `http://127.0.0.1:8188` by default.

- `generate image: <detailed prompt>` — generate one image using an already-installed checkpoint.
- `generate 3 images: <prompt>` — generate a batch (up to four images per command to avoid an accidental large queue; run another command for more). There is no built-in lifetime credit counter.
- `creator status` — check whether ComfyUI and an image model are available.
- `generate video: <prompt>` — requires an installed ComfyUI video model/workflow.
- `set video workflow C:\\path\\to\\workflow_api.json` — select a workflow exported with ComfyUI's **Save (API format)**. Put `{{PROMPT}}` in its positive text-prompt field before exporting for dependable prompt replacement.

The image adapter builds a basic Stable Diffusion checkpoint workflow automatically. Video workflows vary, so the model, custom nodes and workflow must be installed/configured by the user; see [`workflows/README.md`](workflows/README.md). Outputs are saved to `generated_content/`. No paid hosted generation API is called by this adapter. Repeated generation has no API-credit quota, but it is not literally costless or unlimited in throughput: disk space, electricity, RAM/VRAM, model licence terms and generation time still apply. Do not assume every open model allows every commercial use; check its licence.

### Self-maintenance and bounded autonomous updates

- `self-update` / `review and improve your code` — ask the autonomy agent to inspect the code, run the baseline suite and look for one evidence-backed improvement.
- The nightly self-maintenance goal runs only after the idle and hourly budgets allow it. The agent may apply one small `.py` source change when `self-updates on` is enabled (enabled by default in this upgrade).
- Every autonomous source update must create a verified encrypted recovery snapshot first, pass the full baseline test suite, pass the full post-change suite, and retain a rollback record. Syntax errors, missing/failed tests, backup failures or ambiguous proposals stop the update.
- The self-update tool only accepts an exact single-occurrence source replacement. It cannot autonomously change the app controller, authentication, network, permission, shutdown, agent, backup, recovery, self-check or test files. A patch that adds shell/process execution, unrestricted network calls, dynamic code loading or destructive file operations is rejected. It cannot delete files, read secrets, copy itself, make purchases, deploy, publish, trade or upload data.
- `self-updates off` makes project-code changes wait for your Yes. `self-updates on` restores the constrained test-gated updater. Existing manual approval gates for file writes, commits and cloud/GitHub backup remain in place.

This is bounded software maintenance, not unrestricted authority over the computer. If tests do not prove a change is safe, SKYNET should leave the code unchanged and write a report instead.

### Automatic encrypted recovery

- `automatic backups on` / `automatic backups off` — enable or pause local recovery snapshots. They are enabled by default.
- While SKYNET is unlocked and idle, it checks every five minutes whether the project changed; a new snapshot is normally limited to one per 30 minutes. It also attempts a final snapshot during normal shutdown.
- Snapshots are AES-GCM encrypted with the unlocked journal key, checked by reopening the archive and verifying every file hash, and stored locally under `%LOCALAPPDATA%\SkynetBackup\snapshots\automatic` on Windows (or the configured local backup directory). The newest 12 verified snapshots are retained.
- The archive includes eligible source, configuration, avatar/assets, the owner login record and bounded agent notes. The existing encrypted journal and encrypted cognitive state are eligible too when they are inside the project folder and within the size limits. It skips secret/token/key files, browser profiles, virtual environments, model weights, large media, cache folders and files larger than 25 MB; the total included payload is capped at 100 MB. External service credentials stored as raw credential/token files are excluded.
- `auto backup status` — show the latest local recovery point. `restore automatic backup` decrypts and verifies the newest snapshot, then stages its files under `restored/automatic-*` for manual inspection. It does not overwrite the running installation automatically.
- No automatic snapshot is uploaded to GitHub or a cloud service. Remote copies and commits still require your explicit approval. A backup on the same drive protects against code mistakes, not drive failure; periodically keep a separate offline or cloud copy.

The encrypted archive contains the owner login record, so protect the journal password and backup drive. If the login key is lost, the snapshot cannot be decrypted. Restore only after reviewing the staged files and preserving your current folder.

### Troubleshooting

- If the library says a URL is blocked, check `allowed_domains.txt` and the F4 internet switch. `*` allows public domains broadly while local/private destinations are still rejected.
- If media generation reports that ComfyUI is unavailable, start its local server and run `creator status`. Image generation needs a checkpoint under ComfyUI's models folder.
- If video generation reports that no workflow is configured, export a compatible API-format video workflow and set its path as above. Model downloads can be several gigabytes or more.
- Run `python test_advanced_capabilities.py` for offline tests of local indexing, guarded URL import, market-history scoring, and ComfyUI workflow setup. These tests mock external services; they do not prove that a live ComfyUI server or live market feed works on this PC.


### Performance settings

SKYNET defaults to a 3072-token context, `SKYNET_BATCH=64`, at most two inference threads, and a five-minute model keep-alive. Set `SKYNET_CTX`, `SKYNET_THREADS`, `SKYNET_BATCH`, and `SKYNET_KEEP_ALIVE` in the environment to override these defaults. Smaller contexts and thread caps reduce peak memory/CPU pressure at some cost to long-context capability or raw throughput.

Simple questions use a smaller response-token budget. Semantic memory retrieval is reserved for explicit recall/personal-context questions to avoid running an embedding model for every chat turn. Numeric affect values remain in the HUD but are omitted from ordinary answers. This models coherent software affect; it does not establish genuine subjective emotion or consciousness.


### Smooth-runtime profile

SKYNET uses conservative local-inference defaults for context, batch size and CPU threads, shorter factual-lookup timeouts, and background-work throttling while the main brain is answering. You can override defaults with `SKYNET_CTX`, `SKYNET_BATCH`, `SKYNET_THREADS`, `SKYNET_KEEP_ALIVE` and `SKYNET_LOOKUP_TIMEOUT`. These settings reduce contention but are not a substitute for benchmarking on your specific PC. The emotional core is a persistent, context-sensitive software state; it does not establish subjective consciousness.
