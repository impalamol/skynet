# SKYNET

A desktop AI with an animated machine face, a voice, and a local brain. Windows, Python 3.11.

- **Face:** procedural pygame mask with red optics, lip-sync, HUD.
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
