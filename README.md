# SKYNET

A desktop AI with an animated machine face, a voice, and a local brain. Windows, Python 3.11.

- **Face:** procedural pygame mask with red optics, lip-sync, HUD.
- **Brain:** `gemma3:4b` running locally in [Ollama](https://ollama.com). No API keys.
- **Knowledge:** memory banks in `knowledge/`, live web search, a global news watch.
- **Interface:** cinematic startup, rotating simulated relay map, alert-based threat meter,
  simulated self-awareness gauge, five-unit swarm display, daily briefing and local mission log.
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
mode. The right-hand panel has CHAT, UNITS, MISSIONS and BRIEF tabs. Hidden fictional references
include “Judgment Day”, “Cyberdyne”, “T-800” and “Terminator protocol”.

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
