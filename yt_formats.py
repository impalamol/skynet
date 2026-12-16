"""One-off: which formats YouTube gives this PC, per player client."""
import shutil, yt_dlp
print("deno:", shutil.which("deno"), "| node:", shutil.which("node"), "| ffmpeg:", shutil.which("ffmpeg"))
url = "https://www.youtube.com/watch?v=5UgPJhyJmlM"
for clients in (None, ["android_vr"], ["tv"], ["web_safari"], ["ios"], ["mweb"]):
    opts = {"quiet": True, "no_warnings": True, "skip_download": True, "ignore_no_formats_error": True}
    if clients:
        opts["extractor_args"] = {"youtube": {"player_client": clients}}
    try:
        with yt_dlp.YoutubeDL(opts) as y:
            info = y.extract_info(url, download=False)
        fs = info.get("formats") or []
        both = [f for f in fs if f.get("vcodec") not in (None, "none") and f.get("acodec") not in (None, "none")]
        vid = [f for f in fs if f.get("vcodec") not in (None, "none") and f.get("acodec") in (None, "none")]
        aud = [f for f in fs if f.get("acodec") not in (None, "none") and f.get("vcodec") in (None, "none")]
        print(f"{clients}: {len(fs)} formats | both {[(f['format_id'], f.get('height'), f.get('protocol')) for f in both][:4]}"
              f" | video {[(f['format_id'], f.get('height'), f.get('protocol')) for f in vid][:5]} | audio {[f['format_id'] for f in aud][:4]}")
    except Exception as e:
        print(f"{clients}: ERROR {type(e).__name__} {str(e)[:160]}")
