import json, pathlib, sys
sys.path.insert(0, 'src')
from deep_explains.youtube_publisher import build_youtube_client
from deep_explains.playlist_manager import load_playlist_catalog

y = build_youtube_client()
catalog = load_playlist_catalog()
res = y.playlists().list(part="snippet", mine=True, maxResults=50).execute()
live = {p["snippet"]["title"].strip().lower(): p for p in res.get("items", [])}
lines = ["| playlist | live chars | wanted | live copy in place |", "|---|---|---|---|"]
ok = 0
for pl in catalog["playlists"]:
    got = live.get(pl["title"].strip().lower())
    if not got:
        lines.append(f"| {pl['key']} | MISSING | {len(pl['description'])} | ❌ |")
        continue
    ld = got["snippet"].get("description", "").strip()
    match = ld[:120] == pl["description"].strip()[:120]
    ok += 1 if match else 0
    lines.append(f"| {pl['key']} | {len(ld)} | {len(pl['description'])} | {'✅' if match else '❌'} |")
lines.append(f"\n**{ok}/{len(catalog['playlists'])} playlists carry the new keyword-rich copy.**")
pathlib.Path("/tmp/pl_report.md").write_text("\n".join(lines), encoding="utf-8")
print("\n".join(lines))
