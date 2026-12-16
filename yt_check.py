"""One-off: confirm the transcript reader works for a video (prints the first lines)."""
import sys
from youtube_transcript_api import YouTubeTranscriptApi
vid = sys.argv[1] if len(sys.argv) > 1 else "5UgPJhyJmlM"
api = YouTubeTranscriptApi()
try:
    tl = api.list(vid)
    print("languages:", [f"{t.language_code}{' (auto)' if t.is_generated else ''}" for t in tl])
    t = next(iter(tl)).fetch()
    items = list(t)
    print("lines:", len(items))
    for s in items[:5]:
        print(f"  [{s.start:.0f}s] {s.text}")
except Exception as e:
    print("TRANSCRIPT ERROR:", type(e).__name__, str(e)[:400])
