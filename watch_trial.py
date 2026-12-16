"""One-off check of watch.py on a real video: frames seen + speech heard (no captions used)."""
import sys, time
import watch
url = sys.argv[1] if len(sys.argv) > 1 else "https://www.youtube.com/watch?v=5UgPJhyJmlM"
t0 = time.time()
w = watch.watch(url, need_speech=True, progress=lambda m: print(f"  [{time.time() - t0:5.1f}s] {m}", flush=True))
print("title:", w["title"], "| channel:", w["channel"], "| duration:", w["duration"])
print("SEEN:")
for t, x in w["frames"]:
    print(f"  [{t:6.1f}s] {x}")
print("HEARD (", w["language"], "):")
for t, x in w["speech"][:15]:
    print(f"  [{t:6.1f}s] {x}")
print("notes:", w["notes"])
print(f"TOTAL {time.time() - t0:.0f}s")
