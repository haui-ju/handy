import os
import shutil
import threading

import pytest
from rich.console import Console

from enhancer import runner
from enhancer.options import Options
from enhancer.runner import EtaEstimator, run_batch
from tests.conftest import _ffmpeg, needs_ffmpeg
from tests.fakes import FakeStage, NullUI

pytestmark = needs_ffmpeg


@pytest.fixture
def tree(tmp_path, video_progressive):
    """in/: a.mp4 (older mtime), b.mp4, c.mp4 and d.mp4."""
    src = tmp_path / "in"
    src.mkdir()
    for name in ("a.mp4", "b.mp4", "c.mp4", "d.mp4"):
        shutil.copyfile(video_progressive, src / name)
    os.utime(src / "a.mp4", (1_000_000_000, 1_000_000_000))
    return src


def go(tree, tmp_path, stage, options=None, cancel=None):
    screen = NullUI()
    summary = run_batch(tree, tmp_path / "out", options or Options(), chain=[stage],
                        screen=screen, console=Console(file=open(os.devnull, "w")),
                        cancel=cancel)
    return summary, screen


def out(tmp_path):
    return tmp_path / "out" / "enhanced"


def test_processes_all_with_atomic_output_and_mtime(tree, tmp_path):
    summary, _ = go(tree, tmp_path, FakeStage())
    assert (summary.done, summary.skipped, summary.failed) == (4, 0, 0)
    names = sorted(p.name for p in out(tmp_path).glob("*.mp4"))
    assert names == ["a.mp4", "b.mp4", "c.mp4", "d.mp4"]
    assert not list(out(tmp_path).rglob("*.part*"))
    assert (out(tmp_path) / "a.mp4").stat().st_mtime == pytest.approx(1_000_000_000)


def test_input_is_never_modified(tree, tmp_path):
    before = {p.name: p.read_bytes() for p in tree.iterdir()}
    go(tree, tmp_path, FakeStage())
    assert {p.name: p.read_bytes() for p in tree.iterdir()} == before


def test_second_run_does_not_reprocess(tree, tmp_path):
    go(tree, tmp_path, FakeStage())
    stage = FakeStage()
    summary, _ = go(tree, tmp_path, stage)
    assert stage.processed == []
    assert summary.done == 0 and summary.skipped == 4


def test_deleted_output_is_reprocessed(tree, tmp_path):
    go(tree, tmp_path, FakeStage())
    (out(tmp_path) / "b.mp4").unlink()
    stage = FakeStage()
    go(tree, tmp_path, stage)
    assert stage.processed == ["b.mp4"]


def test_changing_options_reprocesses_everything(tree, tmp_path):
    go(tree, tmp_path, FakeStage())
    stage = FakeStage()
    go(tree, tmp_path, stage, Options(crf=22))
    assert len(stage.processed) == 4


def test_two_stage_chain_feeds_output_into_next(tree, tmp_path):
    first, second = FakeStage("one"), FakeStage("two")
    run_batch(tree / "a.mp4", tmp_path / "out", Options(), chain=[first, second],
              screen=NullUI(), console=Console(file=open(os.devnull, "w")))
    assert first.sources == [tree / "a.mp4"]
    assert second.sources[0].name.startswith("inter_0")
    assert (out(tmp_path) / "a.mp4").exists()
    assert not list((tmp_path / "out" / ".enhance").rglob("inter_*"))  # work dir cleaned


def narrow_video(path):
    _ffmpeg("-f", "lavfi", "-i", "testsrc=s=64x96:r=5:d=1", "-c:v", "libx264", path)


def test_stage_that_skips_a_file_leaves_it_skipped_with_reason(tree, tmp_path):
    narrow_video(tree / "e.mp4")
    summary, screen = go(tree, tmp_path, FakeStage(skip_narrow=True))
    assert summary.done == 4 and summary.skipped == 1
    assert ("finish", "e.mp4", "skipped", "demasiado angosto") in screen.events
    assert not (out(tmp_path) / "e.mp4").exists()


def test_skipped_stage_passes_file_to_the_next(tmp_path):
    src = tmp_path / "e.mp4"
    narrow_video(src)
    skipper, worker = FakeStage("one", skip_narrow=True), FakeStage("two")
    run_batch(src, tmp_path / "out", Options(), chain=[skipper, worker],
              screen=NullUI(), console=Console(file=open(os.devnull, "w")))
    assert skipper.sources == [] and worker.sources == [src]
    assert (out(tmp_path) / "e.mp4").exists()


def test_failure_is_isolated_and_reported(tree, tmp_path):
    summary, _ = go(tree, tmp_path, FakeStage(fail_on=("b.mp4",)))
    assert (summary.done, summary.failed) == (3, 1)
    assert (out(tmp_path) / "a.mp4").exists() and (out(tmp_path) / "c.mp4").exists()
    assert not (out(tmp_path) / "b.mp4").exists()
    failed = (out(tmp_path) / "failed.md").read_text()
    assert "b.mp4" in failed and "fallo simulado" in failed
    log = (out(tmp_path) / "enhance.log").read_text().splitlines()
    assert len(log) == 4 and "160x120 -> 160x120" in log[0]


def test_failed_files_are_retried_and_failed_md_disappears(tree, tmp_path):
    go(tree, tmp_path, FakeStage(fail_on=("b.mp4",)))
    stage = FakeStage()
    summary, _ = go(tree, tmp_path, stage)
    assert stage.processed == ["b.mp4"] and summary.failed == 0
    assert not (out(tmp_path) / "failed.md").exists()


def test_clean_run_has_no_failed_md(tree, tmp_path):
    go(tree, tmp_path, FakeStage())
    assert not (out(tmp_path) / "failed.md").exists()
    assert (out(tmp_path) / "enhance.log").exists()


def test_corrupt_video_fails_and_batch_continues(tree, tmp_path, corrupt_video):
    shutil.copyfile(corrupt_video, tree / "bad.mp4")
    summary, _ = go(tree, tmp_path, FakeStage())
    assert (summary.done, summary.failed) == (4, 1)
    assert "bad.mp4" in (out(tmp_path) / "failed.md").read_text()


def test_missing_tool_aborts_without_marking_failed(tree, tmp_path, monkeypatch):
    from enhance_shared import tools

    def no_ffmpeg(name):
        raise tools.ToolMissing("falta ffmpeg")

    monkeypatch.setattr(runner.tools, "find", no_ffmpeg)
    with pytest.raises(tools.ToolMissing):
        go(tree, tmp_path, FakeStage())
    assert not (tmp_path / "out" / ".enhance" / "journal.json").exists()


def test_cancel_midway_leaves_pending_then_resume_completes(tree, tmp_path):
    cancel = threading.Event()
    summary, screen = go(tree, tmp_path, FakeStage(cancel_on=("b.mp4",)), cancel=cancel)
    assert summary.cancelled and summary.done == 1
    assert not list(out(tmp_path).rglob("*.part*"))
    assert not (out(tmp_path) / "b.mp4").exists()
    stage = FakeStage()
    summary, _ = go(tree, tmp_path, stage)
    assert not summary.cancelled
    assert stage.processed == ["b.mp4", "c.mp4"] + ["d.mp4"]


def test_orphan_part_files_are_removed_at_start(tree, tmp_path):
    out(tmp_path).mkdir(parents=True)
    orphan = out(tmp_path) / "a.part.mp4"
    orphan.write_bytes(b"junk")
    go(tree, tmp_path, FakeStage())
    assert not orphan.exists()


def test_dry_run_prints_plan_and_writes_nothing(tree, tmp_path):
    narrow_video(tree / "e.mp4")
    console = Console(record=True, width=120, file=open(os.devnull, "w"))
    summary = run_batch(tree, tmp_path / "out", Options(dry_run=True),
                        chain=[FakeStage(skip_narrow=True)], screen=NullUI(), console=console)
    text = console.export_text()
    assert "a.mp4" in text and "160x120" in text and "e.mp4" in text
    assert "demasiado angosto" in text
    assert summary.failed == 0 and not (tmp_path / "out").exists()


def test_empty_input_reports_nothing_to_do(tmp_path):
    (tmp_path / "in").mkdir()
    console = Console(record=True, file=open(os.devnull, "w"))
    run_batch(tmp_path / "in", tmp_path / "out", Options(), chain=[FakeStage()],
              screen=NullUI(), console=console)
    assert "No hay nada que procesar" in console.export_text()


def test_progress_events_reach_the_ui_monotonically(tree, tmp_path):
    _, screen = go(tree, tmp_path, FakeStage())
    fractions = [e[1] for e in screen.events if e[0] == "progress"]
    assert fractions and fractions == sorted(fractions) and fractions[-1] <= 1.0


class TestEta:
    def test_defaults_to_weight_then_corrects_by_real_ratio(self):
        eta = EtaEstimator()
        assert eta.remaining(100) == 100
        eta.record(weight=10, seconds=30)          # real time is 3x the estimate
        assert eta.remaining(100) == pytest.approx(300)

    def test_longer_file_weighs_more(self, tree, tmp_path):
        narrow_video(tree / "e.mp4")
        items = runner.plan_items(
            runner.discover(tree, tmp_path / "out", [FakeStage()]),
            [FakeStage(weight=lambda i: i.width * (i.duration or 1))], Options())
        weights = {i.job.rel: i.weight for i in items}
        assert weights["a.mp4"] > weights["e.mp4"]


def test_sigint_sets_cancel_event_and_restores_handler(tree, tmp_path):
    import signal

    from enhance_shared.tools import Cancelled

    class SigintStage(FakeStage):
        def run(self, src, dst, info, ctx):
            os.kill(os.getpid(), signal.SIGINT)
            assert ctx.cancel.wait(2), "SIGINT did not set the cancel event"
            raise Cancelled()

    before = signal.getsignal(signal.SIGINT)
    summary, screen = go(tree, tmp_path, SigintStage())
    assert summary.cancelled and summary.done == 0
    assert any(e[0] == "notice" for e in screen.events)
    assert signal.getsignal(signal.SIGINT) is before


# --- --log -----------------------------------------------------------------------------------
@pytest.fixture
def quiet_env(monkeypatch):
    monkeypatch.setattr(runner.runlog, "environment_lines", lambda names, options: ["env: test"])


def test_log_is_written_next_to_the_result_only_with_flag(tree, tmp_path, quiet_env):
    go(tree, tmp_path, FakeStage(), Options(log=True))
    text = (out(tmp_path) / "a.log").read_text()
    for needle in ("env: test", "comando:", "original: video 160x120", "copiando",
                   "── resumen ──", "resultado: listo", "pico de disco", "después: 160x120"):
        assert needle in text, needle
    assert (out(tmp_path) / "d.log").exists()
    other = tmp_path / "other"
    other.mkdir()
    run_batch(tree, other, Options(), chain=[FakeStage()], screen=NullUI(),
              console=Console(file=open(os.devnull, "w")))
    assert not list(other.rglob("a.log")) and (other / "enhanced" / "enhance.log").exists()


def test_adding_log_to_a_finished_run_skips_everything(tree, tmp_path, quiet_env):
    go(tree, tmp_path, FakeStage())
    stage = FakeStage()
    summary, _ = go(tree, tmp_path, stage, Options(log=True))
    assert stage.processed == [] and summary.skipped == 4
    assert not list(out(tmp_path).glob("a.log"))


def test_cancel_then_resume_gives_two_sections(tree, tmp_path, quiet_env):
    go(tree, tmp_path, FakeStage(cancel_on=("b.mp4",)), Options(log=True),
       cancel=threading.Event())
    first = (out(tmp_path) / "b.log").read_text()
    assert "resultado: detenido" in first and "── reanudación ──" not in first
    go(tree, tmp_path, FakeStage(), Options(log=True))
    text = (out(tmp_path) / "b.log").read_text()
    assert text.startswith(first.splitlines()[0])
    assert text.count("── reanudación ──") == 1
    assert text.index("resultado: detenido") < text.index("── reanudación ──") \
        < text.index("resultado: listo")


def test_failure_log_ends_with_the_reason(tree, tmp_path, quiet_env):
    go(tree, tmp_path, FakeStage(fail_on=("b.mp4",)), Options(log=True))
    text = (out(tmp_path) / "b.log").read_text()
    assert "resultado: falló · fallo simulado en b.mp4" in text
    assert text.rstrip().splitlines()[-1].startswith("después:")
    assert not (out(tmp_path) / "b.mp4").exists()


def test_stage_commands_reach_the_log(tree, tmp_path, quiet_env):
    class RunsCommand(FakeStage):
        def run(self, src, dst, info, ctx):
            ctx.run(["python3", "-c", "pass"])
            super().run(src, dst, info, ctx)

    go(tree, tmp_path, RunsCommand(), Options(log=True))
    assert "$ python3 -c pass" in (out(tmp_path) / "a.log").read_text()


def test_runner_gives_the_screen_file_meta_and_progress_events(tree, tmp_path):
    _, screen = go(tree, tmp_path, FakeStage())
    meta = screen.metas["a.mp4"]
    assert meta.before == "160x120" and meta.device == "CPU"
    assert all(p.step == "copiando" for p in screen.progress_events)


def test_clean_mode_with_filter_processes_only_the_videos(tmp_path, video_progressive, image_png,
                                                     monkeypatch):
    """A mixed folder in clean mode with a filter: videos get clean + filter, photos are ignored."""
    from enhance_shared import vulkan
    from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters
    from enhance_shared.probe import probe
    monkeypatch.setattr(vulkan, "available", lambda: False)
    src = tmp_path / "in"
    src.mkdir()
    shutil.copyfile(video_progressive, src / "clip.mp4")
    shutil.copyfile(image_png, src / "foto.png")
    cine = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters["cine"]
    options = Options(preset="light", filter_name="cine", filter_grade=cine)
    summary = run_batch(src, tmp_path / "out", options, screen=NullUI(),
                        console=Console(file=open(os.devnull, "w")))
    assert (summary.done, summary.skipped, summary.failed) == (1, 0, 0)
    assert not (out(tmp_path) / "foto.png").exists()
    assert probe(out(tmp_path) / "clip.mp4").has_audio
    plain = Options(preset="light")
    again = run_batch(src, tmp_path / "out", plain, screen=NullUI(),
                      console=Console(file=open(os.devnull, "w")))
    assert again.done == 1                             # changed options: video redone


# --- reanudación y resumen -----------------------------------------------------------------
def test_resume_is_marked_when_the_first_run_had_no_log(tree, tmp_path, quiet_env):
    """Real case: run 1 (no --log) was cut, run 2 with --log continued; the log had no marker."""
    go(tree, tmp_path, FakeStage(cancel_on=("b.mp4",)), Options(), cancel=threading.Event())
    assert not (out(tmp_path) / "b.log").exists()
    go(tree, tmp_path, FakeStage(), Options(log=True))
    text = (out(tmp_path) / "b.log").read_text()
    assert "── reanudación ──" in text and "no dejó registro" in text


def test_changed_options_drop_the_work_and_say_so_instead_of_resuming(tree, tmp_path, quiet_env):
    go(tree, tmp_path, FakeStage(cancel_on=("b.mp4",)), Options(log=True),
       cancel=threading.Event())
    go(tree, tmp_path, FakeStage(), Options(log=True, crf=22))
    text = (out(tmp_path) / "b.log").read_text()
    assert "── reanudación ──" not in text
    assert "avance anterior descartado: las opciones cambiaron" in text
    assert "resultado: detenido" not in text          # the old log is replaced, not mixed in


def test_summary_carries_a_report_per_file_with_steps_and_paths(tree, tmp_path, quiet_env):
    summary = run_batch(tree, tmp_path / "out", Options(log=True), chain=[FakeStage()],
                        screen=NullUI(), console=Console(file=open(os.devnull, "w")),
                        preview_seconds=5.0, choose_seconds=7.0)
    assert [f.name for f in summary.files] == ["a.mp4", "b.mp4", "c.mp4", "d.mp4"]
    first = summary.files[0]
    assert first.status == "done" and first.before == "160x120" == first.after
    assert first.result_path == out(tmp_path) / "a.mp4"
    assert first.log_path == out(tmp_path) / "a.log"
    assert first.size_before and first.size_after and first.steps
    assert summary.preview_seconds == 5.0 and summary.choose_seconds == 7.0
    assert summary.elapsed >= 5.0


def test_summary_without_log_has_no_log_path(tree, tmp_path):
    summary, _ = go(tree, tmp_path, FakeStage())
    assert all(f.log_path is None for f in summary.files)


class StabilizingStage(FakeStage):
    """Records `skip_stabilize` and reports a motion result like a stabilizing stage does."""

    def __init__(self, name):
        super().__init__(name)
        self.skipped_flags: list[bool] = []

    def run(self, src, dst, info, ctx):
        from enhancer.stabilize import STEP_RESULT, MotionStats
        from enhancer.stages.base import Progress
        self.skipped_flags.append(ctx.skip_stabilize)
        if not ctx.skip_stabilize:
            ctx.report(Progress(STEP_RESULT, None, motion=MotionStats(50, 2.0, 5.0, 4.0)))
        super().run(src, dst, info, ctx)


def test_only_the_first_stage_stabilizes_and_the_summary_shows_it(tree, tmp_path):
    first, second = StabilizingStage("upscale"), StabilizingStage("interpolate")
    screen = NullUI()
    summary = run_batch(tree / "a.mp4", tmp_path / "out", Options(mode="ai", stabilize="fuerte"),
                        chain=[first, second], screen=screen,
                        console=Console(file=open(os.devnull, "w")))
    assert first.skipped_flags == [False] and second.skipped_flags == [True]
    text = summary.files[0].stabilization
    assert text.startswith("fuerte") and "zoom 4,0 %" in text
    assert "medio 2,0 px (máx 5,0 px)" in text
    assert "estabiliz" not in " ".join(e[2] for e in screen.events if e[0] == "report")


def test_stabilization_adds_analysis_weight_outside_clean(tree, tmp_path):
    plain = runner._plan_one(_job(tree / "a.mp4", tmp_path), [StabilizingStage("upscale")],
                             Options(mode="ai"))
    stabilized = runner._plan_one(_job(tree / "a.mp4", tmp_path), [StabilizingStage("upscale")],
                                  Options(mode="ai", stabilize="normal"))
    assert stabilized.weight > plain.weight


def _job(path, tmp_path):
    from enhancer.discovery import Job
    return Job(path, path.name, tmp_path / "x" / path.name, "video")


def test_describe_names_the_strength_and_the_analysis_step(tree, tmp_path):
    item = runner._plan_one(_job(tree / "a.mp4", tmp_path), [StabilizingStage("upscale")],
                            Options(mode="ai", stabilize="suave"))
    meta = runner.describe(item, Options(mode="ai", stabilize="suave"))
    assert "estabilizar suave" in meta.mode and meta.steps[0] == "analizando movimiento"
