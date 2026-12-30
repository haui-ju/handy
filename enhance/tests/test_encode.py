from pathlib import Path

from enhancer import encode
from enhancer.options import Options
from enhancer.probe import MediaInfo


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
