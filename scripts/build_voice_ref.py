"""Keep the OmniVoice reference clip and its transcript honest.

Voice cloning conditions the model on BOTH a clip and the text spoken in it. A transcript that does not
match the clip is worse than no transcript at all: the model learns a wrong alignment between sound and
writing, and every cloned line inherits it. The shipped reference is 5.5 seconds of audio paired with a
32-word sentence that cannot be spoken that fast, so the pairing has to be rebuilt from a clip whose text
we actually know.

Usage:
  python scripts/build_voice_ref.py            # report only
  python scripts/build_voice_ref.py --write    # rebuild assets/voices/ from the known scene clip
"""
from __future__ import annotations

import argparse
import json
import pathlib
import subprocess
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
VOICES = ROOT / "assets" / "voices"
REF_MP3 = VOICES / "deep_explains_female_ref.mp3"
REF_TEXT = VOICES / "deep_explains_female_ref.txt"
MANIFEST = VOICES / "MANIFEST.json"

# The clip whose transcript we can quote exactly: scene 0 of the 4-percent episode, rendered with the
# same narrator voice that the channel publishes.
KNOWN_CLIP = ROOT / "output" / "2026-12-short-03-4-percent-scam-math" / "_voice01_scenes" / "scene_00.mp3"
KNOWN_EPISODE = ROOT / "episodes" / "2026-12-short-03-4-percent-scam-math" / "episode.json"
KNOWN_SCENE = 0


def _mp3_duration(path: pathlib.Path) -> float:
    """Duration without ffprobe: walk the frame headers. The sandbox has no ffmpeg."""
    data = path.read_bytes()
    rates = {0: 44100, 1: 48000, 2: 32000}
    bitrates = {1: 32, 2: 40, 3: 48, 4: 56, 5: 64, 6: 80, 7: 96, 8: 112, 9: 128,
                10: 160, 11: 192, 12: 224, 13: 256, 14: 320}
    total, i = 0.0, 0
    while i < len(data) - 4:
        if data[i] == 0xFF and (data[i + 1] & 0xE0) == 0xE0:
            layer = (data[i + 1] >> 1) & 3
            bri = (data[i + 2] >> 4) & 15
            sri = (data[i + 2] >> 2) & 3
            if layer == 1 and bri in bitrates and sri in rates:
                sr = rates[sri]
                frame = int(144 * bitrates[bri] * 1000 / sr) + (1 if data[i + 3] & 3 == 3 else 0)
                total += 1152 / sr
                i += max(frame, 1)
                continue
        i += 1
    return total


def ffprobe_duration(path: pathlib.Path) -> float:
    exe = subprocess.run(["which", "ffprobe"], capture_output=True, text=True).stdout.strip()
    if exe:
        out = subprocess.run(
            [exe, "-v", "error", "-show_entries", "format=duration",
             "-of", "default=nw=1:nk=1", str(path)],
            capture_output=True, text=True,
        )
        try:
            return float(out.stdout.strip())
        except (TypeError, ValueError):
            pass
    return _mp3_duration(path) if path.suffix == ".mp3" else 0.0


def known_transcript() -> str:
    ep = json.loads(KNOWN_EPISODE.read_text(encoding="utf-8"))
    return str(ep["scenes"][KNOWN_SCENE]["narration"]).strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true", help="rebuild the reference files")
    args = ap.parse_args()

    print("current reference:")
    if REF_MP3.exists():
        dur = ffprobe_duration(REF_MP3)
        print(f"  {REF_MP3.name}: {dur:.1f}s, {REF_MP3.stat().st_size} bytes")
    else:
        print("  (missing)")

    if not KNOWN_CLIP.exists():
        print(f"\nknown clip not present: {KNOWN_CLIP.relative_to(ROOT)}")
        print("It is a build output, not committed, so this must run where the render exists.")
        return 1

    text = known_transcript()
    words = len(text.split())
    dur = ffprobe_duration(KNOWN_CLIP)
    print(f"\nknown clip: {KNOWN_CLIP.name} {dur:.1f}s, {words} words "
          f"({words / dur:.1f} words/sec)" if dur else f"\nknown clip: {words} words")

    if not args.write:
        print("\n(dry run - pass --write to install it)")
        return 0

    VOICES.mkdir(parents=True, exist_ok=True)
    # Trim to a clean 8-12s window: long enough to carry timbre, short enough to leave room in budgets.
    target = REF_MP3.with_name("deep_explains_female_ref.mp3")
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(KNOWN_CLIP), "-t", "10", "-ac", "1", "-ar", "24000",
         "-c:a", "libmp3lame", "-q:a", "3", str(target)],
        check=True, capture_output=True,
    )
    REF_TEXT.write_text(text + "\n", encoding="utf-8")
    MANIFEST.write_text(json.dumps({
        "ref_audio": target.name,
        "ref_text_file": REF_TEXT.name,
        "source_clip": str(KNOWN_CLIP.relative_to(ROOT)),
        "source_episode": str(KNOWN_EPISODE.relative_to(ROOT)),
        "source_scene": KNOWN_SCENE,
        "note": "Clip and transcript are the same utterance. Do not edit one without the other.",
    }, indent=2) + "\n", encoding="utf-8")
    print(f"\nwrote {target.name} ({ffprobe_duration(target):.1f}s), {REF_TEXT.name}, {MANIFEST.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
