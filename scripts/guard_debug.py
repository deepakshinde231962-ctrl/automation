"""Show exactly why the duplicate guard says what it says, against the live channel."""
import json, os, pathlib, sys
sys.path.insert(0, "src"); sys.path.insert(0, "scripts")
import duplicate_guard as dg
import channel_doctor_dupes as doc

ep = json.loads(pathlib.Path(sys.argv[1]).read_text(encoding="utf-8"))
videos = doc.all_uploads(doc.client())
print(f"live public videos: {sum(1 for v in videos if v.get('privacy')=='public')}\n")
print("EPISODE:", ep.get("title")[:70])
print("  content words:", sorted(dg.content_words(ep.get("title",""))))
print("  desc hook    :", dg.hook_key(ep.get("description",""))[:70])
print()
hit = None
for v in videos:
    if v.get("privacy") != "public": continue
    vt = v.get("title","")
    tm = dg.titles_match(ep.get("title",""), vt)
    shared = dg.content_words(ep.get("title","")) & dg.content_words(vt)
    same_desc = bool(dg.hook_key(ep.get("description",""))) and dg.hook_key(ep.get("description","")) == dg.hook_key(v.get("description",""))
    if tm or same_desc:
        hit = v
        print(f"MATCH -> {v['id']} ({v['views']} views)")
        print(f"   title : {vt[:70]}")
        print(f"   shared content words: {sorted(shared)}")
        print(f"   by title={tm}  by description={same_desc}")
        print()
print("VERDICT:", "BLOCKED" if hit else "ALLOWED")
