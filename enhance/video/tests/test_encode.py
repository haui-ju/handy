import dataclasses
import shutil
import subprocess
from pathlib import Path

import pytest

from enhance_shared import tools
from enhance_shared.probe import MediaInfo
from enhancer import encode
from enhancer.options import Options


def info(audio: str | None) -> MediaInfo:
    return MediaInfo("video", 160, 120, 2.0, 25.0, 50, False, audio is not None, audio, 0)


def test_video_args_use_x265_crf_and_hvc1():
    args = encode.video_args(Options(crf=22))
    assert args[args.index("-c:v") + 1] == "libx265"
    assert args[args.index("-crf") + 1] == "22"
    assert args[args.index("-tag:v") + 1] == "hvc1"
    assert args[args.index("-pix_fmt") + 1] == "yuv420p10le"


def test_audio_is_copied_when_compatible():
    assert encode.audio_args(info("aac")) == ["-c:a", "copy"]


def test_audio_is_reencoded_to_aac_192k_otherwise():
    assert encode.audio_args(info("pcm_s16le")) == ["-c:a", "aac", "-b:a", "192k"]


def test_no_audio_drops_audio_stream():
    assert encode.audio_args(info(None)) == ["-an"]


def test_mux_maps_video_audio_and_metadata_from_original():
    args = encode.mux_args(Path("orig.mov"))
    assert args[args.index("-i") + 1] == "orig.mov"
    assert "0:v:0" in args and "1:a:0?" in args
    assert args[args.index("-map_metadata") + 1] == "1"


def hw(crf: int = 18) -> Options:
    return Options(crf=crf, encoder="hw")


def test_cpu_backend_has_no_device_or_upload():
    options = Options(encoder="cpu")
    assert encode.device_args(options) == []
    assert encode.video_filter("scale=2:2", options) == "scale=2:2"


def test_hw_video_args_map_crf_to_qp_and_keep_10bit_hvc1():
    args = encode.video_args(hw(18))
    assert args[args.index("-c:v") + 1] == "hevc_vaapi"
    assert args[args.index("-qp") + 1] == "22"
    assert args[args.index("-profile:v") + 1] == "main10"
    assert args[args.index("-rc_mode") + 1] == "CQP"
    assert args[args.index("-tag:v") + 1] == "hvc1"


def test_hw_device_and_upload_pieces():
    assert encode.device_args(hw()) == ["-vaapi_device", encode.VAAPI_DEVICE]
    assert encode.video_filter("scale=2:2", hw()) == "scale=2:2,format=p010le,hwupload"
    assert encode.video_filter("", hw()) == "format=p010le,hwupload"


def test_qp_mapping_is_monotonic_and_capped():
    qps = [encode.hw_qp(crf) for crf in range(52)]
    assert qps == sorted(qps) and qps[18] == 22 and qps[-1] == 51


def test_auto_resolves_by_availability():
    encode._availability["hw"] = True
    assert encode.backend(Options()) == "hw"
    assert encode.backend(Options(encoder="cpu")) == "cpu"
    encode._availability["hw"] = False
    assert encode.backend(Options()) == "cpu"


def test_vulkan_filter_device_keeps_the_command_on_the_cpu():
    encode._availability["hw"] = True
    vulkan = ["-init_hw_device", "vulkan=vk:0", "-filter_hw_device", "vk"]
    assert encode.backend(Options(), vulkan) == "cpu"
    assert encode.effective(Options(), vulkan).encoder == "cpu"
    assert encode.effective(Options(), []).encoder == "hw"


def test_availability_is_probed_once_and_cached():
    encode.reset_cache()
    calls: list[list[str]] = []
    assert encode.hw_available(calls.append) is True
    assert encode.hw_available(calls.append) is True
    assert len(calls) == 1 and "hevc_vaapi" in calls[0]


def test_failed_probe_means_unavailable():
    encode.reset_cache()

    def boom(cmd: list[str]) -> None:
        raise tools.ToolFailed("sin vaapi")

    assert encode.hw_available(boom) is False
    assert encode.hw_available(lambda cmd: None) is False        # still cached


def test_fingerprint_depends_on_the_effective_encoder():
    encode._availability["hw"] = True
    assert Options(encoder="cpu").fingerprint() != Options(encoder="hw").fingerprint()
    assert Options().fingerprint() == Options(encoder="hw").fingerprint()
    encode._availability["hw"] = False
    assert Options().fingerprint() == Options(encoder="cpu").fingerprint()


def test_invalid_encoder_is_rejected():
    from enhancer.options import OptionsError
    with pytest.raises(OptionsError, match="--codificador"):
        Options(encoder="gpu")


HAS_HW = (shutil.which("ffmpeg") is not None
          and __import__("os").path.exists(encode.VAAPI_DEVICE))


@pytest.mark.skipif(not HAS_HW, reason="sin /dev/dri/renderD128 o ffmpeg")
def test_real_hw_encode_produces_hevc_10bit_hvc1(tmp_path):
    encode.reset_cache()
    if not encode.hw_available():
        pytest.skip("hevc_vaapi no disponible")
    options = dataclasses.replace(Options(), encoder="hw")
    dst = tmp_path / "out.mp4"
    cmd = ["ffmpeg", "-v", "error", "-nostdin", "-y", *encode.device_args(options),
           "-f", "lavfi", "-i", "testsrc=s=640x360:r=25:d=1",
           "-vf", encode.video_filter("", options), *encode.video_args(options), dst]
    subprocess.run(cmd, check=True)
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                            "stream=codec_name,pix_fmt,codec_tag_string", "-of", "csv=p=0", dst],
                           capture_output=True, text=True, check=True).stdout.strip()
    assert probe == "hevc,hvc1,yuv420p10le"
