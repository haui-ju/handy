"""Shared fixtures: tiny synthetic media generated once per session with ffmpeg."""
from __future__ import annotations

import shutil
import subprocess
from collections.abc import Iterator
from pathlib import Path

import pytest

HAS_FFMPEG = shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe no instalado")

@pytest.fixture(autouse=True)
def isolated_calibration(tmp_path_factory: pytest.TempPathFactory,
                         monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests never read or write the user's real GPU calibration file."""
    monkeypatch.setenv("ENHANCE_CALIBRATION",
                       str(tmp_path_factory.mktemp("calibration") / "calibracion.json"))


@pytest.fixture(autouse=True)
def no_hw_encoder() -> Iterator[None]:
    """Tests encode on the CPU (the tiny synthetic clips are below VAAPI's minimum size)."""
    from enhancer import encode
    encode.reset_cache()
    encode._availability["hw"] = False
    yield
    encode.reset_cache()


SIZE = "160x120"
DURATION = "2"


def _ffmpeg(*args: str | Path) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True)


def _testsrc() -> list[str]:
    return ["-f", "lavfi", "-i", f"testsrc=s={SIZE}:r=25:d={DURATION}"]


def _sine() -> list[str]:
    return ["-f", "lavfi", "-i", f"sine=frequency=440:d={DURATION}"]


@pytest.fixture(scope="session")
def media_dir(tmp_path_factory: pytest.TempPathFactory) -> Path:
    if not HAS_FFMPEG:
        pytest.skip("ffmpeg/ffprobe no instalado")
    return tmp_path_factory.mktemp("media")


@pytest.fixture(scope="session")
def video_progressive(media_dir: Path) -> Path:
    """160x120, 25 fps, 2 s, H.264 + AAC."""
    out = media_dir / "progressive.mp4"
    _ffmpeg(*_testsrc(), *_sine(), "-c:v", "libx264", "-c:a", "aac", "-shortest", out)
    return out


@pytest.fixture(scope="session")
def video_interlaced(media_dir: Path) -> Path:
    """Top-field-first interlaced video (field_order tt)."""
    out = media_dir / "interlaced.mp4"
    _ffmpeg(*_testsrc(), "-vf", "interlace=scan=tff", "-flags", "+ilme+ildct",
            "-field_order", "tt", "-c:v", "libx264", out)
    return out


@pytest.fixture(scope="session")
def video_no_audio(media_dir: Path) -> Path:
    out = media_dir / "silent.mp4"
    _ffmpeg(*_testsrc(), "-c:v", "libx264", out)
    return out


@pytest.fixture(scope="session")
def video_rotated(media_dir: Path, video_no_audio: Path) -> Path:
    """Display matrix asking for a 90 degree clockwise rotation."""
    out = media_dir / "rotated.mp4"
    _ffmpeg("-display_rotation", "-90", "-i", video_no_audio, "-c", "copy", out)
    return out


@pytest.fixture(scope="session")
def image_png(media_dir: Path) -> Path:
    """64x48 PNG."""
    out = media_dir / "photo.png"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x48:d=1", "-frames:v", "1", out)
    return out


@pytest.fixture(scope="session")
def corrupt_video(media_dir: Path) -> Path:
    out = media_dir / "corrupt.mp4"
    out.write_bytes(b"this is definitely not a video" * 10)
    return out
