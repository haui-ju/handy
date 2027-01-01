import shutil
import threading

import pytest

from enhance_shared import probe, tools
from enhancer.options import Options
from enhancer.stages.base import StageContext
from enhancer.stages.upscale import UpscaleStage

HAS_BIN = (tools.VENDOR / "video" / "bin" / "realesrgan-ncnn-vulkan").is_file() and (
    tools.VENDOR / "video" / "models" / "realesrgan").is_dir() and shutil.which("ffmpeg")

pytestmark = pytest.mark.skipif(not HAS_BIN, reason="Real-ESRGAN no instalado en vendor/")


def test_real_x2_video(video_progressive, tmp_path):
    info = probe.probe(video_progressive)
    ctx = StageContext(Options(mode="ai"), tmp_path / "w", threading.Event(), lambda *_: None)
    dst = tmp_path / "o.mp4"
    try:
        UpscaleStage().run(video_progressive, dst, info, ctx)
    except tools.ToolFailed as exc:
        pytest.skip(f"sin GPU Vulkan: {exc}")
    out = probe.probe(dst)
    assert (out.width, out.height) == (320, 240)
