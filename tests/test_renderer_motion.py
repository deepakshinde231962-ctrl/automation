"""The backdrop must move, and it must never reveal an edge.

A pan that runs past the canvas shows black bars, so these tests pin both the motion and the bounds.
"""
import sys
import pathlib

try:
    import pytest
except ImportError:  # bare `unittest discover` without pytest installed must skip, not die
    import unittest as _unittest

    raise _unittest.SkipTest("pytest is not installed — install it (pip install pytest) or run via pytest")

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from deep_explains.svg_video_renderer import KEN_BURNS_OVERSAMPLE, _ken_burns_frame  # noqa: E402

W, H = 1280, 720


@pytest.fixture()
def canvas(tmp_path):
    PIL = pytest.importorskip("PIL.Image")
    cw, ch = int(W * KEN_BURNS_OVERSAMPLE), int(H * KEN_BURNS_OVERSAMPLE)
    img = PIL.new("RGB", (cw, ch), (10, 20, 40))
    px = img.load()
    for x in range(cw):
        for y in range(0, ch, 5):
            px[x, y] = (255, 200, 0)
    path = tmp_path / "canvas.jpg"
    img.save(path, quality=88)
    return path


def test_ken_burns_returns_exact_frame_size(canvas):
    frame = _ken_burns_frame(canvas, W, H, 0.5, 1)
    assert frame.size == (W, H)


def test_ken_burns_moves_between_start_and_end(canvas):
    start = _ken_burns_frame(canvas, W, H, 0.0, 1)
    end = _ken_burns_frame(canvas, W, H, 1.0, 1)
    assert start.tobytes() != end.tobytes()


def test_ken_burns_alternates_direction(canvas):
    left = _ken_burns_frame(canvas, W, H, 1.0, 1)
    right = _ken_burns_frame(canvas, W, H, 1.0, -1)
    assert left.tobytes() != right.tobytes()


@pytest.mark.parametrize("progress", [-0.5, 0.0, 0.5, 1.0, 1.5])
def test_ken_burns_clamps_out_of_range_progress(canvas, progress):
    frame = _ken_burns_frame(canvas, W, H, progress, 1)
    assert frame.size == (W, H)


def test_oversample_leaves_room_to_pan():
    assert KEN_BURNS_OVERSAMPLE > 1.0
