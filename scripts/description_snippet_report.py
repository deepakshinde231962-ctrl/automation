import sys
sys.path.insert(0, 'src')
from deep_explains.youtube_publisher import build_youtube_client

y = build_youtube_client()
ch = y.channels().list(part="contentDetails", mine=True).execute()["items"][0]
pl = ch["contentDetails"]["relatedPlaylists"]["uploads"]
vids, tok = [], None
while True:
    r = y.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50,
                               pageToken=tok).execute()
    vids += [i["contentDetails"]["videoId"] for i in r.get("items", [])]
    tok = r.get("nextPageToken")
    if not tok:
        break
rows = []
for i in range(0, len(vids), 50):
    r = y.videos().list(part="snippet", id=",".join(vids[i:i+50])).execute()
    for v in r.get("items", []):
        sn = v["snippet"]
        first = (sn.get("description") or "").split("\n")[0][:95]
        rows.append((v["id"], first))
print(f"{'video':13s} first line of description (search snippet)")
print("-" * 118)
for vid, first in rows:
    print(f"{vid:13s} {first}")
good = sum(1 for _, f in rows if "गणित" in f or "Personal Finance" in f)
print(f"\n{good}/{len(rows)} videos open with the new keyword snippet")
