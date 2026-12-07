"""A prepared render must be publishable even when the zip carries no episode spec."""
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import publish_prepared as pp  # noqa: E402


def _fake_render(tmp: pathlib.Path, eid: str) -> pathlib.Path:
    out = tmp / "output" / eid
    out.mkdir(parents=True)
    (out / f"{eid}.mp4").write_bytes(b"\x00" * 2048)
    return out


def test_spec_rebuilt_when_zip_has_none(tmp_path):
    eid = "2026-12-short-09-emergency-fund-30days"
    out = _fake_render(tmp_path, eid)
    ep_json = pp.ensure_spec(eid, out, episodes_root=tmp_path / "episodes")
    spec = json.loads(ep_json.read_text(encoding="utf-8"))
    assert spec["episode_id"] == eid
    assert spec["format"] == "short"
    assert spec["video_file"] == f"{eid}.mp4"
    assert spec["_rebuilt_from_render"] is True
    assert len(spec["title"]) <= 95
    assert "Emergency" in spec["title"]


def test_long_format_is_detected(tmp_path):
    eid = "2026-12-long-07-1-crore-roadmap-middle-class"
    out = _fake_render(tmp_path, eid)
    spec = json.loads(pp.ensure_spec(eid, out, episodes_root=tmp_path / "episodes").read_text())
    assert spec["format"] == "long"


def test_spec_inside_the_zip_wins(tmp_path):
    eid = "2026-12-short-05-upi-micro-leak"
    out = _fake_render(tmp_path, eid)
    (out / "episode.json").write_text(json.dumps({"episode_id": eid, "title": "Asli Title", "format": "short"}))
    spec = json.loads(pp.ensure_spec(eid, out, episodes_root=tmp_path / "episodes").read_text())
    assert spec["title"] == "Asli Title"
    assert "_rebuilt_from_render" not in spec


def test_existing_spec_is_left_alone(tmp_path):
    eid = "2026-12-short-02-emi-vs-rent-shock"
    out = _fake_render(tmp_path, eid)
    epdir = tmp_path / "episodes" / eid
    epdir.mkdir(parents=True)
    (epdir / "episode.json").write_text(json.dumps({"episode_id": eid, "title": "Original"}))
    spec = json.loads(pp.ensure_spec(eid, out, episodes_root=tmp_path / "episodes").read_text())
    assert spec["title"] == "Original"


def test_no_video_means_no_publish(tmp_path):
    eid = "2026-12-short-01-nothing"
    out = tmp_path / "output" / eid
    out.mkdir(parents=True)
    try:
        pp.ensure_spec(eid, out, episodes_root=tmp_path / "episodes")
    except SystemExit as exc:
        assert "nothing to publish" in str(exc)
    else:
        raise AssertionError("missing mp4 must stop the publish")
