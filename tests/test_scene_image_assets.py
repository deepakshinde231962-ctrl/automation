"""Stock scene images must be the format their filename claims.

Audit (2026-12-26) found `stock_sip_00.jpg` and `stock_tax_01.jpg` were actually SVG
text, and four more `.jpg` files were WebP/PNG bytes — PIL could not open the SVGs at
all, so those scenes silently lost their imagery. Every `.jpg` in the catalog dir must
start with the JPEG magic bytes and open in PIL; every catalogued file must exist.
"""
import json
import pathlib
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]
IMG_DIR = ROOT / "assets" / "scene_images"


class TestSceneImageAssets(unittest.TestCase):
    def test_every_jpg_is_a_real_jpeg(self) -> None:
        jpgs = sorted(IMG_DIR.glob("*.jpg"))
        self.assertGreater(len(jpgs), 10)
        offenders = []
        for path in jpgs:
            with path.open("rb") as fh:
                magic = fh.read(2)
            if magic != b"\xff\xd8":
                offenders.append(path.name)
        self.assertEqual(offenders, [], f"non-JPEG bytes in .jpg files: {offenders}")

    def test_every_jpg_opens_in_pillow(self) -> None:
        try:
            from PIL import Image
        except ImportError:
            self.skipTest("Pillow not installed")
        offenders = []
        for path in sorted(IMG_DIR.glob("*.jpg")):
            try:
                with Image.open(path) as im:
                    im.verify()
            except Exception as exc:  # noqa: BLE001 - report every offender at once
                offenders.append(f"{path.name}: {type(exc).__name__}")
        self.assertEqual(offenders, [], f"unopenable stock images: {offenders}")

    def test_catalog_references_exist(self) -> None:
        catalog = IMG_DIR / "CATALOG.json"
        if not catalog.exists():
            self.skipTest("no CATALOG.json")
        data = json.loads(catalog.read_text(encoding="utf-8"))
        names = data if isinstance(data, list) else data.get("images", data)
        missing = []
        def _names(obj):
            if isinstance(obj, str):
                yield obj
            elif isinstance(obj, dict):
                for value in obj.values():
                    yield from _names(value)
            elif isinstance(obj, list):
                for value in obj:
                    yield from _names(value)
        for name in _names(names):
            if name.endswith((".jpg", ".jpeg", ".png")) and not (IMG_DIR / name).exists():
                missing.append(name)
        self.assertEqual(missing, [], f"catalogued images missing on disk: {missing}")


if __name__ == "__main__":
    unittest.main()
