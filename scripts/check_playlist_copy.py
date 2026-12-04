import json, sys
sys.path.insert(0, 'src')
from deep_explains.youtube_publisher import build_youtube_client
from deep_explains.playlist_manager import load_playlist_catalog

y = build_youtube_client()
catalog = load_playlist_catalog()
res = y.playlists().list(part="snippet,contentDetails", mine=True, maxResults=50).execute()
live = {p["snippet"]["title"].strip().lower(): p for p in res.get("items", [])}
print(f"{'catalog playlist':42s} {'live?':6s} {'live desc':>10s} {'want':>6s}  matches")
for pl in catalog["playlists"]:
    key_title = pl["title"].strip().lower()
    got = live.get(key_title)
    if not got:
        print(f"{pl['key'][:40]:42s} MISSING")
        continue
    ld = got["snippet"].get("description", "")
    print(f"{pl['key'][:40]:42s} {'yes':6s} {len(ld):>10d} {len(pl['description']):>6d}  {ld.strip()[:60] == pl['description'].strip()[:60]}")
