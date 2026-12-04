import sys
sys.path.insert(0, 'src')
from deep_explains.youtube_publisher import build_youtube_client
y = build_youtube_client()
VID = "Y1EYFmv_e1w"
r = y.videos().list(part="snippet,contentDetails,statistics,status", id=VID).execute()
v = r["items"][0]
sn, cd, st, stat = v["snippet"], v["contentDetails"], v["status"], v.get("statistics", {})
desc = sn.get("description", "")
print(f"TITLE   : {sn['title']}  ({len(sn['title'])} ch)")
print(f"LIVE    : {st['privacyStatus']}  |  duration {cd['duration']}")
print(f"DETAILS : cat={sn.get('categoryId')} lang={sn.get('defaultLanguage')} audio={sn.get('defaultAudioLanguage')} kids={st.get('madeForKids')}")
print(f"TAGS    : {len(sn.get('tags', []))}  -> {sn.get('tags', [])[:6]}")
print(f"STATS   : {stat.get('viewCount',0)} views, {stat.get('likeCount',0)} likes, {stat.get('commentCount',0)} comments")
print(f"THUMB   : {'custom' if sn.get('thumbnails',{}).get('maxres') else 'default'}")
print()
print("SNIPPET (line 1):")
print("  " + desc.split("\n")[0][:170])
links = sum(1 for ln in desc.split("\n") if "youtube.com/watch" in ln or "playlist?list=" in ln)
print(f"\nLINKS IN DESC  : {links}")
print(f"CHAPTERS       : {sum(1 for ln in desc.split(chr(10)) if ln[:1].isdigit() and ' - ' in ln)}")
print(f"DESC CHARS     : {len(desc)}")
print(f"\nLAST LINE      : {desc.strip().split(chr(10))[-1][:120]}")
