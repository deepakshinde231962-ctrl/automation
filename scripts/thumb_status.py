import sys
sys.path.insert(0, 'src')
from deep_explains.youtube_publisher import build_youtube_client
y = build_youtube_client()
for vid in ("Y1EYFmv_e1w", "JmAEr4BMxxk", "UrU7SPU0SCc"):
    r = y.videos().list(part="snippet,contentDetails,statistics", id=vid).execute()
    it = r["items"][0]
    sn, cd, st = it["snippet"], it["contentDetails"], it.get("statistics", {})
    thumbs = sn.get("thumbnails", {})
    # a custom upload always exposes maxres; auto frames often stop at high
    t = "custom(maxres)" if "maxres" in thumbs else "auto"
    print(f"{vid} | {cd['duration']:>9s} | {st.get('viewCount','0'):>4s}v | thumb={t:14s} | tags={len(sn.get('tags') or [])} | {sn['title'][:44]}")
