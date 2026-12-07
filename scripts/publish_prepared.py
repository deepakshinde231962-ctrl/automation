"""Upload a render that prepare-tomorrow made yesterday, without needing a committed episode spec.

The episode folder is not part of the prepared release. Prepare writes the spec, renders it, and uploads
only output/<slug>/ as a zip, so publish-prepared used to fail at "episode spec missing" for every
episode the factory invented. Rather than re-architect the release, this rebuilds the minimum spec that
the approve/upload path needs from the render itself plus an optional spec payload inside the zip.
"""
from __future__ import annotations

import json
import pathlib
import sys

SPEC_NAMES = ("episode.json", "episode.spec.json")


def find_spec_payload(out_dir: pathlib.Path) -> dict | None:
    """A spec shipped inside the prepared zip, if prepare-tomorrow recorded one."""
    for name in SPEC_NAMES:
        for candidate in list(out_dir.glob(name)) + list(out_dir.glob(f"**/{name}")):
            try:
                return json.loads(candidate.read_text(encoding="utf-8"))
            except Exception:
                continue
    return None


def spec_from_render(out_dir: pathlib.Path, episode_id: str) -> dict:
    """Build a minimal, honest spec so approve/upload can run.

    Everything here is derived from files that actually exist in the render, which is why this is safe
    to use as a fallback: the title comes from the render's own metadata or the slug, and the video file
    must exist before we claim anything about it.
    """
    mp4 = out_dir / f"{episode_id}.mp4"
    if not mp4.exists():
        candidates = sorted(out_dir.glob("*.mp4"))
        if not candidates:
            raise SystemExit(f"no mp4 in {out_dir} - nothing to publish")
        mp4 = candidates[0]

    meta: dict = {}
    for name in ("episode.json", "metadata.json", "episode.meta.json", "manifest.json"):
        p = out_dir / name
        if p.exists():
            try:
                meta = json.loads(p.read_text(encoding="utf-8"))
                break
            except Exception:
                pass

    parts = episode_id.split("-")
    fmt = "long" if "long" in parts else "short"
    title = str(meta.get("title") or "").strip()
    if not title:
        # "2026-12-short-09-emergency-fund-30days" -> "Emergency Fund 30days"
        words = [w for w in parts if w not in {"2026", "2027", "12", "01", "short", "long"} and not w.isdigit()]
        title = " ".join(words).replace("-", " ").title() or episode_id
    if len(title) > 95:
        title = title[:92].rstrip() + "..."

    return {
        "episode_id": episode_id,
        "format": fmt,
        "title": title,
        "description": str(meta.get("description") or f"{title}\n\n#{fmt} #personalfinance #hindi"),
        "tags": meta.get("tags") or ["personal finance", "hindi", "money"],
        "scenes": meta.get("scenes") or [],
        "video_file": mp4.name,
        "_rebuilt_from_render": True,
    }


def ensure_spec(episode_id: str, out_dir: pathlib.Path, episodes_root: pathlib.Path = pathlib.Path("episodes")) -> pathlib.Path:
    """Return the episode.json path, writing it if the release did not carry one."""
    ep_dir = episodes_root / episode_id
    ep_json = ep_dir / "episode.json"
    if ep_json.exists():
        return ep_json
    payload = find_spec_payload(out_dir)
    spec = payload if payload else spec_from_render(out_dir, episode_id)
    ep_dir.mkdir(parents=True, exist_ok=True)
    ep_json.write_text(json.dumps(spec, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"rebuilt spec for {episode_id} ({'from zip' if payload else 'from the render'})")
    return ep_json


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) < 2:
        print("usage: publish_prepared.py <episode_id> <output_dir>")
        return 2
    path = ensure_spec(args[0], pathlib.Path(args[1]))
    print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
