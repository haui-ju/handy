"""Shared fixtures: the synthetic media of `enhance_shared.testing` plus video-only setup."""
from __future__ import annotations

from collections.abc import Iterator

import pytest

from enhance_shared.testing import (  # noqa: F401  (fixtures and helpers re-exported)
    DURATION,
    HAS_FFMPEG,
    SIZE,
    _ffmpeg,
    _testsrc,
    corrupt_video,
    image_png,
    media_dir,
    needs_ffmpeg,
    video_interlaced,
    video_no_audio,
    video_progressive,
    video_rotated,
)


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
