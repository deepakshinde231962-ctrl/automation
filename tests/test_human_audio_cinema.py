"""Unit & FFmpeg integration tests for Human Natural Male Voice + Cinematic Audio/Visual Engine."""

from __future__ import annotations

import json
import math
import struct
import subprocess
import tempfile
import unittest
import wave
from pathlib import Path

from deep_explains.audio_design import SAMPLE_RATE, generate_music_and_sfx_stems
from deep_explains.svg_video_renderer import (
    HUMAN_VOCAL_MASTER_FILTER,
    apply_scene_timing_json,
    find_ffmpeg_binary,
    render_broadcast_mp4,
    render_frame_svg,
)
from deep_explains.tts_provider import (
    DEFAULT_GOOGLE_CHIRP3_VOICE,
    DEFAULT_MALE_EDGE_VOICE,
    SCENE_PROSODY,
    synthesize_narration,
)

ROOT = Path(__file__).resolve().parents[1]


def _make_sample_episode() -> dict:
    return {
        "episode_id": "test-human-cinema",
        "format": "short",
        "title": "क्रेडिट कार्ड Trap टेस्ट",
        "scenes": [
            {
                "id": "hook",
                "start": 0.0,
                "end": 1.6,
                "layout": "shock_hero",
                "accent": "danger",
                "badge": "SHOCK MATH",
                "headline": "₹60,000 बिल का सच",
                "subtext": "सिर्फ 5% देने पर क्या होता है?",
                "counter_from": 60000,
                "counter_to": 59100,
                "narration": "अगर आप क्रेडिट कार्ड का मिनिमम बिल भरते हैं तो सच जानिए।",
            },
            {
                "id": "trap",
                "start": 1.6,
                "end": 3.2,
                "layout": "stamp_alert",
                "accent": "danger",
                "badge": "TRAP ALERT",
                "headline": "42% सालाना ब्याज",
                "stamp": "DEBT TRAP",
                "subtext": "ब्याज पहले दिन से जुड़ता है।",
                "narration": "42 प्रतिशत ब्याज आपके पूरे बिल पर पहले दिन से जुड़ता है।",
            },
        ],
    }


def _write_test_voice_wav(path: Path, duration_sec: float = 3.2) -> Path:
    """Create a synthetic voice-like formant WAV so we can test the real FFmpeg mastering chain."""
    n = int(duration_sec * SAMPLE_RATE)
    buf = bytearray(n * 2)
    for i in range(n):
        t = i / SAMPLE_RATE
        # Simulate speech bursts with breath pauses so sidechaincompress actively triggers
        speaking = 1.0 if (0.15 < t < 1.35 or 1.75 < t < 2.95) else 0.0
        sig = (
            0.30 * math.sin(2 * math.pi * 145.0 * t)
            + 0.18 * math.sin(2 * math.pi * 430.0 * t)
            + 0.10 * math.sin(2 * math.pi * 2400.0 * t)
        ) * speaking
        struct.pack_into("<h", buf, i * 2, max(-32767, min(32767, int(sig * 32767))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(buf))
    return path


class TestHumanAudioAndCinema(unittest.TestCase):
    def test_default_voices_are_natural_male_not_female(self) -> None:
        self.assertEqual(DEFAULT_MALE_EDGE_VOICE, "hi-IN-MadhurNeural")
        self.assertNotIn("Swara", DEFAULT_MALE_EDGE_VOICE)
        self.assertEqual(DEFAULT_GOOGLE_CHIRP3_VOICE, "hi-IN-Chirp3-HD-Orus")
        for layout in ("shock_hero", "split_bars", "stamp_alert", "comparison_cards", "checklist_cta"):
            self.assertIn(layout, SCENE_PROSODY)

    def test_dry_run_tts_uses_male_default_voice(self) -> None:
        ep = _make_sample_episode()
        with tempfile.TemporaryDirectory() as tmp:
            res = synthesize_narration(ep, Path(tmp), provider="dry-run")
            self.assertEqual(res.status, "dry_run")
            self.assertEqual(res.voice, "hi-IN-MadhurNeural")
            self.assertTrue(Path(res.normalized_text_path).exists())

    def test_exact_scene_timing_json_sync(self) -> None:
        ep = _make_sample_episode()
        with tempfile.TemporaryDirectory() as tmp:
            t_path = Path(tmp) / "scene_timing.json"
            t_path.write_text(
                json.dumps(
                    {
                        "total_duration": 5.45,
                        "scenes": [
                            {"id": "hook", "start": 0.0, "end": 2.65},
                            {"id": "trap", "start": 2.65, "end": 5.45},
                        ],
                    }
                ),
                encoding="utf-8",
            )
            res = apply_scene_timing_json(ep["scenes"], t_path)
            self.assertIsNotNone(res)
            timed, total = res  # type: ignore[misc]
            self.assertAlmostEqual(total, 5.45)
            self.assertAlmostEqual(timed[0]["end"], 2.65)
            self.assertAlmostEqual(timed[1]["start"], 2.65)
            self.assertAlmostEqual(timed[1]["end"], 5.45)

    def test_music_and_sfx_stems_generated_at_48khz(self) -> None:
        ep = _make_sample_episode()
        with tempfile.TemporaryDirectory() as tmp:
            m_wav = Path(tmp) / "music.wav"
            s_wav = Path(tmp) / "sfx.wav"
            generate_music_and_sfx_stems(ep, m_wav, s_wav, total_duration=3.2)
            self.assertTrue(m_wav.exists() and m_wav.stat().st_size > 10000)
            self.assertTrue(s_wav.exists() and s_wav.stat().st_size > 10000)
            with wave.open(str(m_wav), "rb") as wf:
                self.assertEqual(wf.getframerate(), 48000)

    def test_cinematic_svg_features_vignette_karaoke_highlighter(self) -> None:
        ep = _make_sample_episode()
        svg = render_frame_svg(ep, ep["scenes"], t=0.85, total_duration=3.2, width=1080, height=1920)
        self.assertIn('id="vignette"', svg)
        self.assertIn('<tspan fill="#F5B700">', svg)
        self.assertIn('fill-opacity="0.16"', svg)  # highlighter marker swipe

    def test_human_vocal_master_and_sidechain_ducking_ffmpeg_live(self) -> None:
        ffmpeg_bin = find_ffmpeg_binary()
        if not ffmpeg_bin:
            self.skipTest("FFmpeg not available in test environment")
        ep = _make_sample_episode()
        with tempfile.TemporaryDirectory() as tmp:
            tmp_p = Path(tmp)
            vox = _write_test_voice_wav(tmp_p / "voiceover.wav", duration_sec=3.2)
            m_wav = tmp_p / "music.wav"
            s_wav = tmp_p / "sfx.wav"
            out_wav = tmp_p / "mastered.wav"
            generate_music_and_sfx_stems(ep, m_wav, s_wav, total_duration=3.2)

            fc = (
                f"[0:a]{HUMAN_VOCAL_MASTER_FILTER},"
                "aformat=sample_rates=48000:channel_layouts=stereo,asplit=2[vox_mix][vox_sc];"
                "[1:a]aformat=sample_rates=48000:channel_layouts=stereo,"
                "equalizer=f=2400:t=q:w=1.4:g=-4.5,volume=0.82[mus_eq];"
                "[mus_eq][vox_sc]sidechaincompress=threshold=0.025:ratio=4.0:attack=25:release=320:makeup=1[mus_duck];"
                "[2:a]aformat=sample_rates=48000:channel_layouts=stereo,volume=0.72[sfx];"
                "[vox_mix][mus_duck][sfx]amix=inputs=3:duration=longest:dropout_transition=2:normalize=0,"
                "alimiter=limit=0.95,loudnorm=I=-14:TP=-1.5:LRA=7[aout]"
            )
            proc = subprocess.run(
                [
                    ffmpeg_bin,
                    "-y",
                    "-i",
                    str(vox),
                    "-i",
                    str(m_wav),
                    "-i",
                    str(s_wav),
                    "-filter_complex",
                    fc,
                    "-map",
                    "[aout]",
                    str(out_wav),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, msg=f"FFmpeg mastering failed:\n{proc.stderr[-1000:]}")
            self.assertTrue(out_wav.exists() and out_wav.stat().st_size > 20000)

    def test_bootstrap_script_includes_all_five_user_repos(self) -> None:
        script = (ROOT / "scripts" / "bootstrap_ecosystem.sh").read_text(encoding="utf-8")
        for repo in (
            "OpenMontageInc/OpenMontage",
            "k2-fsa/OmniVoice",
            "debpalash/voicestudio",
            "Moh4696/cinematic-skill",
            "latent-spaces/brag",
        ):
            self.assertIn(repo, script)


if __name__ == "__main__":
    unittest.main()
