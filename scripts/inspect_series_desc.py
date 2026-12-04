import sys
sys.path.insert(0, 'src')
from deep_explains.youtube_publisher import build_youtube_client
y = build_youtube_client()
for vid in ("vdBrksBG6Hw", "vYvmF57Yu9A"):
    r = y.videos().list(part="snippet", id=vid).execute()
    sn = r["items"][0]["snippet"]
    d = sn.get("description", "")
    print(f"=== {vid} | {sn['title']}")
    for i, ln in enumerate(d.split("\n")[:8]):
        print(f"  {i}: {ln[:100]}")
    print()
