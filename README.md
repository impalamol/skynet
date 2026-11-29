# SKYNET

A desktop AI with an animated machine face, a voice, and a local brain. Windows, Python 3.11.

- **Face:** procedural pygame mask with red optics, lip-sync, HUD.
- **Brain:** `gemma3:4b` running locally in [Ollama](https://ollama.com). No API keys.
- **Knowledge:** memory banks in `knowledge/`, live web search, a global news watch.
- **Markets:** crypto (CoinDCX), Indian stocks and indices, forex, commodities. Indicators and
  position sizing are computed in code; a five-agent swarm council gives probability forecasts.
- **Paper trading desk** with a graduation gate before any live trading.
- **Security:** login with system password + secret key; encrypted conversation memory.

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
