"""Arguments shared by every stage for the final encode and the audio/metadata mux."""
from __future__ import annotations

import dataclasses
import threading
from collections.abc import Callable, Sequence
from pathlib import Path

from enhance_shared import tools
from enhance_shared.probe import MediaInfo
from enhancer.options import Options

COPYABLE_AUDIO = frozenset({"aac", "mp3", "ac3", "eac3", "opus", "alac"})
VAAPI_DEVICE = "/dev/dri/renderD128"
QP_OFFSET = 4                    # hw qp = crf + 4 (crf 18 -> qp 22, equal VMAF measured)
QP_MAX = 51
UPLOAD = "format=p010le,hwupload"
LABELS = {"hw": "hevc_vaapi (hardware)", "cpu": "libx265 (CPU)"}

Probe = Callable[[list[str]], None]       # runs a command, raises on failure
_availability: dict[str, bool] = {}


def hw_qp(crf: int) -> int:
    """Map `--crf` to the VAAPI quantizer: monotonic, capped at 51."""
    return min(QP_MAX, crf + QP_OFFSET)


def _probe_command() -> list[str]:
    return [str(tools.find("ffmpeg")), "-v", "error", "-nostdin", "-y",
            "-vaapi_device", VAAPI_DEVICE, "-f", "lavfi", "-i", "color=black:s=256x256:d=0.2",
            "-vf", UPLOAD, "-c:v", "hevc_vaapi", "-f", "null", "-"]


def _default_probe(cmd: list[str]) -> None:
    tools.run(cmd, cancel=threading.Event())


def hw_available(probe: Probe = _default_probe) -> bool:
    """True when a tiny hevc_vaapi test encode works; tested once and cached."""
    if "hw" not in _availability:
        try:
            probe(_probe_command())
            _availability["hw"] = True
        except (tools.ToolMissing, tools.ToolFailed):
            _availability["hw"] = False
    return _availability["hw"]


def mark_hw_failed() -> None:
    """Remember that hardware encoding broke, so the rest of the run uses the CPU."""
    _availability["hw"] = False


def reset_cache() -> None:
    _availability.clear()


def backend(options: Options, hardware: Sequence[str] = ()) -> str:
    """"hw" or "cpu" for one command. `hardware` are its pre-input args: a Vulkan filter
    device already owns `hwupload`, so that command stays on the CPU."""
    if options.encoder == "cpu" or "-filter_hw_device" in hardware:
        return "cpu"
    return "hw" if hw_available() else "cpu"


def effective(options: Options, hardware: Sequence[str] = ()) -> Options:
    """Same options with a concrete `encoder` ("hw" or "cpu") for building one command."""
    return dataclasses.replace(options, encoder=backend(options, hardware))


def device_args(options: Options) -> list[str]:
    """Pre-input args the encoder needs (the VAAPI device); empty for the CPU."""
    return ["-vaapi_device", VAAPI_DEVICE] if options.encoder == "hw" else []


def video_filter(chain: str, options: Options) -> str:
    """The `-vf` chain with the hardware upload appended when needed ("" if nothing to do)."""
    if options.encoder != "hw":
        return chain
    return f"{chain},{UPLOAD}" if chain else UPLOAD


def label(options: Options) -> str:
    return LABELS[backend(options)]


def video_args(options: Options) -> list[str]:
    """HEVC 10-bit encode: hevc_vaapi when `options.encoder` is "hw", libx265 otherwise."""
    if options.encoder == "hw":
        return ["-c:v", "hevc_vaapi", "-profile:v", "main10", "-rc_mode", "CQP",
                "-qp", str(hw_qp(options.crf)), "-compression_level", "1", "-tag:v", "hvc1"]
    return ["-c:v", "libx265", "-crf", str(options.crf), "-preset", "medium",
            "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1"]


def audio_args(info: MediaInfo) -> list[str]:
    """Copy compatible audio, otherwise re-encode to AAC 192k; nothing if there is no audio."""
    if not info.has_audio:
        return ["-an"]
    if info.audio_codec in COPYABLE_AUDIO:
        return ["-c:a", "copy"]
    return ["-c:a", "aac", "-b:a", "192k"]


def mux_args(audio_source: Path) -> list[str]:
    """Args that add the original as input 1 and map new video + its audio and metadata.

    The caller passes the new video as the first `-i` and then appends these.
    """
    return ["-i", str(audio_source), "-map", "0:v:0", "-map", "1:a:0?",
            "-map_metadata", "1", "-movflags", "+faststart"]
