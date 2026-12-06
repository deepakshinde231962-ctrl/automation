#!/usr/bin/env python3
"""Compare key-free image models on a real Deep Explains scene, with Hindi text baked on top.

The point is not "does it make a pretty picture" - it is "can the picture carry Devanagari text and
still look like a finance explainer, for free, inside Actions". Whatever wins here becomes the scene
background generator.
"""
from __future__ import annotations

import json
import os
import pathlib
import sys
import time
import urllib.parse
import urllib.request

OUT = pathlib.Path("/tmp/img_compare")

# Key-free endpoints. Kept as data so adding a model is one line, not a code change.
MODELS = [
    ("flux", "https://image.pollinations.ai/prompt/{p}?width=1280&height=720&model=flux&nologo=true&seed={s}"),
    ("turbo", "https://image.pollinations.ai/prompt/{p}?width=1280&height=720&model=turbo&nologo=true&seed={s}"),
    ("sdxl", "https://image.pollinations.ai/prompt/{p}?width=1280&height=720&model=openai&nologo=true&seed={s}"),
]

# A prompt that matches the channel: Indian middle-class money decision, editorial, no text in image
# (the Hindi copy is drawn by us so it stays accurate).
SCENE_PROMPT = (
    "editorial photograph, Indian middle class family reviewing monthly budget at a kitchen table, "
    "rupee notes and a calculator, warm morning light, shallow depth of field, cinematic, "
    "clean composition with empty space on the left for text, no text, no watermark"
)

HINDI_HEADLINE = ["₹40,000 सैलरी", "₹0 बचत?"]
HINDI_SUB = "5 छिपे Money Traps"


def fetch(url: str, dest: pathlib.Path, timeout: int = 90) -> dict:
    start = time.time()
    req = urllib.request.Request(url, headers={"User-Agent": "deep-explains-video-bot"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
        dest.write_bytes(data)
        return {"ok": True, "bytes": len(data), "sec": round(time.time() - start, 1)}
    except Exception as exc:
        return {"ok": False, "error": str(exc)[:160], "sec": round(time.time() - start, 1)}


def compose(background: pathlib.Path, out: pathlib.Path) -> dict:
    """Bake the Hindi headline on the image with the same fonts the renderer uses."""
    try:
        from PIL import Image, ImageDraw, ImageFilter, ImageFont
    except Exception as exc:
        return {"ok": False, "error": f"pillow: {exc}"}

    root = pathlib.Path(__file__).resolve().parents[1]
    font_bold = root / "assets" / "fonts" / "Hind-Bold.ttf"
    if not font_bold.exists():
        return {"ok": False, "error": "Hind-Bold.ttf missing"}

    img = Image.open(background).convert("RGB")
    w, h = img.size

    # Darken the left third so text always has contrast regardless of the photo.
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    od = ImageDraw.Draw(overlay)
    for x in range(int(w * 0.62)):
        alpha = int(190 * (1 - x / (w * 0.62)))
        od.line([(x, 0), (x, h)], fill=(6, 10, 24, alpha))
    img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    d = ImageDraw.Draw(img)
    f_head = ImageFont.truetype(str(font_bold), int(h * 0.135))
    f_sub = ImageFont.truetype(str(font_bold), int(h * 0.062))

    y = int(h * 0.24)
    for line in HINDI_HEADLINE:
        d.text((int(w * 0.055), y), line, font=f_head, fill=(255, 255, 255))
        y += int(h * 0.165)

    d.text((int(w * 0.058), y + int(h * 0.02)), HINDI_SUB, font=f_sub, fill=(255, 196, 61))

    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, "JPEG", quality=90)
    return {"ok": True, "w": w, "h": h, "kb": round(out.stat().st_size / 1024)}


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    verdict: dict[str, object] = {"results": []}
    prompt = urllib.parse.quote(SCENE_PROMPT)

    for idx, (name, template) in enumerate(MODELS):
        url = template.format(p=prompt, s=1234 + idx)
        raw = OUT / f"{name}_raw.jpg"
        shot = fetch(url, raw)
        row: dict[str, object] = {"model": name, **shot}
        if shot.get("ok"):
            final = OUT / f"{name}.jpg"
            row["compose"] = compose(raw, final)
        verdict["results"].append(row)  # type: ignore[union-attr]
        print(json.dumps(row, ensure_ascii=False), flush=True)

    (OUT / "verdict.json").write_text(json.dumps(verdict, indent=2, ensure_ascii=False), encoding="utf-8")
    ok = [r for r in verdict["results"] if r.get("ok") and (r.get("compose") or {}).get("ok")]  # type: ignore[index]
    print(f"\nusable: {len(ok)}/{len(MODELS)}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
