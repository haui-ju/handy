import json
import shutil
import subprocess
import threading
from pathlib import Path

import pytest

from enhance_shared import probe, tools
from enhancer.options import Options
from enhancer.stages.base import StageContext
from enhancer.stages.interpolate import InterpolateStage
from tests.conftest import _ffmpeg, needs_ffmpeg

VENDOR = tools.VENDOR / "video"
HAS_RIFE = (VENDOR / "bin" / "rife-ncnn-vulkan").is_file() and \
    (VENDOR / "models" / "rife" / "rife-v4.6").is_dir() and shutil.which("vulkaninfo") is not None
needs_rife = pytest.mark.skipif(not HAS_RIFE, reason="RIFE o Vulkan no disponibles")


@needs_ffmpeg
@needs_rife
def test_real_rife_30_to_60(tmp_path):
    src = tmp_path / "in.mp4"
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=160x120:r=30:d=2", "-c:v", "libx264", src)
    dst = tmp_path / "out.mp4"
    ctx = StageContext(Options(fps=60), tmp_path / "w", threading.Event(), lambda *_: None)
    InterpolateStage().run(src, dst, probe.probe(src), ctx)
    raw = subprocess.run(["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v",
                          "-show_entries", "stream=nb_read_frames,r_frame_rate", "-of", "json",
                          dst], capture_output=True, text=True, check=True).stdout
    stream = json.loads(raw)["streams"][0]
    assert stream["r_frame_rate"] == "60/1"
    assert abs(int(stream["nb_read_frames"]) - 120) <= 2


@needs_ffmpeg
@needs_rife
def test_real_rife_spacing_is_uniform(tmp_path):
    """-n T over M frames: output k sits at input time k*M/T (originals at exact positions)."""
    src = tmp_path / "in"
    src.mkdir()
    _ffmpeg("-f", "lavfi", "-i", "color=c=black:s=128x64:r=10:d=0.6", "-f", "lavfi",
            "-i", "color=c=white:s=10x10:r=10:d=0.6", "-filter_complex",
            "[0][1]overlay=x='t*100':y=20:eval=frame", "-start_number", "1", src / "i_%02d.png")
    out = tmp_path / "out"
    out.mkdir()
    ctx = StageContext(Options(fps=60), tmp_path, threading.Event(), lambda *_: None)
    from enhancer.stages.interpolate import run_rife
    run_rife(src, out, 12, ctx)                    # M=6, T=12: step 0.5 input frames
    xs = [_centroid(f) for f in sorted(out.glob("*.png"))]
    assert len(xs) == 12
    for k in range(0, 11, 2):                      # originals at even positions: x = 5 + 10*i
        assert xs[k] == pytest.approx(5 + 10 * (k // 2), abs=0.6)
    assert xs[11] == pytest.approx(xs[10], abs=0.1)  # last input frame is repeated
    steps = [b - a for a, b in zip(xs[:10], xs[1:11], strict=True)]
    assert all(s == pytest.approx(5.0, abs=1.5) for s in steps)


def _centroid(png: Path) -> float:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", png, "-f", "rawvideo", "-pix_fmt",
                          "gray", "-"], capture_output=True, check=True).stdout
    width = 128
    total = sum(1 for v in raw if v > 128)
    return sum((i % width) for i, v in enumerate(raw) if v > 128) / total
