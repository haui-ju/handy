import pytest

from enhance_shared.probe import ProbeError, probe
from tests.conftest import needs_ffmpeg

pytestmark = needs_ffmpeg


def test_progressive_video_with_audio(video_progressive):
    info = probe(video_progressive)
    assert (info.kind, info.width, info.height) == ("video", 160, 120)
    assert not info.interlaced and info.has_audio and info.audio_codec == "aac"
    assert info.fps == pytest.approx(25) and info.duration == pytest.approx(2, abs=0.1)
    assert info.frame_count == 50 and info.rotation == 0


def test_interlaced_video(video_interlaced):
    assert probe(video_interlaced).interlaced


def test_video_without_audio(video_no_audio):
    info = probe(video_no_audio)
    assert not info.has_audio and info.audio_codec is None


def test_rotated_video(video_rotated):
    assert probe(video_rotated).rotation == 90


def test_png_is_an_image(image_png):
    info = probe(image_png)
    assert (info.kind, info.width, info.height) == ("image", 64, 48)
    assert info.duration is None and info.fps is None and info.frame_count is None


def test_frame_count_is_estimated_when_container_lacks_it(media_dir):
    from tests.conftest import _ffmpeg, _testsrc
    out = media_dir / "nostat.mkv"
    _ffmpeg(*_testsrc(), "-c:v", "libx264", out)
    info = probe(out)
    assert info.frame_count == pytest.approx(50, abs=1)


def test_corrupt_file_raises_with_file_name(corrupt_video):
    with pytest.raises(ProbeError, match="corrupt.mp4"):
        probe(corrupt_video)
