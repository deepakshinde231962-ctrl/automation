"""Stock photos must actually be reachable by the matcher, not just present on disk."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def test_stock_catalog_rows_have_existing_files():
    from deep_explains import scene_visuals as sv

    images = ROOT / "assets" / "scene_images"
    for fname, _kws in sv.VISUAL_CATALOG:
        assert (images / fname).exists(), f"{fname} is in the catalog but missing on disk"


def test_stock_rows_carry_usable_keywords():
    from deep_explains import scene_visuals as sv

    stock = [(f, k) for f, k in sv.VISUAL_CATALOG if f.startswith("stock_")]
    assert stock, "no stock photos were folded into the catalog"
    for fname, kws in stock:
        assert kws, f"{fname} has no keywords"
        assert any(len(k) > 3 for k in kws), f"{fname} keywords are all too short"


def test_catalog_json_files_match_disk():
    catalog_path = ROOT / "assets" / "scene_images" / "CATALOG.json"
    if not catalog_path.exists():
        return
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    for topic, entry in data.items():
        for fname in entry.get("files") or []:
            assert (ROOT / "assets" / "scene_images" / fname).exists(), f"{topic}: {fname} missing"
