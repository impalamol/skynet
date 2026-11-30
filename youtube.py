"""YouTube channel manager: uploads, scheduling, titles/descriptions, comments and channel stats.

Uses the official YouTube Data API v3 and YouTube Analytics API through the creator's own
Google Cloud project (free). One-time setup:
  1. console.cloud.google.com -> new project -> enable "YouTube Data API v3" and
     "YouTube Analytics API".
  2. OAuth consent screen: External, add yourself as a test user.
  3. Credentials -> Create OAuth client ID -> Desktop app -> Download JSON.
  4. Save it as  youtube/client_secret.json  in the Skynet folder, then say "connect youtube".
     Your browser opens once for Google sign-in.

- The sign-in token is encrypted with the creator's login key (like the journal) and is
  readable only in an unlocked session.
- Uploads go up PRIVATE (or scheduled); publishing and comment replies always need Y/N in the app.
- Quota: 10,000 units/day free. An upload costs about 1,600 (so ~6 uploads a day), a reply 50,
  reading stats or comments 1-5.
"""

import datetime
import json
import os
import re
import secrets

HERE = os.path.dirname(os.path.abspath(__file__))
DIR = os.path.join(HERE, "youtube")
CLIENT = os.path.join(DIR, "client_secret.json")
TOKEN = os.path.join(DIR, "token.enc")
SCOPES = ["https://www.googleapis.com/auth/youtube.upload",
          "https://www.googleapis.com/auth/youtube.force-ssl",
          "https://www.googleapis.com/auth/youtube.readonly",
          "https://www.googleapis.com/auth/yt-analytics.readonly"]
MUSIC_CATEGORY = "10"
SETUP = ("YouTube is not set up yet. One time: in console.cloud.google.com create a project, enable "
         "'YouTube Data API v3' and 'YouTube Analytics API', set the OAuth consent screen to External with "
         "yourself as a test user, create an OAuth client ID of type Desktop app, download its JSON and save it "
         f"as {CLIENT}. Then say 'connect youtube'.")


class NotConnected(Exception):
    pass


class Channel:
    def __init__(self):
        self.key = None            # the creator's 32-byte memory key, set after login
        self._creds = None
        self._yt = None
        self._an = None
        self.info = {}             # last channel stats
        self.videos = []           # last recent-videos list
        self.comments = []         # last comment threads
        self.analytics = {}

    # ------------------------------------------------------------ auth
    def ready(self):
        return os.path.exists(CLIENT)

    def connected(self):
        return os.path.exists(TOKEN) and self.key is not None

    def _save(self, creds):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        nonce = secrets.token_bytes(12)
        blob = AESGCM(self.key).encrypt(nonce, creds.to_json().encode(), b"skynet-youtube")
        os.makedirs(DIR, exist_ok=True)
        with open(TOKEN + ".tmp", "wb") as f:
            f.write(nonce + blob)
        os.replace(TOKEN + ".tmp", TOKEN)

    def _load(self):
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        from google.oauth2.credentials import Credentials
        with open(TOKEN, "rb") as f:
            blob = f.read()
        data = json.loads(AESGCM(self.key).decrypt(blob[:12], blob[12:], b"skynet-youtube"))
        return Credentials.from_authorized_user_info(data, SCOPES)

    def connect(self):
        """One-time Google sign-in in the creator's browser."""
        if not self.ready():
            return SETUP
        if self.key is None:
            return "Log in to Skynet first."
        from google_auth_oauthlib.flow import InstalledAppFlow
        flow = InstalledAppFlow.from_client_secrets_file(CLIENT, SCOPES)
        creds = flow.run_local_server(port=0, open_browser=True, prompt="consent",
                                      success_message="Skynet is connected to your YouTube channel. You can close this tab.")
        self._save(creds)
        self._creds, self._yt, self._an = creds, None, None
        info = self.stats()
        return f"YouTube connected: {info['title']}, {info['subscribers']:,} subscribers."

    def _services(self):
        if not self.ready():
            raise NotConnected(SETUP)
        if self.key is None:
            raise NotConnected("Log in to Skynet first.")
        if not os.path.exists(TOKEN):
            raise NotConnected("YouTube is not connected. Say 'connect youtube'.")
        from google.auth.transport.requests import Request
        from googleapiclient.discovery import build
        if self._creds is None:
            self._creds = self._load()
        if not self._creds.valid:
            self._creds.refresh(Request())
            self._save(self._creds)
            self._yt = self._an = None
        if self._yt is None:
            self._yt = build("youtube", "v3", credentials=self._creds, cache_discovery=False)
            self._an = build("youtubeAnalytics", "v2", credentials=self._creds, cache_discovery=False)
        return self._yt, self._an

    # ------------------------------------------------------------ reading
    def stats(self):
        yt, an = self._services()
        ch = yt.channels().list(part="snippet,statistics,contentDetails", mine=True).execute()["items"][0]
        s = ch["statistics"]
        self.info = {"id": ch["id"], "title": ch["snippet"]["title"],
                     "subscribers": int(s.get("subscriberCount", 0)), "views": int(s.get("viewCount", 0)),
                     "videos": int(s.get("videoCount", 0)),
                     "uploads": ch["contentDetails"]["relatedPlaylists"]["uploads"]}
        try:
            end = datetime.date.today()
            start = end - datetime.timedelta(days=28)
            r = an.reports().query(ids="channel==MINE", startDate=start.isoformat(), endDate=end.isoformat(),
                                   metrics="views,estimatedMinutesWatched,subscribersGained,subscribersLost,likes"
                                   ).execute()
            row = (r.get("rows") or [[0, 0, 0, 0, 0]])[0]
            self.analytics = {"views": int(row[0]), "minutes": int(row[1]), "gained": int(row[2]),
                              "lost": int(row[3]), "likes": int(row[4])}
        except Exception as e:
            self.analytics = {"error": str(e)[:120]}
        return self.info

    def recent(self, n=10):
        yt, _ = self._services()
        if not self.info:
            self.stats()
        items = yt.playlistItems().list(part="contentDetails", playlistId=self.info["uploads"],
                                        maxResults=n).execute().get("items", [])
        ids = [i["contentDetails"]["videoId"] for i in items]
        if not ids:
            self.videos = []
            return []
        vids = yt.videos().list(part="snippet,statistics,status", id=",".join(ids)).execute().get("items", [])
        self.videos = [{"id": v["id"], "title": v["snippet"]["title"], "published": v["snippet"]["publishedAt"],
                        "privacy": v["status"]["privacyStatus"],
                        "views": int(v["statistics"].get("viewCount", 0)),
                        "likes": int(v["statistics"].get("likeCount", 0)),
                        "comments": int(v["statistics"].get("commentCount", 0))} for v in vids]
        return self.videos

    def fetch_comments(self, n=20):
        yt, _ = self._services()
        if not self.info:
            self.stats()
        r = yt.commentThreads().list(part="snippet", allThreadsRelatedToChannelId=self.info["id"], order="time",
                                     maxResults=n, textFormat="plainText").execute()
        old = {c["id"]: c.get("draft", "") for c in self.comments}
        self.comments = []
        for t in r.get("items", []):
            top = t["snippet"]["topLevelComment"]
            sn = top["snippet"]
            self.comments.append({"id": top["id"], "video": t["snippet"].get("videoId", ""),
                                  "author": sn.get("authorDisplayName", ""), "text": sn.get("textDisplay", ""),
                                  "when": sn.get("publishedAt", ""), "replies": t["snippet"].get("totalReplyCount", 0),
                                  "draft": old.get(top["id"], "")})
        return self.comments

    # ------------------------------------------------------------ writing (the app asks Y/N first)
    def reply(self, comment_id, text):
        yt, _ = self._services()
        yt.comments().insert(part="snippet", body={"snippet": {"parentId": comment_id, "textOriginal": text}}).execute()
        for c in self.comments:
            if c["id"] == comment_id:
                c["replies"] += 1
                c["draft"] = ""
        return "Reply posted."

    def upload(self, path, meta, progress=lambda pct: None):
        """meta: title, description, tags, privacy, publish_at (UTC ISO or None), thumbnail, playlist."""
        from googleapiclient.http import MediaFileUpload
        yt, _ = self._services()
        status = {"privacyStatus": "private" if meta.get("publish_at") else meta.get("privacy", "private"),
                  "selfDeclaredMadeForKids": False}
        if meta.get("publish_at"):
            status["publishAt"] = meta["publish_at"]
        body = {"snippet": {"title": meta["title"][:100], "description": meta["description"][:5000],
                            "tags": meta.get("tags", [])[:30], "categoryId": MUSIC_CATEGORY},
                "status": status}
        media = MediaFileUpload(path, chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4")
        req = yt.videos().insert(part="snippet,status", body=body, media_body=media)
        resp = None
        while resp is None:
            st, resp = req.next_chunk()
            if st:
                progress(st.progress())
        vid = resp["id"]
        notes = []
        if meta.get("thumbnail") and os.path.exists(meta["thumbnail"]):
            try:
                yt.thumbnails().set(videoId=vid, media_body=MediaFileUpload(meta["thumbnail"])).execute()
            except Exception as e:      # custom thumbnails need a verified channel
                notes.append(f"thumbnail not set ({str(e)[:80]})")
        if meta.get("playlist"):
            try:
                pid = self._playlist(meta["playlist"])
                yt.playlistItems().insert(part="snippet", body={"snippet": {
                    "playlistId": pid, "resourceId": {"kind": "youtube#video", "videoId": vid}}}).execute()
            except Exception as e:
                notes.append(f"playlist not set ({str(e)[:80]})")
        when = f"scheduled for {meta['publish_at']} UTC" if meta.get("publish_at") else status["privacyStatus"]
        return (f"Uploaded: https://youtu.be/{vid} ({when})." + (" Note: " + "; ".join(notes) + "." if notes else ""))

    def _playlist(self, name):
        yt, _ = self._services()
        for p in yt.playlists().list(part="snippet", mine=True, maxResults=50).execute().get("items", []):
            if p["snippet"]["title"].lower() == name.lower():
                return p["id"]
        return yt.playlists().insert(part="snippet,status", body={
            "snippet": {"title": name}, "status": {"privacyStatus": "public"}}).execute()["id"]


# ---------------------------------------------------------------- metadata and scheduling helpers
META_PROMPT = """You write YouTube metadata for a lyric video by an independent lyricist. Reply with JSON only:
{"title": "...", "description": "...", "tags": ["...", "..."], "hashtags": ["#...", "#..."]}
- title: at most 70 characters, the song title first, then "(Lyric Video)" or "| Lyrics", no clickbait.
- description: 2 short lines about the song's mood and story, then the credit line exactly as given, then a blank line,
  then "LYRICS" and the full lyrics exactly as given, then 3 hashtags on the last line.
- tags: 10 to 15 search phrases people would type (song title, lyric video, the mood, the language, genre).
- Use the language of the lyrics for the description text; tags may mix English and that language."""


def draft_metadata(brain, title, credit, lyrics):
    try:
        out = brain._json(META_PROMPT, f"Song title: {title}\nCredit: {credit}\nLyrics:\n{lyrics[:3500]}",
                          max_tokens=1500)
    except Exception:
        out = {}
    t = str(out.get("title") or f"{title} (Lyric Video)")[:100]
    desc = str(out.get("description") or "")
    if lyrics.strip()[:40] not in desc:            # the model may shorten them: always carry the real lyrics
        intro = desc.split("LYRICS")[0].strip()
        desc = (intro + ("" if credit in intro else f"\n\n{credit}") + f"\n\nLYRICS\n{lyrics.strip()}").strip()
    desc = re.sub(r"Lyrics:\s*(Lyrics by)", r"\1", desc)
    tags = [str(x).strip("# ")[:60] for x in out.get("tags", []) if str(x).strip()]
    tags = tags or [title, f"{title} lyrics", "lyric video", "lyrics"]
    while sum(len(x) + 2 for x in tags) > 480:     # YouTube's 500-character tag limit
        tags.pop()
    tags_line = " ".join(h if h.startswith("#") else "#" + h for h in out.get("hashtags", [])[:3])
    if tags_line and tags_line not in desc:
        desc += "\n\n" + tags_line
    return {"title": t, "description": desc[:5000], "tags": tags}


def parse_when(text, now=None):
    """'tomorrow 6pm', 'today at 18:30', 'on 2026-12-05 19:00', '5 dec 7 pm' -> UTC ISO, or None."""
    now = now or datetime.datetime.now()
    low = text.lower()
    day = None
    if "tomorrow" in low:
        day = now.date() + datetime.timedelta(days=1)
    elif "today" in low or "tonight" in low:
        day = now.date()
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})", low)
    if m:
        day = datetime.date(int(m[1]), int(m[2]), int(m[3]))
    months = "jan feb mar apr may jun jul aug sep oct nov dec".split()
    m = re.search(r"\b(\d{1,2})\s*(" + "|".join(months) + r")[a-z]*", low)
    if m:
        mon = months.index(m[2]) + 1
        year = now.year + (1 if (mon, int(m[1])) < (now.month, now.day) else 0)
        day = datetime.date(year, mon, int(m[1]))
    tm = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", low) or re.search(r"\b(\d{1,2}):(\d{2})\b", low)
    if not day and not tm:
        return None
    day = day or now.date()
    hour, minute = 18, 0                            # default: 6 pm, a common premiere time
    if tm:
        hour, minute = int(tm[1]), int(tm[2] or 0)
        if tm.lastindex and tm.lastindex >= 3 and tm[3]:
            hour = hour % 12 + (12 if tm[3] == "pm" else 0)
    local = datetime.datetime.combine(day, datetime.time(hour, minute)).astimezone()
    if local <= datetime.datetime.now().astimezone() + datetime.timedelta(minutes=15):
        return None                                 # YouTube needs a future time
    return local.astimezone(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


channel = Channel()
