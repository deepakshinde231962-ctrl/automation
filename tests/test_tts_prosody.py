"""The voice must change inside a sentence, not once per scene."""
import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from deep_explains.tts_prosody import Delivery, cues_for, scene_delivery  # noqa: E402


def test_question_slows_and_lifts():
    cues = cues_for("आपकी जेब से ₹93 लाख कैसे निकल जाते हैं?")
    assert cues, "a sentence must produce a cue"
    d = cues[0]
    assert d.rate_pct < 0, "a question should slow down"
    assert d.pitch_hz > 0, "a question should lift"
    assert d.pause_after > 0.2, "a question needs a beat after it"
    assert "question" in d.reason


def test_money_figure_is_marked():
    cues = cues_for("₹50 लाख का घर महंगा है।")
    assert "money" in cues[0].reason
    assert cues[0].rate_pct <= 0


def test_contrast_gets_a_pause_not_a_speed_change():
    cues = cues_for("लेकिन असली सच कुछ और है।")
    d = cues[0]
    assert "contrast" in d.reason
    assert d.pause_before >= 0.15


def test_urgency_speeds_up():
    cues = cues_for("सावधान! ये खतरा तुरंत रोको।")
    assert any("urgency" in c.reason for c in cues)
    assert any(c.rate_pct > 0 for c in cues)


def test_last_sentence_of_a_scene_lands_slower():
    cues = cues_for("पहला वाक्य है। दूसरा वाक्य है।", is_scene_end=True)
    assert "scene_end" in cues[-1].reason
    assert cues[-1].rate_pct < 0
    assert cues[-1].pitch_hz < 0


def test_cues_never_stack_into_a_caricature():
    heavy = "सावधान! ₹50 लाख का खतरा तुरंत रोको, लेकिन असल में सच क्या है? इसलिए आज ही शुरू करें।"
    for d in cues_for(heavy, is_scene_end=True):
        assert -14 <= d.rate_pct <= 12
        assert -8 <= d.pitch_hz <= 8
        assert 0.0 <= d.pause_before <= 0.45
        assert 0.0 <= d.pause_after <= 0.55


def test_consecutive_sentences_are_not_all_identical():
    cues = cues_for("₹50 लाख का घर। चलिए देखते हैं? अब समाधान करें।", is_scene_end=True)
    signatures = {(c.rate_pct, c.pitch_hz) for c in cues}
    assert len(signatures) > 1, "flat delivery is exactly the bug"


def test_scene_delivery_shifts_alert_scenes_lower():
    plain = scene_delivery("ये एक वाक्य है।", "comparison_cards")
    alert = scene_delivery("ये एक वाक्य है।", "stamp_alert")
    assert alert[0].pitch_hz < plain[0].pitch_hz


def test_empty_text_is_safe():
    assert cues_for("") == []
    assert scene_delivery("   ") == []
