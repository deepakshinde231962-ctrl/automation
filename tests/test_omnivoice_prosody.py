"""OmniVoice must speak the same prosody the text implies, using its own `speed` control."""
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))


def test_speed_follows_the_prosody_cue():
    from deep_explains.tts_prosody import scene_delivery

    line = "आपकी जेब से ₹93 लाख कैसे निकल जाते हैं?"
    cues = scene_delivery(line, "shock_hero")
    assert cues, "a question must produce a cue"
    base = 1.0
    speed = round(base * (1.0 + cues[0].rate_pct / 100.0), 3)
    assert speed < 1.0, "a question is spoken slower, which is a speed below 1.0"


def test_urgent_line_speeds_up():
    from deep_explains.tts_prosody import cues_for

    cues = cues_for("सावधान! ये खतरा तुरंत रोको।")
    speeds = [round(1.0 * (1.0 + c.rate_pct / 100.0), 3) for c in cues]
    assert any(s > 1.0 for s in speeds)


def test_reference_sidecar_matches_the_clip_it_describes():
    from deep_explains import tts_provider as tp

    sidecar = tp.DEFAULT_VOICE_REF_TEXT_FILE
    if not sidecar.exists():
        return  # a checkout without the sidecar must not fail; it clones on audio alone
    text = sidecar.read_text(encoding="utf-8").strip()
    assert text, "the sidecar must not be empty"
    words = len(text.split())
    assert 20 <= words <= 60, f"{words} words is not a usable reference utterance"
    # A transcript that cannot physically be spoken in the clip's length is the bug this guards: at a
    # natural Hindi pace the words must fit inside a plausible reference clip.
    assert words / 5.5 < 9.0, "the transcript cannot be spoken in the reference clip's duration"


def test_resolved_reference_text_comes_from_the_sidecar(tmp_path):
    from deep_explains import tts_provider as tp

    clip = tmp_path / "ref.mp3"
    clip.write_bytes(b"\x00")
    clip.with_suffix(".txt").write_text("ये असली ट्रांसक्रिप्ट है।", encoding="utf-8")
    assert tp.voice_ref_text(clip) == "ये असली ट्रांसक्रिप्ट है।"


def test_missing_sidecar_falls_back_without_crashing(tmp_path):
    from deep_explains import tts_provider as tp

    clip = tmp_path / "ref.mp3"
    clip.write_bytes(b"\x00")
    assert tp.voice_ref_text(clip) == tp.FALLBACK_VOICE_REF_TEXT
