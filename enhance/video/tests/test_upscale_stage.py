import threading
from pathlib import Path

import pytest

from enhance_shared import probe, tools
from enhancer.options import Options
from enhancer.stages import upscale
from enhancer.stages.base import StageContext
from enhancer.stages.upscale import UpscaleStage
from tests.conftest import needs_ffmpeg


def fake_binary(monkeypatch, *, fail=False):
    """Replace realesrgan with ffmpeg scaling by the requested -s (no GPU needed)."""
    calls: list[list] = []

    def run(cmd, *, cancel, on_line=None, cwd=None):
        args = [str(c) for c in cmd]
        if args[0].endswith(upscale.BINARY):
            calls.append(args)
            if fail:
                raise tools.ToolFailed("boom\nno vulkan")
            factor = args[args.index("-s") + 1]
            src, dst = Path(args[args.index("-i") + 1]), Path(args[args.index("-o") + 1])
            files = sorted(src.glob("*.png")) if src.is_dir() else [src]
            for f in files:
                out = dst / f.name if src.is_dir() else dst
                real_run([str(tools.find("ffmpeg")), "-v", "error", "-y", "-i", str(f), "-vf",
                          f"scale=iw*{factor}:ih*{factor}", str(out)], cancel=cancel)
            return
        return real_run(cmd, cancel=cancel, on_line=on_line, cwd=cwd)

    real_run = tools.run
    monkeypatch.setattr(upscale.tools, "run", run)
    monkeypatch.setattr(upscale.frames.tools, "run", run)
    monkeypatch.setattr(upscale.tools, "find", lambda n: Path(n) if n == upscale.BINARY
                        else real_find(n))
    monkeypatch.setattr(upscale.tools, "models_dir", lambda n: Path("/models"))
    return calls


real_find = tools.find


def ctx_for(tmp_path, **opts) -> StageContext:
    options = Options(mode="ai", **{"model": "fast", **opts})
    return StageContext(options, tmp_path / "w", threading.Event(), lambda *_: None)


@needs_ffmpeg
def test_video_x2_dimensions(monkeypatch, video_progressive, tmp_path):
    fake_binary(monkeypatch)
    info = probe.probe(video_progressive)
    dst = tmp_path / "o.mp4"
    UpscaleStage().run(video_progressive, dst, info, ctx_for(tmp_path))
    out = probe.probe(dst)
    assert (out.width, out.height) == (320, 240) and out.has_audio


@needs_ffmpeg
def test_quality_x2_uses_native_x4_then_lanczos(monkeypatch, video_progressive, tmp_path):
    calls = fake_binary(monkeypatch)
    info = probe.probe(video_progressive)
    dst = tmp_path / "o.mp4"
    UpscaleStage().run(video_progressive, dst, info, ctx_for(tmp_path, model="quality"))
    assert calls[0][calls[0].index("-s") + 1] == "4"
    assert "realesrgan-x4plus" in calls[0]
    assert (probe.probe(dst).width, probe.probe(dst).height) == (320, 240)


@needs_ffmpeg
def test_image_with_exif_rotation(monkeypatch, media_dir, tmp_path):
    fake_binary(monkeypatch)
    src = media_dir / "rot.jpg"
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
               "testsrc=s=80x60:d=1", "-frames:v", "1", src], cancel=threading.Event())
    info = probe.probe(src)
    dst = tmp_path / "o.png"
    UpscaleStage().run(src, dst, info, ctx_for(tmp_path))
    out = probe.probe(dst)
    assert out.kind == "image" and (out.width, out.height) == (160, 120)


@needs_ffmpeg
def test_tool_failed_is_spanish_with_doctor_hint(monkeypatch, video_progressive, tmp_path):
    fake_binary(monkeypatch, fail=True)
    info = probe.probe(video_progressive)
    with pytest.raises(tools.ToolFailed, match="doctor"):
        UpscaleStage().run(video_progressive, tmp_path / "o.mp4", info, ctx_for(tmp_path))


@needs_ffmpeg
def test_missing_binary_propagates(monkeypatch, video_progressive, tmp_path):
    info = probe.probe(video_progressive)

    def missing(name):
        raise tools.ToolMissing("falta")
    monkeypatch.setattr(upscale.tools, "find", missing)
    monkeypatch.setattr(upscale.frames.tools, "find", missing)
    with pytest.raises(tools.ToolMissing):
        UpscaleStage().run(video_progressive, tmp_path / "o.mp4", info, ctx_for(tmp_path))


def test_cmd_and_progress_fraction(monkeypatch):
    monkeypatch.setattr(upscale.tools, "find", lambda n: Path(n))
    monkeypatch.setattr(upscale.tools, "models_dir", lambda n: Path("/m"))
    cmd = [str(c) for c in upscale.realesrgan_cmd(Path("i"), Path("o"), upscale.MODELS["fast"], 3)]
    assert cmd[cmd.index("-n") + 1] == "realesr-animevideov3"
    assert cmd[cmd.index("-s") + 1] == "3" and cmd[cmd.index("-j") + 1] == upscale.THREADS
    assert upscale.progress_fraction(5, 10) == 0.5 and upscale.progress_fraction(0, 0) == 0.0
    assert upscale.progress_fraction(12, 10) == 1.0


@needs_ffmpeg
def test_events_progress_up_to_total_per_chunk_and_commands_are_traced(
        monkeypatch, video_progressive, tmp_path):
    fake_binary(monkeypatch)
    events: list = []
    commands: list = []

    class Spy:
        def command(self, cmd, seconds, code, tail):
            commands.append((cmd[0], code))

    ctx = StageContext(Options(mode="ai", model="fast"), tmp_path / "w", threading.Event(),
                       events.append, Spy())
    UpscaleStage().run(video_progressive, tmp_path / "o.mp4", probe.probe(video_progressive), ctx)
    scale = [e for e in events if e.step == "escalar con IA"]
    assert scale[0].done == 0 and scale[-1].done == scale[-1].total == 50
    assert all(e.chunk == (1, 1) and e.unit == "cuadros" for e in scale)
    assert [d for d in (e.done for e in scale)] == sorted(e.done for e in scale)
    assert any(c.endswith("realesrgan-ncnn-vulkan") and code == 0 for c, code in commands)
    assert any(c.endswith("ffmpeg") for c, _ in commands)


@needs_ffmpeg
def test_reduced_factor_is_a_note(monkeypatch, media_dir, tmp_path):
    fake_binary(monkeypatch)
    src = media_dir / "wide.png"
    tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "lavfi", "-i",
               "testsrc=s=1600x100:d=1", "-frames:v", "1", src], cancel=threading.Event())
    events: list = []
    ctx = StageContext(Options(mode="ai", model="fast", scale=4), tmp_path / "w", threading.Event(),
                       events.append)
    UpscaleStage().run(src, tmp_path / "o.png", probe.probe(src), ctx)
    assert any(e.note and "x2" in e.note for e in events)
    assert [e.step for e in events if not e.note] == ["orientar imagen", "escalar con IA"]
