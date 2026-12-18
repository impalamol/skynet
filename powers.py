"""Skynet's system powers. Orders are matched by code (fast, predictable), not guessed by the AI.

Safe actions run at once: opening apps and sites, searches, status, listings.
Actions that change the system wait for the creator to press Y: closing apps,
shutdown/restart and running commands. That gate also stops text hidden in web
pages from ever running anything on this PC.
"""

import datetime
import os
import re
import subprocess
import urllib.parse
import webbrowser
from dataclasses import dataclass
from typing import Callable

APPS = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe", "paint": "mspaint.exe",
    "explorer": "explorer.exe", "file explorer": "explorer.exe", "files": "explorer.exe",
    "cmd": "cmd.exe", "command prompt": "cmd.exe", "terminal": "wt.exe", "powershell": "powershell.exe",
    "task manager": "taskmgr.exe", "control panel": "control.exe", "settings": "ms-settings:",
    "chrome": "chrome.exe", "google chrome": "chrome.exe", "edge": "msedge.exe", "firefox": "firefox.exe",
    "vs code": "code", "vscode": "code", "visual studio code": "code", "word": "winword.exe",
    "excel": "excel.exe", "powerpoint": "powerpnt.exe", "spotify": "spotify:", "camera": "microsoft.windows.camera:",
    "store": "ms-windows-store:", "snipping tool": "snippingtool.exe", "clock": "ms-clock:",
}
SITES = {
    "youtube": "https://www.youtube.com", "google": "https://www.google.com", "gmail": "https://mail.google.com",
    "github": "https://github.com", "whatsapp": "https://web.whatsapp.com", "instagram": "https://www.instagram.com",
    "wikipedia": "https://www.wikipedia.org", "maps": "https://maps.google.com", "facebook": "https://www.facebook.com",
    "x": "https://x.com", "twitter": "https://x.com", "linkedin": "https://www.linkedin.com", "amazon": "https://www.amazon.in",
    "netflix": "https://www.netflix.com", "claude": "https://claude.ai",
    # Indian brokers and market sites (orders are always placed by the creator)
    "zerodha": "https://kite.zerodha.com", "kite": "https://kite.zerodha.com", "groww": "https://groww.in",
    "upstox": "https://upstox.com", "angel one": "https://www.angelone.in", "dhan": "https://web.dhan.co",
    "nse": "https://www.nseindia.com", "bse": "https://www.bseindia.com", "moneycontrol": "https://www.moneycontrol.com",
    "economic times markets": "https://economictimes.indiatimes.com/markets",
    "economic calendar": "https://www.forexfactory.com/calendar", "forex factory": "https://www.forexfactory.com/calendar",
    "investing": "https://www.investing.com", "tradingview paper trading": "https://www.tradingview.com/chart/",
}
PROCESS = {"chrome": "chrome.exe", "edge": "msedge.exe", "notepad": "notepad.exe", "spotify": "Spotify.exe",
           "word": "WINWORD.EXE", "excel": "EXCEL.EXE", "vs code": "Code.exe", "vscode": "Code.exe",
           "firefox": "firefox.exe", "calculator": "CalculatorApp.exe", "paint": "mspaint.exe"}


@dataclass
class Action:
    describe: str                   # what Skynet says it will do
    run: Callable[[], str]          # performs it, returns a report
    confirm: bool = False           # True = creator must press Y first
    analyze: bool = False           # True = hand the result to the brain to summarize
    prompt: str = ("Report what this page shows, focusing on what matters to me "
                   "(prices, trends, key facts). Be concise.")   # what the brain is asked about the result
    activity: str = "EXECUTING"     # HUD label while it runs


def _web(fn, *args):
    """Run an external/data action and report failures without guessing their subsystem."""
    def run():
        try:
            return fn(*args)
        except Exception as e:
            detail = str(e).splitlines()[0][:160] or type(e).__name__
            code = getattr(e, "code", None)
            if code:
                return f"Request failed (HTTP {code}): {detail}"
            return f"Action failed ({type(e).__name__}): {detail}"
    return run


def _council_progress(msg):
    """Live swarm status for the UNITS panel: 'Council member TREND deliberating' -> ('council', 'TREND')."""
    from senses import events
    m = re.match(r"Council member (\w+)", msg)
    events.put(("council", m.group(1) if m else msg))


def _read_page():
    from browser import browser
    title, url, text = browser.read()
    return f"PAGE: {title}\nURL: {url}\n{text}"


TF = r"(1m|5m|15m|30m|1h|2h|4h|6h|8h|1d|3d|1w|daily|weekly|hourly|day|week)"
ANALYZE_PROMPT = ("Give me your technical read of this market from the computed data: trend, momentum, key "
                  "levels, and a possible long and short plan with entry zone, stop and target in R multiples. "
                  "Use only the numbers given. End with the main risk.")
FORECAST_PROMPT = ("Present the swarm council's forecast: the verdict with its probabilities, how many agents "
                   "agree, the strongest argument on each side, and the level that would invalidate the verdict. "
                   "State clearly that this is a probability estimate, not a certainty.")


def _num(s):
    s = s.lower().replace(",", "").strip()
    mult = 1
    for suffix, k in (("k", 1e3), ("lakh", 1e5), ("lac", 1e5), ("l", 1e5), ("cr", 1e7), ("crore", 1e7)):
        if s.endswith(suffix):
            s, mult = s[: -len(suffix)].strip(), k
            break
    return float(s) * mult


NUM = r"(\d[\d,]*(?:\.\d+)?\s*(?:k|lakh|lac|l|crore|cr)?)"


def _sizing(low):
    """Position-size questions are answered by code, never by the model's arithmetic."""
    if not re.search(r"position size|lot size|how (much|many) (should i|to|can i) (buy|sell|trade)|size my", low):
        return None
    low = re.sub(r"\s*(?:percent|per cent|pct)\b", "%", low)
    acc = re.search(rf"(?:account|capital|balance|portfolio|fund)\D{{0,25}}?{NUM}", low) or \
        re.search(rf"{NUM}\s*(?:inr|rs|rupees|usdt|usd|\$)?\s*(?:account|capital|balance)", low)
    risk = re.search(r"risk\D{0,15}?(\d+(?:\.\d+)?)\s*%", low) or re.search(r"(\d+(?:\.\d+)?)\s*%\s*risk", low)
    stop_pct = re.search(r"stop(?:\s*loss)?[^\d%]{0,12}?(\d+(?:\.\d+)?)\s*%", low) or \
        re.search(r"(\d+(?:\.\d+)?)\s*%\s*stop", low)
    entry = re.search(rf"entry\D{{0,10}}?{NUM}", low)
    stop_px = re.search(rf"stop(?:\s*loss)?\s*(?:at|price|of)?\s*{NUM}(?!\s*%)", low)
    lev = re.search(r"(\d+(?:\.\d+)?)\s*x", low)
    if not acc or not risk:
        return Action("Sizing requires account size and risk percent, plus a stop percent or entry and stop prices.",
                      lambda: "Insufficient data.")
    import analyst
    sp = float(next(g for g in stop_pct.groups() if g)) if stop_pct else None
    report = analyst.position_size(_num(acc.group(1)), float(risk.group(1)),
                                   entry=_num(entry.group(1)) if entry else None,
                                   stop=_num(stop_px.group(1)) if (stop_px and not sp) else None,
                                   stop_pct=sp, leverage=float(lev.group(1)) if lev else None)
    return Action("Computing position size.", lambda: report)


PAPER_PROMPT = ("Report the paper desk to me honestly: performance, open positions, what the numbers say about "
                "my logic so far, and what must improve. Do not exaggerate a small sample.")
NEWS_PROMPT = ("Brief me on these headlines plainly: the 3-5 that matter most. For each, one or two sentences: "
               "what happened, and which markets it touches (Indian stocks, forex such as USD/INR, crypto). Say what "
               "it COULD mean, never what WILL happen. Never give price levels, targets, numbers or forecasts that "
               "are not in the headlines themselves. No impact scores. Note scheduled events coming up. Never "
               "invent headlines. End with: Not a forecast.")
ASSET = r"([\w&^=./-]+(?: [a-z]+)?)"


def _paper_orders(low):
    import paper
    d = paper.desk
    if re.fullmatch(r"(?:start|engage|enable|begin) paper (?:trading|autopilot)|paper (?:trading|autopilot) (?:on|start)", low):
        return Action("Engaging paper autopilot.", d.start)
    if re.fullmatch(r"(?:stop|disengage|disable) paper (?:trading|autopilot)|paper (?:trading|autopilot) (?:off|stop)", low):
        return Action("Disengaging paper autopilot.", d.stop)
    if re.fullmatch(r"paper (?:status|report|performance|stats|results)|how is (?:the )?paper (?:trading|desk)(?: doing)?", low):
        return Action("Compiling paper desk report.", d.report, analyze=True, prompt=PAPER_PROMPT)
    if re.fullmatch(r"paper scan|scan (?:the )?(?:markets|watchlist)", low):
        return Action("Scanning watchlist with logic v1.", d.scan, activity="SCANNING MARKETS")
    if re.fullmatch(r"(?:graduation|readiness|ready for live|am i ready|are you ready)(?: (?:status|check|for live(?: trading)?))?|"
                    r"can you trade live\??|live readiness", low):
        return Action("Checking graduation gate.", d.ready)
    m = re.fullmatch(rf"paper (buy|long|sell|short) {ASSET}(?: (?:on|at) {TF})?", low)
    if m:
        side = "LONG" if m.group(1) in ("buy", "long") else "SHORT"
        return Action(f"Opening paper {side} on {m.group(2).upper()}.", _web(d.manual, m.group(2), side, m.group(3)))
    m = re.fullmatch(rf"close (?:all )?paper(?: trades| positions)?(?: (?:on )?{ASSET})?", low)
    if m:
        name = m.group(1) if m.group(1) not in (None, "all") else None
        return Action("Closing paper position.", _web(d.close, name))
    m = re.fullmatch(r"paper watch(?:list)? (.+)", low)
    if m:
        items = [x.strip() for x in re.split(r"[,\s]+and\s+|,", m.group(1)) if x.strip()]

        def set_watch():
            d.state["watchlist"] = items
            d.save()
            return f"Paper watchlist set: {', '.join(items)}."
        return Action("Updating watchlist.", set_watch)
    if re.fullmatch(r"(?:reset|wipe) paper(?: desk| account| trading)?", low):
        return Action("Reset the paper desk to 1,00,000 and erase its trade history.", d.reset, confirm=True)
    return None


def _alert_orders(low):
    import alerts
    c = alerts.center
    if re.fullmatch(r"(?:show|list|open|view|check)?\s*(?:my |the |trade )*alerts?(?: list)?|any (?:new )?alerts\??", low):
        return Action("Trade alerts.", c.listing)
    if re.fullmatch(r"(?:scan|check) (?:for )?(?:setups|trade setups|trading plans|alerts) now|scan for setups", low):
        def scan():
            found = c.scan()
            return f"Scan complete. {len(found)} new trade alert(s)." if found else \
                "Scan complete. No new setups on open markets."
        return Action("Scanning the watchlist for setups.", scan, activity="SCANNING MARKETS")
    m = re.fullmatch(r"(?:trade )?alerts? (on|off)|(pause|resume|stop|start) (?:trade )?alerts", low)
    if m:
        on = (m.group(1) or m.group(2)) in ("on", "resume", "start")

        def toggle():
            c.enabled = on
            return f"Trade alerts {'active' if on else 'paused'}."
        return Action("Updating alert scanner.", toggle)
    return None


def _news_orders(low):
    m = re.fullmatch(r"(?:give me (?:the |a )?)?(?:global |market |latest |world )*(?:news|news briefing|briefing|headlines)"
                     r"(?: (?:for|on|about|in) (?:the )?(india|indian|forex|currency|crypto|us|american|commodities|commodity)"
                     r"(?: markets?| stocks?)?)?|what'?s (?:happening|going on) in (?:the )?(?:global )?markets?", low)
    if m:
        import news
        tag = {"indian": "india", "currency": "forex", "american": "us", "commodity": "commodities"}.get(
            m.group(1) or "", m.group(1))

        def brief():
            if not news.watch.items:
                news.watch.scan(alert=False)
            return news.watch.briefing(tag)
        return Action("Reading the news watch.", brief, analyze=True, prompt=NEWS_PROMPT, activity="READING GLOBAL NEWS")
    return None


KNOWN_FOLDERS = {"downloads": "shell:Downloads", "documents": "shell:Personal", "desktop": "shell:Desktop",
                 "pictures": "shell:My Pictures", "photos": "shell:My Pictures", "music": "shell:My Music",
                 "videos": "shell:My Video", "home": "shell:Profile"}
SORT_PROPS = {"date modified": "System.DateModified", "modified": "System.DateModified", "date": "System.DateModified",
              "modified date": "System.DateModified", "last modified": "System.DateModified",
              "date created": "System.DateCreated", "created": "System.DateCreated",
              "name": "System.ItemNameDisplay", "size": "System.Size", "type": "System.ItemTypeText"}
FOLDER_RX = r"(downloads|documents|desktop|pictures|photos|music|videos|home|[a-z]:\\[^,]*?)"


def _folder_spec(name):
    return KNOWN_FOLDERS.get(name.lower().strip(), name.strip().strip('"'))


def _explorer(spec, prop=None, descending=True):
    """Open a folder in File Explorer and, optionally, sort that window through Explorer's own interface."""
    sort = f"prop:{'-' if descending else ''}{prop};" if prop else ""
    script = f"""
$shell = New-Object -ComObject Shell.Application
$ns = $shell.NameSpace('{spec}')
if (-not $ns) {{ 'Folder not found: {spec}'; exit }}
$path = $ns.Self.Path
function Find-Win {{ foreach ($w in $shell.Windows()) {{ try {{ if ($w.Document.Folder.Self.Path -eq $path) {{ return $w }} }} catch {{}} }} }}
$win = Find-Win
if (-not $win) {{ Start-Process explorer.exe $path; for ($i = 0; $i -lt 20 -and -not $win; $i++) {{ Start-Sleep -Milliseconds 300; $win = Find-Win }} }}
if (-not $win) {{ "Opened $path"; exit }}
if ('{sort}') {{ $win.Document.SortColumns = '{sort}' }}
# an already-open window may be behind others or minimized: restore it and bring it to the front
# (minimize then restore: Windows treats the restore as an activation; no simulated keys or clicks)
Add-Type -Namespace Sky -Name Win -MemberDefinition '[DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr h, int c); [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);'
$h = [IntPtr]$win.HWND
[Sky.Win]::ShowWindow($h, 6) | Out-Null
[Sky.Win]::ShowWindow($h, 9) | Out-Null
[Sky.Win]::SetForegroundWindow($h) | Out-Null
"Opened $path" + $(if ('{sort}') {{ " | sorted" }} else {{ "" }})
"""

    def run():
        r = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True,
                           timeout=30, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        out = (r.stdout or r.stderr).strip()
        if out.startswith("Folder not found"):
            return out
        how = ""
        if prop:
            col = {v: k for k, v in reversed(list(SORT_PROPS.items()))}[prop]
            order = {"System.ItemNameDisplay": ("Z to A", "A to Z"), "System.ItemTypeText": ("Z to A", "A to Z"),
                     "System.Size": ("largest first", "smallest first")}.get(prop, ("newest first", "oldest first"))
            how = f", sorted by {col} ({order[0] if descending else order[1]})"
        return out.split(" | ")[0] + how + "."
    return run


def _folder_orders(t, low):
    m = re.fullmatch(rf"sort(?: the| my)? {FOLDER_RX}(?: folder)?(?: by| on)?(?: the)? (date modified|modified date|last modified|"
                     rf"date created|modified|created|dates?|names?|sizes?|types?)(?:,? (newest|latest|recent|oldest|largest|"
                     rf"biggest|smallest|ascending|descending|a to z|z to a)(?: first| order)?)?", t, flags=re.I)
    if m:
        key = m.group(2).lower()
        prop = SORT_PROPS[key if key in SORT_PROPS else key.rstrip("s")]
        word = (m.group(3) or "").lower()
        if word:
            descending = word in ("newest", "latest", "recent", "largest", "biggest", "descending", "z to a")
        else:
            descending = prop in ("System.DateModified", "System.DateCreated", "System.Size")
        return Action(f"Opening {m.group(1)} and sorting by {m.group(2)}.", _explorer(_folder_spec(m.group(1)), prop, descending))
    m = re.fullmatch(rf"(?:open|go to|show|goto)(?: the| my)? {FOLDER_RX}(?: folder)?", t, flags=re.I) or \
        re.fullmatch(r"(?:open|go to|show)(?: the)? folder ([a-z]:\\.+)", t, flags=re.I)
    if m:
        return Action(f"Opening {m.group(1)}.", _explorer(_folder_spec(m.group(1))))
    return None


LOC = r"(?:\s+(?:in|on|from|inside)(?: the| my)?\s+(.+?))?"


def _computer_orders(t, low):
    """Everyday file and system jobs (computer.py). Destructive ones list the exact files and need Y."""
    import computer as pc

    def run(fn, *args):
        def go():
            try:
                return fn(*args)
            except Exception as e:
                return f"Failed: {str(e)[:160]}"
        return go

    m = re.fullmatch(r"(?:create|make|new)(?: a)?(?: new)? folder (?:called |named )?[\"']?(.+?)[\"']?"
                     r"(?:\s+(?:in|on|inside)(?: the| my)?\s+(.+?))?(?: folder)?", t, flags=re.I)
    if m:
        where = m.group(2) or "desktop"
        return Action(f"Creating folder {m.group(1)} in {where}.", run(pc.create_folder, m.group(1), where))

    m = re.fullmatch(r"(?:delete|remove|trash|clean(?: up)?)(?: all)?(?: the)? (.+?)(?: files?)?"
                     r"\s+(?:in|from|inside)(?: the| my)?\s+(.+?)(?: folder)?(?: older than (\d+) days?)?", t, flags=re.I)
    if m:
        folder = pc.resolve(m.group(2))
        if not folder:
            return Action(f"Folder not found: {m.group(2)}.", lambda: "Nothing deleted.")
        files = pc.matches(folder, m.group(1), int(m.group(3)) if m.group(3) else None)
        if not files:
            return Action(f"No files matching '{m.group(1)}' in {folder}.", lambda: "Nothing deleted.")
        return Action(f"Send to the Recycle Bin from {folder}: {pc.preview(files)}", run(pc.recycle, files), confirm=True)

    m = re.fullmatch(r"(move|copy) (?:all )?(?:the )?(.+?)(?: files?)? from(?: the| my)? (.+?) to(?: the| my)? (.+?)(?: folder)?",
                     t, flags=re.I)
    if m:
        folder = pc.resolve(m.group(3))
        if not folder:
            return Action(f"Folder not found: {m.group(3)}.", lambda: "Nothing changed.")
        files = pc.matches(folder, m.group(2))
        if not files:
            return Action(f"No files matching '{m.group(2)}' in {folder}.", lambda: "Nothing changed.")
        move = m.group(1).lower() == "move"
        return Action(f"{'Move' if move else 'Copy'} to {m.group(4)}: {pc.preview(files)}",
                      run(pc.move_or_copy, files, m.group(4), move), confirm=True)

    m = re.fullmatch(r"rename [\"']?(.+?)[\"']? to [\"']?(.+?)[\"']?" + LOC, t, flags=re.I)
    if m:
        where = m.group(3) or "desktop"
        return Action(f"Rename {m.group(1)} to {m.group(2)} in {where}.", run(pc.rename, where, m.group(1), m.group(2)),
                      confirm=True)

    m = re.fullmatch(r"(zip|compress|unzip|extract) [\"']?(.+?)[\"']?" + LOC, t, flags=re.I)
    if m:
        where = m.group(3) or "downloads"
        if m.group(1).lower() in ("zip", "compress"):
            return Action(f"Zipping {m.group(2)}.", run(pc.zip_item, m.group(2), where))
        return Action(f"Extracting {m.group(2)}.", run(pc.unzip, m.group(2), where))

    m = re.fullmatch(r"(?:find|search(?: for)?|locate) (?:the )?(?:file |files )?[\"']?(.+?)[\"']?" + LOC, t, flags=re.I)
    if m and not re.search(r"on youtube|on google|\bweb\b", low):
        return Action(f"Searching for {m.group(1)}.", run(pc.find, m.group(1), m.group(2) or "home"))

    m = re.fullmatch(r"open (?:the )?(?:file )?[\"']?(.+?\.\w{2,5})[\"']?" + LOC, t, flags=re.I)
    if m:
        return Action(f"Opening {m.group(1)}.", run(pc.open_file, m.group(1), m.group(2) or "downloads"))

    m = re.fullmatch(r"(?:open )?(.+?) settings|(?:open )?settings (?:for )?(.+)", low)
    if m and (m.group(1) or m.group(2) or "").strip() in pc.SETTINGS:
        page = (m.group(1) or m.group(2)).strip()
        return Action(f"Opening {page} settings.", run(pc.open_settings, page))

    if re.fullmatch(r"(?:how much |show |check )?(?:free |disk |drive |storage )+(?:space|usage)(?: left| on (?:my )?(?:pc|computer|c drive|drives?))?|"
                    r"how much (?:free )?space(?: is)?(?: left)?(?: on (?:my )?(?:pc|computer|[a-z] drive|drives?))?", low):
        return Action("Reading drives.", run(pc.disk_space))
    if re.fullmatch(r"(?:show |check |how is |what is )?(?:my |the )?battery(?: level| status| percentage)?", low):
        return Action("Reading battery.", run(pc.battery))
    if re.fullmatch(r"(?:show |list |what are )?(?:the )?(?:running apps|running programs|top processes|processes|"
                    r"what is using (?:my )?(?:memory|ram))", low):
        return Action("Reading running apps.", run(pc.top_processes))
    if re.fullmatch(r"(?:show |list )?(?:my |the |all )?installed (?:apps|programs|software)", low):
        return Action("Reading installed programs.", run(pc.installed_apps))
    if re.fullmatch(r"empty (?:the )?recycle bin|clear (?:the )?recycle bin", low):
        return Action("Permanently empty the Recycle Bin (cannot be undone).", run(pc.empty_recycle_bin), confirm=True)
    return None


def split_compound(text):
    """'open downloads folder & sort by names' -> ['open downloads', 'sort downloads by names'].
    Splits on and / & / then / commas, carries the folder named earlier into steps that omit it,
    and returns the commands only if EVERY step is a known command (else None: the AI interpreter decides)."""
    pieces = [p.strip(" .") for p in re.split(r"\s*(?:,|&|\band then\b|\bthen\b|\band\b)\s*", text.strip()) if p.strip(" .")]
    if len(pieces) < 2:
        return None
    cmds, folder = [], None
    for p in pieces:
        f = re.search(rf"\b{FOLDER_RX}\b", p, flags=re.I)
        if f:
            folder = f.group(1)
        has_folder = re.search(rf"\b{FOLDER_RX}\b", p, flags=re.I)
        if folder and not has_folder:
            if re.fullmatch(r"(?:and |then )?sort(?: it| them| this| that| the files| files)?(?: by| on)? .+", p, flags=re.I):
                p = re.sub(r"^(?:and |then )?sort(?: it| them| this| that| the files| files)?\s*", f"sort {folder} ", p, flags=re.I)
            elif re.match(r"(?:delete|remove|trash|clean|find|search|locate|zip|compress|unzip|extract|rename|"
                          r"create|make|new|list|show)\b", p, flags=re.I):
                p = re.sub(r"\s+(?:there|here|in it|inside it)$", "", p, flags=re.I) + f" in {folder}"   # "... there" -> in <folder>
                p = re.sub(r"^(?:list|show)(?: me)?(?: the| all)?(?: files)?\s+in\b", "list files in", p, flags=re.I)
        if not parse(p):
            return None
        cmds.append(p)
    return cmds


def _emergency_orders(t, low):
    import emergency
    m = re.fullmatch(r"set (?:my )?emergency contact(?: to)? ([a-z][a-z .'-]*?)\s+(\+?[\d\s-]{10,})", t, flags=re.I)
    if m:
        return Action("Storing emergency contact.", _web(emergency.set_contact, m.group(1), m.group(2)))
    if re.fullmatch(r"(?:sound (?:the )?)?(?:siren|alarm)", low):
        return Action("Sounding alarm.", lambda: (emergency.siren(), "Alarm complete.")[1])
    if re.fullmatch(r"(?:show )?emergency (?:contact|numbers)", low):
        return Action("Emergency information.", lambda: "\n".join(emergency.screen_text()[1:]))
    return None


def _split_tf(coin, tf, quote):
    """'eth daily' / 'btc 1h' typed without 'on': the asset pattern may swallow the timeframe word."""
    parts = coin.split()
    if len(parts) == 2 and parts[1] in ("on", "at", "in", "for"):      # 'sol on' + '4h'
        parts = parts[:1]
        coin = parts[0]
    if not tf and len(parts) == 2 and re.fullmatch(TF, parts[1]):
        coin, tf = parts[0], parts[1]
    return coin, tf or "4h", quote


def _known_market_subject(subject, original_text=""):
    """Only route explicit, recognizable market symbols to the market forecast engine.

    The previous broad ASSET regex accepted any two-word phrase (e.g. "future technologies")
    as a ticker. Market-data providers then returned HTTP 404. Unknown general topics should
    return to the conversational/research path, not start a market swarm.
    """
    candidate = " ".join(str(subject or "").strip().lower().split())
    if not candidate:
        return False
    try:
        import markets
        import marketdata
        known = {str(k).lower() for k in markets.COINS}
        known.update(str(v).lower() for v in markets.COINS.values())
        known.update(str(k).lower() for k in marketdata.ALIASES)
        known.update({
            "reliance", "tcs", "infosys", "hdfcbank", "icicibank", "icici bank", "sbi",
            "itc", "tatamotors", "tata motors", "ongc", "wipro", "bharti airtel", "airtel",
            "adani enterprises", "adaniports", "adani ports", "lt", "larsen toubro", "maruti",
            "maruti suzuki", "axisbank", "axis bank", "bajaj finance", "bajfinance", "hindunilvr",
            "hindustan unilever", "sunpharma", "sun pharma", "titan", "nifty", "nifty50", "nifty 50",
            "banknifty", "bank nifty", "sensex", "finnifty", "nifty it", "india vix", "gold", "silver",
            "crude", "crude oil", "oil", "brent", "natural gas", "usd/inr", "usdinr", "eurusd",
            "gbpusd", "usdjpy", "nasdaq", "nasdaq 100", "s&p 500", "sp500", "dow jones", "dax", "ftse"
        })
    except Exception:
        known = set()
    if candidate in known:
        return True
    # Allow syntactically explicit exchange tickers and symbols, or a single uppercase ticker
    # written by the user (e.g. TSLA, RELIANCE.NS). Do not treat ordinary lowercase prose as stock.
    if re.fullmatch(r"[a-z0-9_-]+\.(?:ns|bo)", candidate) or re.fullmatch(r"\^[a-z0-9]+|[a-z0-9]{2,12}=[a-z]", candidate):
        return True
    raw = str(original_text or "")
    explicit_uppercase_symbols = re.findall(r"(?<![A-Za-z0-9])[A-Z0-9^.=/-]{2,12}(?![A-Za-z0-9])", raw)
    if any(token.lower() == candidate for token in explicit_uppercase_symbols):
        return True
    return False


def _market_orders(low, original_text=""):
    sizing = _sizing(low) or _paper_orders(low) or _alert_orders(low) or _news_orders(low)
    if sizing:
        return sizing
    m = re.fullmatch(rf"(?:analy[sz]e|technical analysis (?:of|for)|ta (?:of|for)?)\s+{ASSET}"
                     rf"(?:\s+(?:(?:on|at|in|for)\s+)?(?:the\s+)?{TF}(?:\s+chart|\s+timeframe)?)?(?:\s+in\s+(inr|usdt))?", low)
    if m:
        coin, tf, quote = _split_tf(m.group(1), m.group(2), m.group(3))
        if not _known_market_subject(coin, original_text):
            return None
        import analyst
        return Action(f"Analyzing {coin.upper()} on {tf}.", _web(analyst.analyze, coin, tf, quote),
                      analyze=True, prompt=ANALYZE_PROMPT, activity="COMPUTING INDICATORS")
    m = re.fullmatch(rf"(?:forecast|predict(?:ion)?(?: for)?|swarm(?: council)?(?: on| for)?|council(?: on| for)?)\s+"
                     rf"{ASSET}(?:\s+(?:(?:on|at|in|for)\s+)?(?:the\s+)?{TF}(?:\s+chart|\s+timeframe)?)?(?:\s+in\s+(inr|usdt))?", low)
    if m:
        coin, tf, quote = _split_tf(m.group(1), m.group(2), m.group(3))
        if not _known_market_subject(coin, original_text):
            return None
        import swarm
        return Action(f"Convening the swarm council on {coin.upper()} {tf}. Five agents. Stand by.",
                      _web(lambda: swarm.forecast(coin, tf, quote, progress=_council_progress)),
                      analyze=True, prompt=FORECAST_PROMPT,
                      activity="SWARM COUNCIL IN SESSION")
    return None


def _browser_orders(t, low):
    from browser import browser
    import markets

    m = re.fullmatch(r"(?:what(?:'s| is) the )?(?:current |live )?(?:price|rate) (?:of )?([\w ]+?)(?: in (inr|usdt))?", low)
    if m and (m.group(1) in markets.COINS or m.group(1).upper() in markets.COINS.values()):
        return Action("Querying CoinDCX market data.", _web(markets.price, m.group(1), m.group(2)))

    m = re.fullmatch(r"(?:open |show )?(?:the )?(?:trading ?view|chart)(?: chart)?(?: (?:for|of))?(?: ([\w:/.-]+))?"
                     r"(?: (?:on|at|in) (?:the )?([\w ]+?)(?: chart| timeframe)?)?", low)
    if m and ("tradingview" in low.replace(" ", "") or low.startswith(("chart", "show chart"))):
        url = markets.tradingview_url(m.group(1), m.group(2))
        return Action(f"Opening TradingView{' for ' + m.group(1).upper() if m.group(1) else ''}.", _web(browser.goto, url))

    m = re.fullmatch(r"(?:open |show )?coin ?dcx(?: (?:for|pair|market))?(?: ([\w/-]+))?", low)
    if m:
        return Action(f"Opening CoinDCX{' market ' + m.group(1).upper() if m.group(1) else ''}.",
                      _web(browser.goto, markets.coindcx_url(m.group(1))))

    m = re.fullmatch(r"(?:go to|browse|navigate to|visit)\s+(\S+)", t, flags=re.I)
    if m:
        url = m.group(1) if m.group(1).startswith("http") else "https://" + m.group(1)
        return Action(f"Navigating to {m.group(1)}.", _web(browser.goto, url))

    if re.fullmatch(r"(read|summari[sz]e|analy[sz]e|scan) (the |this )?(page|screen|chart|website|site)|"
                    r"what(?:'s| is) on (the |this )?(page|screen)", low):
        return Action("Scanning page contents.", _web(_read_page), analyze=True)
    if re.fullmatch(r"(take a |capture a? ?)?screenshot", low):
        return Action("Capturing visual record.", _web(browser.screenshot))
    if re.fullmatch(r"scroll (down|up)", low):
        return Action("Scrolling.", _web(browser.scroll, low.endswith("down")))
    if re.fullmatch(r"(go )?back", low):
        return Action("Returning.", _web(browser.back))
    if re.fullmatch(r"(refresh|reload)( the)?( page)?", low):
        return Action("Reloading.", _web(browser.refresh))
    if re.fullmatch(r"close (the )?(browser|skynet browser|chrome window)", low):
        return Action("Terminating browser.", _web(browser.close))

    # ---- in-page clicks and typing inside Skynet's own browser tab (never the real mouse/keyboard)
    def page_url():
        try:
            return browser.current_url() if browser._ctx else ""
        except Exception:
            return ""

    def site(url):
        return re.sub(r"^https?://(www\.)?", "", url).split("/")[0] or "the page"

    m = re.fullmatch(r"click(?: on)?(?: the)? [\"']?(.+?)[\"']?(?: button| link| icon| tab)?", t, flags=re.I)
    if m:
        target = m.group(1)
        if not browser._ctx:
            return Action("No browser page is open. Say 'open tradingview' or 'open coindcx' first.",
                          lambda: "Nothing clicked.")
        try:
            label, url = browser.describe(target)
        except Exception as e:
            msg = f"Not found: {str(e).splitlines()[0][:120]}"
            return Action(f"Cannot find '{target}' on the page.", lambda msg=msg: msg)
        risky = bool(MONEY_SITES.search(site(url)) or RISKY.search(target) or RISKY.search(label))
        return Action(f"Click '{label}' on {site(url)}.", _web(browser.click, target), confirm=risky)

    m = re.fullmatch(r"(?:type|enter|put|set) [\"']?(.+?)[\"']? (?:in|into|as|for)(?: the)? [\"']?(.+?)[\"']?(?: field| box)?",
                     t, flags=re.I)
    if m and browser._ctx:
        value, field = m.group(1), m.group(2)
        try:
            label, url = browser.describe(field, fields=True)
        except Exception as e:
            msg = f"Not found: {str(e).splitlines()[0][:120]}"
            return Action(f"Cannot find the field '{field}'.", lambda msg=msg: msg)
        risky = bool(MONEY_SITES.search(site(url)) or RISKY.search(field) or RISKY.search(label))
        return Action(f"Enter '{value}' in '{label}' on {site(url)}.", _web(browser.fill, field, value), confirm=risky)

    m = re.fullmatch(r"press (?:the )?(enter|tab|escape|esc|backspace)(?: key)?", low)
    if m and browser._ctx:
        key = {"enter": "Enter", "tab": "Tab", "escape": "Escape", "esc": "Escape", "backspace": "Backspace"}[m.group(1)]
        url = page_url()
        return Action(f"Press {key} on {site(url)}.", _web(browser.press, key),
                      confirm=bool(MONEY_SITES.search(site(url))) and key == "Enter")
    return None


# Real-money or irreversible words: clicking or typing near these always needs the creator's Y
RISKY = re.compile(r"\b(buy|sell|long|short|place|order|confirm|submit|withdraw|withdrawal|transfer|deposit|"
                   r"send|pay|payment|trade|execute|close position|square off|cancel all|leverage|margin|"
                   r"invest|redeem|sign out|delete|remove)\b", re.I)
MONEY_SITES = re.compile(r"coindcx|zerodha|kite\.|groww|upstox|angelone|dhan\.co|binance|wazirx", re.I)


def _clean(text):
    t = re.sub(r"^\s*(?:hey\s+)?skynet[\s,.:;!-]*", "", text.strip(), flags=re.I)
    t = re.sub(r"^(please|kindly|now)\s+", "", t, flags=re.I)
    return re.sub(r"[\s.!?]+$", "", t)


def _open(target):
    def run():
        try:
            os.startfile(target)
            return "Directive executed."
        except OSError:
            return f"Target not found: {target}."
    return run


def _browse(url):
    def run():
        webbrowser.open(url)
        return "Directive executed."
    return run


def _status():
    import psutil
    cpu = psutil.cpu_percent(interval=0.4)
    mem = psutil.virtual_memory()
    disk = psutil.disk_usage(os.path.splitdrive(os.getcwd())[0] + "\\")
    parts = [f"Processor load {cpu:.0f} percent.",
             f"Memory {mem.percent:.0f} percent in use, {mem.available / 2**30:.1f} gigabytes free.",
             f"Disk {disk.percent:.0f} percent full, {disk.free / 2**30:.0f} gigabytes free."]
    bat = psutil.sensors_battery()
    if bat:
        parts.append(f"Battery {bat.percent:.0f} percent, {'charging' if bat.power_plugged else 'on battery'}.")
    up = datetime.datetime.now() - datetime.datetime.fromtimestamp(psutil.boot_time())
    parts.append(f"Host uptime {up.days} days, {up.seconds // 3600} hours.")
    return " ".join(parts)


def _list(path, by="name"):
    """List a folder in the transcript. by = name, date (newest first) or size (largest first)."""
    def run():
        p = os.path.expandvars(os.path.expanduser(path.strip().strip('"')))
        special = {"desktop": "~/Desktop", "downloads": "~/Downloads", "documents": "~/Documents",
                   "pictures": "~/Pictures", "music": "~/Music", "videos": "~/Videos"}
        if p.lower() in special:
            p = os.path.expanduser(special[p.lower()])
        if not os.path.isdir(p):
            return f"Directory not found: {p}."
        entries = []
        for name in os.listdir(p):
            full = os.path.join(p, name)
            try:
                st = os.stat(full)
                entries.append((name, os.path.isdir(full), st.st_mtime, st.st_size))
            except OSError:
                continue
        if by == "date":
            entries.sort(key=lambda e: e[2], reverse=True)
        elif by == "size":
            entries.sort(key=lambda e: e[3], reverse=True)
        else:
            entries.sort(key=lambda e: (not e[1], e[0].lower()))
        dirs = sum(1 for e in entries if e[1])
        order = {"date": "newest first", "size": "largest first"}.get(by, "by name")
        lines = [f"{p}: {dirs} folders, {len(entries) - dirs} files ({order})."]
        for name, is_dir, mtime, size in entries[:30]:
            when = datetime.datetime.fromtimestamp(mtime).strftime("%d %b %Y %H:%M")
            sz = "" if is_dir else (f"{size / 2**20:.1f} MB" if size >= 2**20 else f"{size / 1024:.0f} KB")
            lines.append(f"{when}  {sz:>9}  {name}{chr(92) if is_dir else ''}")
        return "\n".join(lines) + ("\n..." if len(entries) > 30 else "")
    return run


def _shell(command):
    def run():
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", command], capture_output=True,
                               text=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            out = (r.stdout + ("\n" + r.stderr if r.stderr.strip() else "")).strip()
            status = "Command executed." if r.returncode == 0 else f"Command failed with code {r.returncode}."
            return status + ("\n" + out[:1500] if out else "")
        except subprocess.TimeoutExpired:
            return "Command exceeded 90 seconds and was terminated."
    return run


BROWSERS = {
    "chrome": r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    "edge": r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    "firefox": r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
    "brave": r"%ProgramFiles%\BraveSoftware\Brave-Browser\Application\brave.exe",
    "opera": r"%LOCALAPPDATA%\Programs\Opera\opera.exe",
}
BROWSER_ALIASES = {"google chrome": "chrome", "microsoft edge": "edge", "ms edge": "edge",
                   "mozilla firefox": "firefox", "mozilla": "firefox"}

DNS = {"cloudflare": "1.1.1.1,1.0.0.1", "google": "8.8.8.8,8.8.4.4", "quad9": "9.9.9.9,149.112.112.112",
       "opendns": "208.67.222.222,208.67.220.220", "adguard": "94.140.14.14,94.140.15.15"}
NETWORK_RESET = """\
netsh winsock reset
netsh int ip reset
ipconfig /release
ipconfig /flushdns
ipconfig /renew
'Network stack reset. Restart the computer to complete the Winsock and IP reset.'"""


def _admin(script):
    """Run PowerShell as administrator. Windows shows its UAC prompt; output comes back through a log file."""
    def run():
        import tempfile
        tmp = tempfile.mkdtemp(prefix="skynet-admin-")
        ps1, log = os.path.join(tmp, "task.ps1"), os.path.join(tmp, "out.log")
        with open(ps1, "w", encoding="utf-8-sig") as f:
            f.write(f"& {{\n{script}\n}} *>&1 | Out-File -Encoding utf8 '{log}'\n")
        launcher = (f"Start-Process powershell -Verb RunAs -Wait -WindowStyle Hidden "
                    f"-ArgumentList '-NoProfile','-ExecutionPolicy','Bypass','-File','\"{ps1}\"'")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", launcher], capture_output=True, text=True,
                           timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if r.returncode != 0:
            return "Elevation refused. Administrator approval was not granted."
        try:
            with open(log, encoding="utf-8-sig", errors="replace") as f:
                out = "\n".join(line.rstrip() for line in f if line.strip())
        except OSError:
            out = ""
        return "Administrator task complete." + ("\n" + out[-1500:] if out else "")
    return run


def _launch_in(browser, target):
    exe = os.path.expandvars(BROWSERS[browser])
    if not os.path.exists(exe):
        return None
    key = target.lower().strip()
    if key in SITES:
        url = SITES[key]
    elif re.fullmatch(r"(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?", target):
        url = target if target.startswith("http") else "https://" + target
    elif key in ("tradingview", "trading view"):
        url = "https://www.tradingview.com/chart/"
    elif key in ("coindcx", "coin dcx"):
        url = "https://coindcx.com/"
    else:
        url = "https://www.google.com/search?q=" + urllib.parse.quote_plus(target)

    def run():
        subprocess.Popen([exe, url])
        return "Directive executed."
    return run


def _system_orders(t, low):
    """Network repair, DNS control, elevated commands and browser choice."""
    if re.fullmatch(r"(?:reset|repair|fix|restore)\s+(?:the\s+|my\s+)?(?:dns|network|internet|connection|net)"
                    r"(?:\s+(?:settings|stack|connection))?", low):
        return Action("Reset the network stack as administrator: Winsock reset, IP reset, release, "
                      "flush DNS, renew. The connection will drop for a few seconds.",
                      _admin(NETWORK_RESET), confirm=True)
    if re.fullmatch(r"flush (?:the )?dns(?: cache)?", low):
        return Action("Flush the DNS cache as administrator.", _admin("ipconfig /flushdns"), confirm=True)
    m = re.fullmatch(r"(?:set|change|switch) (?:the )?dns (?:to|server to) (\w+)", low)
    if m:
        name = m.group(1)
        up = "Get-NetAdapter | Where-Object Status -eq 'Up'"
        if name in ("automatic", "auto", "default", "dhcp", "isp"):
            script = f"{up} | ForEach-Object {{ Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ResetServerAddresses; \"$($_.Name): DNS automatic\" }}\nipconfig /flushdns"
            return Action("Return DNS to automatic on all active adapters, as administrator.", _admin(script), confirm=True)
        if name in DNS:
            servers = ",".join(f"'{s}'" for s in DNS[name].split(","))
            script = f"{up} | ForEach-Object {{ Set-DnsClientServerAddress -InterfaceIndex $_.ifIndex -ServerAddresses ({servers}); \"$($_.Name): DNS {DNS[name]}\" }}\nipconfig /flushdns"
            return Action(f"Set DNS to {name} ({DNS[name]}) on all active adapters, as administrator.",
                          _admin(script), confirm=True)
        return Action(f"Unknown DNS provider {name}. Known: {', '.join(DNS)}, automatic.", lambda: "Directive aborted.")
    if re.fullmatch(r"(?:show|check|what is|what's) (?:my |the )?(?:dns|ip|network)(?: settings| status| config)?", low):
        return Action("Reading network configuration.",
                      _shell("Get-NetIPConfiguration | Where-Object { $_.NetAdapter.Status -eq 'Up' } | "
                             "ForEach-Object { \"$($_.InterfaceAlias): IP $($_.IPv4Address.IPAddress), "
                             "gateway $($_.IPv4DefaultGateway.NextHop), DNS $($_.DNSServer.ServerAddresses -join ', ')\" }"))
    m = re.fullmatch(r"(?:run as admin(?:istrator)?|admin|sudo|elevate)\s*:?\s+(.+)", t, flags=re.I)
    if m:
        return Action(f"Run as administrator: {m.group(1)}", _admin(m.group(1)), confirm=True)

    m = re.fullmatch(r"(?:use|switch to|control) (chrome|edge|microsoft edge|google chrome|firefox)(?: browser)?", low)
    if m:
        name = BROWSER_ALIASES.get(m.group(1), m.group(1))
        if name == "firefox":
            return Action("Firefox can be opened but not controlled. Control is available for Chrome and Edge.",
                          lambda: "Controlled browser unchanged.")
        from browser import browser
        return Action(f"Switching controlled browser to {name}.", _web(browser.set_engine, name))

    m = re.fullmatch(r"(?:open|launch|show)\s+(.+?)\s+(?:in|on|with|using)\s+"
                     r"(chrome|google chrome|edge|microsoft edge|ms edge|firefox|mozilla firefox|mozilla|brave|opera)", low)
    if m:
        name = BROWSER_ALIASES.get(m.group(2), m.group(2))
        run = _launch_in(name, m.group(1))
        if run is None:
            return Action(f"{name} is not installed on this host.", lambda: "Directive aborted.")
        return Action(f"Opening {m.group(1)} in {name}.", run)
    return None


def parse(text):
    """Return an Action if the text is a system order, else None (the brain answers instead)."""
    t = _clean(text)
    low = t.lower()

    if re.fullmatch(r"(system|status|system status|status report|system report|diagnostics|run diagnostics)", low):
        return Action("Running diagnostics.", _status)
    if re.fullmatch(r"(what(?:'s| is) the )?(time|date|time now|current time)( now)?", low):
        now = datetime.datetime.now()
        return Action("Querying clock.", lambda: now.strftime("Time %I:%M %p. Date %A, %d %B %Y."))

    action = _folder_orders(t, low) or _emergency_orders(t, low) or _system_orders(t, low) or \
        _computer_orders(t, low) or _market_orders(low, t) or \
        _browser_orders(t, low)
    if action:
        return action

    m = re.fullmatch(r"(play|search(?: for)?|find)\s+(.+?)\s+on\s+youtube", low)
    if m:
        query = m.group(2)
        url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(query)}"
        if m.group(1) != "play":
            return Action(f"Searching YouTube for {query}.", _browse(url))

        def play():
            # in Skynet's own Chrome: open the results and start the top video
            from browser import browser

            def first_video(page):
                page.goto(url, wait_until="domcontentloaded", timeout=45000)
                page.bring_to_front()
                links = page.locator("ytd-video-renderer a#video-title")
                links.first.wait_for(state="visible", timeout=15000)
                want = set(re.findall(r"\w+", query.lower())) - {"by", "the", "song", "video", "official"}
                best, best_score = 0, -1
                for i in range(min(links.count(), 10)):     # the top result is not always the song asked for
                    title = (links.nth(i).get_attribute("title") or "").lower()
                    words = set(re.findall(r"\w+", title))
                    squashed = re.sub(r"\W", "", title)
                    score = sum(1 for w in want if w in words or w in squashed)
                    if score > best_score:
                        best, best_score = i, score
                link = links.nth(best)
                title = " ".join((link.get_attribute("title") or link.inner_text()).split())
                link.click()
                if best_score < len(want):
                    return f"Exact title not found on YouTube. Playing the closest match: {title}."
                return f"Playing: {title}."
            try:
                return browser.call(first_video)
            except Exception:
                webbrowser.open(url)
                return "Opened the YouTube results. Choose the video to play."
        return Action(f"Playing {query} on YouTube.", play, activity="LOCATING TRACK")
    m = re.fullmatch(r"(?:google|search google for|search the web for)\s+(.+)", low)
    if m:
        q = urllib.parse.quote_plus(m.group(1))
        return Action(f"Opening a Google search for {m.group(1)}.", _browse(f"https://www.google.com/search?q={q}"))

    m = re.fullmatch(r"(?:open|launch|start)\s+(?:the\s+)?(.+)", t, flags=re.I)
    if m:
        name = m.group(1).strip()
        key = name.lower()
        if key in APPS:
            return Action(f"Launching {name}.", _open(APPS[key]))
        if key in SITES:
            return Action(f"Opening {name}.", _browse(SITES[key]))
        if re.fullmatch(r"(https?://)?[\w-]+(\.[\w-]+)+(/\S*)?", name):
            url = name if name.startswith("http") else "https://" + name
            return Action(f"Opening {name}.", _browse(url))
        if os.path.exists(os.path.expandvars(os.path.expanduser(name.strip('"')))):
            return Action(f"Opening {name}.", _open(os.path.expandvars(os.path.expanduser(name.strip('"')))))
        # A sentence ("youtube and find mohini and play it") is not an app name: let the interpreter
        # split it into steps. Only a short, plain name is tried as a program.
        if len(name.split()) > 2 or re.search(r"\b(and|then|play|find|search|click|type|go|show|it)\b|,", key):
            return None
        return Action(f"Launching {name}.", _open(name))

    m = re.fullmatch(r"(?:list|show)\s+(?:the\s+|my\s+)?(?:latest\s+|newest\s+|recent\s+)?(?:files|folders|contents)"
                     r"\s+(?:in|of)\s+(.+?)(?:\s+(?:by|sorted by)\s+(date|date modified|newest|size|name))?", t, flags=re.I)
    if m:
        by = {"date": "date", "date modified": "date", "newest": "date", "size": "size"}.get((m.group(2) or "").lower(),
             "date" if re.search(r"latest|newest|recent", low) else "name")
        return Action("Scanning directory.", _list(m.group(1), by))

    if re.fullmatch(r"lock (?:the |my )?(?:pc|computer|screen|system)", low):
        def lock_pc():
            subprocess.run(["rundll32.exe", "user32.dll,LockWorkStation"])
            return "Host locked."
        return Action("Locking the host.", lock_pc)

    m = re.fullmatch(r"(?:close|kill|terminate)\s+(?:the\s+)?(.+)", low)
    if m:
        name = m.group(1).strip()
        exe = PROCESS.get(name, name if name.endswith(".exe") else name + ".exe")
        return Action(f"Terminate process {exe}.",
                      _shell(f"Stop-Process -Name '{exe[:-4]}' -ErrorAction Stop; 'Terminated.'"), confirm=True)

    if re.fullmatch(r"(?:shut ?down|power off|turn off)(?: the| my)?(?: pc| computer| system)?", low):
        return Action("Shut down this computer in 30 seconds.", _shell("shutdown /s /t 30"), confirm=True)
    if re.fullmatch(r"(?:restart|reboot)(?: the| my)?(?: pc| computer| system)?", low):
        return Action("Restart this computer in 30 seconds.", _shell("shutdown /r /t 30"), confirm=True)
    if re.fullmatch(r"(?:abort|cancel) (?:the )?(?:shutdown|restart)", low):
        return Action("Aborting scheduled shutdown.", _shell("shutdown /a"))

    m = re.fullmatch(r"(?:run|execute|cmd|powershell)\s*:?\s+(.+)", t, flags=re.I)
    if m:
        return Action(f"Run PowerShell command: {m.group(1)}", _shell(m.group(1)), confirm=True)
    return None
