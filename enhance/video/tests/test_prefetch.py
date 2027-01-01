"""Background analysis while the user chooses the filter."""
from __future__ import annotations

import shutil
import threading

import pytest

from enhance_shared import tools
from enhance_shared.debug import Debug
from enhancer import cli, prefetch, stabilize
from enhancer.options import Options
from enhancer.stages.base import StageContext
from tests.conftest import needs_ffmpeg


def _fake_select(src, workdir, requested, zoom_max, run, *, fps=None, on_line=None):
    workdir.mkdir(parents=True, exist_ok=True)
    (workdir / stabilize.TRF_NAME).write_text("trf")
    (workdir / "motion-s15.zoom").write_text("5\n")


@pytest.fixture
def clip(tmp_path, video_progressive):
    movie = tmp_path / "clip.mp4"
    shutil.copyfile(video_progressive, movie)
    return movie


@pytest.fixture
def fake_analysis(monkeypatch):
    monkeypatch.setattr(stabilize, "require", lambda run: None)
    monkeypatch.setattr(stabilize, "select", _fake_select)


def _context(tmp_path, events, **kwargs):
    return StageContext(Options(stabilize="normal"), tmp_path / "work", threading.Event(),
                        events.append, **kwargs)


@needs_ffmpeg
def test_plan_targets_the_first_video_only_when_there_is_work(clip, tmp_path):
    target = prefetch.plan(clip, tmp_path / "out", Options(stabilize="normal"))
    assert target.analyze and target.fps is None and target.model is None
    assert prefetch.plan(clip, tmp_path / "out", Options()) is None
    assert prefetch.start(clip, tmp_path / "out", Options(stabilize="normal", dry_run=True)) is None


@needs_ffmpeg
def test_deliver_copies_the_background_analysis_and_records_it(clip, tmp_path, fake_analysis):
    ahead = prefetch.start(clip, tmp_path / "out", Options(stabilize="normal"))
    ahead.chosen()
    events, debug = [], Debug()
    ctx = _context(tmp_path, events, debug=debug)
    ahead.deliver(clip, ctx, fps=None, step="analizando movimiento")
    assert stabilize.is_analyzed(ctx.workdir, stabilize.resolve("normal"))
    assert (ctx.workdir / "motion-s15.zoom").is_file()
    assert "segundo plano" in events[-1].note
    assert debug.last("arranque", "segundo_plano_s") >= 0
    assert debug.last("arranque", "solapado_con_eleccion_s") >= 0
    ahead.close()
    assert not ahead._folder.exists()


@needs_ffmpeg
def test_deliver_tells_about_a_failure_and_leaves_the_stage_to_repeat_it(clip, tmp_path,
                                                                         monkeypatch):
    def boom(run):
        raise stabilize.StabilizeUnavailable("sin vidstab")

    monkeypatch.setattr(stabilize, "require", boom)
    ahead = prefetch.start(clip, tmp_path / "out", Options(stabilize="normal"))
    events = []
    ctx = _context(tmp_path, events)
    ahead.deliver(clip, ctx, fps=None, step="analizando movimiento")
    ahead.close()
    assert "sin vidstab" in events[-1].note
    assert not stabilize.is_analyzed(ctx.workdir, stabilize.resolve("normal"))


@needs_ffmpeg
def test_cancel_while_waiting_stops_the_background_work(clip, tmp_path, monkeypatch):
    def slow(run):
        run([tools.find("ffmpeg"), "-v", "error", "-re", "-f", "lavfi", "-i", "testsrc",
             "-t", "60", "-f", "null", "-"])

    monkeypatch.setattr(stabilize, "require", slow)
    ahead = prefetch.start(clip, tmp_path / "out", Options(stabilize="normal"))
    ctx = _context(tmp_path, [])
    ctx.cancel.set()
    with pytest.raises(tools.Cancelled):
        ahead.deliver(clip, ctx, fps=None, step="analizando movimiento")
    ahead.close()
    assert not ahead._thread.is_alive()


@needs_ffmpeg
def test_deliver_ignores_another_file(clip, tmp_path, fake_analysis):
    ahead = prefetch.start(clip, tmp_path / "out", Options(stabilize="normal"))
    ctx = _context(tmp_path, [])
    ahead.deliver(tmp_path / "other.mp4", ctx, fps=None, step="x")
    ahead.close()
    assert not ctx.workdir.exists()


@needs_ffmpeg
def test_analysis_starts_before_the_choice_and_the_runner_gets_it(clip, tmp_path,
                                                                  monkeypatch, fake_analysis):
    """Simulated choice: the thread is done while the user is still choosing."""
    seen = {}
    real_start = prefetch.start

    def start(*args):
        seen["ahead"] = real_start(*args)
        return seen["ahead"]

    def choose(*args, **kwargs):
        seen["done_while_choosing"] = seen["ahead"]._analyzed.wait(10)
        return "normal"

    def run_batch(*args, **kwargs):
        seen["passed"] = kwargs["prefetch"]
        raise tools.ToolMissing("fin de la prueba")

    monkeypatch.setattr(cli.prefetch, "start", start)
    monkeypatch.setattr(cli.preview, "generate", lambda *a, **k: tmp_path / "filtros")
    monkeypatch.setattr(cli.preview, "choose", choose)
    monkeypatch.setattr(cli, "run_batch", run_batch)
    monkeypatch.setattr(cli.sys.stdin, "isatty", lambda: True, raising=False)
    cli.main([str(clip), str(tmp_path / "out"), "--filtro", "--estabilizar"])
    assert seen["done_while_choosing"] and seen["passed"] is seen["ahead"]
    assert not seen["ahead"]._folder.exists()          # closed after the run


@needs_ffmpeg
def test_background_runs_the_same_analysis_as_the_sequence(clip, tmp_path, monkeypatch):
    """vidstabdetect itself is not byte-deterministic, so the commands are compared."""
    commands: list[str] = []
    real = tools.run

    def fake(cmd, *, cancel, on_line=None, cwd=None, low_priority=False):
        args = [str(c) for c in cmd]
        if "ffprobe" in args[0]:
            real(cmd, cancel=cancel, on_line=on_line, cwd=cwd)
            return
        if "-filters" in args:
            on_line(" .. vidstabdetect ")
            return
        chain = args[args.index("-vf") + 1]
        if "vidstabdetect" in chain:
            commands.append(chain)
            (cwd / chain.split("result=")[1].split(":")[0]).write_text("VID.STAB 1\n")
        else:
            on_line("Final zoom: 3.0")

    monkeypatch.setattr(tools, "run", fake)
    options = Options(stabilize="suave")
    ahead = prefetch.start(clip, tmp_path / "out", options)
    ctx = StageContext(options, tmp_path / "work", threading.Event(), lambda e: None)
    ahead.deliver(clip, ctx, fps=None, step="x")
    ahead.close()
    stabilize.analyze(clip, tmp_path / "seq", stabilize.resolve("suave"), ctx.run)
    assert len(commands) == 2 and commands[0] == commands[1]


@needs_ffmpeg
def test_warm_up_alone_runs_in_background_and_is_recorded_once(clip, tmp_path, monkeypatch):
    warmed = []
    monkeypatch.setattr(prefetch, "_warm_up", lambda h, w, _model: warmed.append((h, w)))
    target = prefetch.Target(clip.resolve(), None, False, None, (72, 128))
    ahead = prefetch.Prefetch(target, Options()).start()
    debug = Debug()
    ctx = _context(tmp_path, [], debug=debug)
    ahead.wait_model(ctx)
    ahead.wait_model(ctx)
    ahead.close()
    assert warmed == [(72, 128)]
    assert len(debug.values("arranque", "segundo_plano_s")) == 1
