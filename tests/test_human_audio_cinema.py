"""Unit & FFmpeg integration tests for Natural Female Hindi Voice, Audio-Matched Scene Images & Channel Cleanup."""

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
from deep_explains.channel_optimizer import (
    DEFAULT_CHANNEL_DESCRIPTION,
    DEFAULT_CHANNEL_KEYWORDS,
    _clean_and_sharpen_title,
    _extract_youtube_links,
    build_connected_series_description,
    detect_video_niche,
    diagnose_video_low_views,
    parse_iso8601_duration_seconds,
    rescale_chapters_to_duration,
)
from deep_explains.daily_factory import build_episode_from_topic_spec
from deep_explains.scene_visuals import (
    SCENE_IMAGES_DIR,
    VISUAL_CATALOG,
    select_scene_image_paths,
    select_thumbnail_image_path,
)
from deep_explains.storyboard_engine import generate_thumbnail_svg
from deep_explains.svg_video_renderer import (
    HUMAN_VOCAL_MASTER_FILTER,
    apply_scene_timing_json,
    find_ffmpeg_binary,
    render_frame_svg,
)
from deep_explains.tts_provider import (
    DEFAULT_FEMALE_EDGE_VOICE,
    DEFAULT_GOOGLE_CHIRP3_VOICE,
    SCENE_PROSODY,
    synthesize_narration,
)
from deep_explains.youtube_publisher import cleanup_channel_videos

ROOT = Path(__file__).resolve().parents[1]


def _make_sample_episode() -> dict:
    return {
        "episode_id": "test-human-cinema",
        "format": "short",
        "title": "क्रेडिट कार्ड Trap टेस्ट",
        "thumbnail": {
            "badge": "CREDIT CARD TRAP",
            "headline": "₹3,000 भरे",
            "subheadline": "कर्ज़ सिर्फ़ ₹900 घटा?!",
            "metric_left": {"label": "INTEREST", "value": "₹2,100", "tone": "danger"},
            "metric_right": {"label": "PRINCIPAL", "value": "₹900", "tone": "safe"},
        },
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
                "badge": "RBI RULE ALERT",
                "headline": "42% सालाना ब्याज",
                "stamp": "DEBT TRAP",
                "subtext": "RBI नियम के अनुसार ब्याज पहले दिन से जुड़ता है।",
                "narration": "आरबीआई नियम के अनुसार ब्याज पहले दिन से जुड़ता है।",
            },
        ],
    }


def _write_test_voice_wav(path: Path, duration_sec: float = 3.2) -> Path:
    """Create a synthetic voice-like formant WAV so we can test the real FFmpeg mastering chain."""
    n = int(duration_sec * SAMPLE_RATE)
    buf = bytearray(n * 2)
    for i in range(n):
        t = i / SAMPLE_RATE
        speaking = 1.0 if (0.15 < t < 1.35 or 1.75 < t < 2.95) else 0.0
        sig = (
            0.28 * math.sin(2 * math.pi * 220.0 * t)
            + 0.16 * math.sin(2 * math.pi * 560.0 * t)
            + 0.10 * math.sin(2 * math.pi * 2800.0 * t)
        ) * speaking
        struct.pack_into("<h", buf, i * 2, max(-32767, min(32767, int(sig * 32767))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(SAMPLE_RATE)
        wf.writeframes(bytes(buf))
    return path


class _FakeYouTubeCleanupClient:
    def __init__(self, items: list[dict]) -> None:
        self._items = items
        self.deleted_ids: list[str] = []

    def channels(self):
        return self

    def playlistItems(self):
        return self

    def videos(self):
        return self

    def list(self, **kwargs):
        self._last_list = kwargs
        return self

    def delete(self, id: str):
        self._del_id = id
        return self

    def execute(self):
        if hasattr(self, "_del_id"):
            vid = self._del_id
            delattr(self, "_del_id")
            self.deleted_ids.append(vid)
            return {}
        if self._last_list.get("mine"):
            return {"items": [{"contentDetails": {"relatedPlaylists": {"uploads": "UU_FAKE"}}}]}
        return {"items": self._items}


class TestHumanAudioAndCinema(unittest.TestCase):
    def test_default_voices_are_natural_female_hindi(self) -> None:
        self.assertEqual(DEFAULT_FEMALE_EDGE_VOICE, "hi-IN-SwaraNeural")
        self.assertEqual(DEFAULT_GOOGLE_CHIRP3_VOICE, "hi-IN-Chirp3-HD-Aoede")
        for layout in ("shock_hero", "split_bars", "stamp_alert", "comparison_cards", "checklist_cta"):
            self.assertIn(layout, SCENE_PROSODY)

    def test_dry_run_tts_uses_female_default_voice(self) -> None:
        ep = _make_sample_episode()
        with tempfile.TemporaryDirectory() as tmp:
            res = synthesize_narration(ep, Path(tmp), provider="dry-run")
            self.assertEqual(res.status, "dry_run")
            self.assertEqual(res.voice, "hi-IN-SwaraNeural")
            self.assertTrue(Path(res.normalized_text_path).exists())

    def test_scene_images_exist_and_cover_all_episodes(self) -> None:
        # The catalog started as ten hand-picked photos and fetched stock photos are folded in at
        # import time, so assert the floor that matters (every curated photo is still there and the
        # pool only grows) instead of an exact count that would block the catalog from growing.
        self.assertGreaterEqual(len(VISUAL_CATALOG), 10)
        curated_names = {row[0] for row in VISUAL_CATALOG}
        for required in (
            "credit_card_debt.jpg", "emi_home_rent.jpg", "indian_rupee_cash.jpg",
            "insurance_hospital.jpg", "middle_class_family.jpg", "money_psychology_books.jpg",
            "salary_paycheck.jpg", "scam_red_alert.jpg", "tax_govt_rbi.jpg",
        ):
            self.assertIn(required, curated_names, msg=f"curated visual lost: {required}")
        for fname, _ in VISUAL_CATALOG:
            p = SCENE_IMAGES_DIR / fname
            self.assertTrue(p.exists() and p.stat().st_size > 20_000, msg=f"Missing visual: {p}")

        # Verify all 5 Week-1 episodes
        for ep_json in sorted((ROOT / "episodes").glob("*/episode.json")):
            ep = json.loads(ep_json.read_text(encoding="utf-8"))
            imgs = select_scene_image_paths(ep, ep["scenes"])
            self.assertEqual(len(imgs), len(ep["scenes"]))
            self.assertTrue(all(p.exists() for p in imgs))
            # Zero repeating images across any Short/Long episode with <= 10 scenes
            if len(ep["scenes"]) <= len(VISUAL_CATALOG):
                self.assertEqual(len({p.name for p in imgs}), len(imgs))
            th = select_thumbnail_image_path(ep)
            self.assertIsNotNone(th)
            self.assertTrue(th.exists())  # type: ignore[union-attr]

        # Verify all 68 daily topic bank episodes
        bank = json.loads((ROOT / "episodes" / "daily-topic-bank.json").read_text(encoding="utf-8"))
        for spec in bank["topics"]:
            ep = build_episode_from_topic_spec(spec)
            imgs = select_scene_image_paths(ep, ep["scenes"])
            self.assertEqual(len(imgs), len(ep["scenes"]))
            self.assertTrue(all(p.exists() for p in imgs))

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

    def test_cinematic_svg_and_thumbnail_embed_real_editorial_photos(self) -> None:
        ep = _make_sample_episode()
        svg = render_frame_svg(ep, ep["scenes"], t=0.85, total_duration=3.2, width=1080, height=1920)
        self.assertIn('id="vignette"', svg)
        self.assertIn('<tspan fill="#F5B700">', svg)
        self.assertIn('fill-opacity="0.16"', svg)
        self.assertIn('href="data:image/jpeg;base64,', svg)

        thumb_svg = generate_thumbnail_svg(ep)
        self.assertIn('href="data:image/jpeg;base64,', thumb_svg)

    def test_channel_cleanup_removes_hanuman_chalisa_and_old_ids_only(self) -> None:
        fake_yt = _FakeYouTubeCleanupClient(
            items=[
                {
                    "contentDetails": {"videoId": "HANUMAN123"},
                    "snippet": {"title": "Shri Hanuman Chalisa Full Lyrics | श्री हनुमान चालीसा", "description": ""},
                    "status": {"privacyStatus": "public"},
                },
                {
                    "contentDetails": {"videoId": "0FcskBCT1Oc"},
                    "snippet": {"title": "Credit Card Trap Old", "description": ""},
                    "status": {"privacyStatus": "public"},
                },
                {
                    "contentDetails": {"videoId": "KEEP_FIN99"},
                    "snippet": {"title": "SIP vs FD Wealth Math Hindi", "description": "finance"},
                    "status": {"privacyStatus": "public"},
                },
            ]
        )
        res = cleanup_channel_videos(
            youtube=fake_yt,
            delete_ids=["0FcskBCT1Oc"],
            remove_keywords=["hanuman", "chalisa", "हनुमान"],
            execute=True,
        )
        self.assertEqual(set(fake_yt.deleted_ids), {"HANUMAN123", "0FcskBCT1Oc"})
        self.assertNotIn("KEEP_FIN99", fake_yt.deleted_ids)
        self.assertEqual(len(res["deleted"]), 2)

    def test_old_video_views_diagnosis_and_title_sharpening(self) -> None:
        self.assertEqual(parse_iso8601_duration_seconds("PT48S"), 48)
        self.assertEqual(parse_iso8601_duration_seconds("PT2M15S"), 135)
        self.assertEqual(detect_video_niche("Ep 4: Credit Card Loan Trap", "", []), "finance")
        self.assertEqual(detect_video_niche("Bermuda Triangle Mystery Hindi", "", []), "explainer")
        new_t = _clean_and_sharpen_title("Ep 4: Credit Card Trap", "finance", is_short=True)
        self.assertFalse(new_t.lower().startswith("ep 4"))
        self.assertIn("#Shorts", new_t)
        diag = diagnose_video_low_views(
            {
                "title": "Ep 4: Short",
                "description": "watch",
                "tags": [],
                "duration_seconds": 45,
                "category_id": "22",
                "default_language": "",
                "default_audio_language": "",
                "views": 12,
                "niche": "finance",
            }
        )
        self.assertGreaterEqual(len(diag), 5)
        self.assertLessEqual(len(DEFAULT_CHANNEL_DESCRIPTION), 990)
        self.assertLessEqual(len(DEFAULT_CHANNEL_KEYWORDS), 480)
        # Live master chain (old 3-4 min parts were deleted & merged on 2026-12-02)
        desc_babylon, targets = build_connected_series_description(
            video_id="vYvmF57Yu9A",
            title="Richest Man in Babylon Hindi: 4,000 साल पुराने 7 नियम, आज के भारत में!",
            existing_description="",
            series_playlists={"babylon-master": "https://www.youtube.com/playlist?list=PLTESTBABYLON"},
        )
        self.assertNotIn("e2WVjDukvAo", desc_babylon)  # deleted part must never be linked
        self.assertIn("https://www.youtube.com/watch?v=vYvmF57Yu9A", desc_babylon)
        self.assertGreaterEqual(len(_extract_youtube_links(desc_babylon)), 3)
        self.assertGreaterEqual(len(targets), 1)
        rescaled = rescale_chapters_to_duration("00:00 Intro\n05:00 Trap 1\n10:30 End", 290)
        self.assertIn("00:00 Intro", rescaled)
        self.assertNotIn("10:30", rescaled)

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
