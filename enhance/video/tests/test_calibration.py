"""Calibration storage, speed learning, benchmark selection and the stage hooks (no GPU)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from rich.console import Console

from enhance_shared.probe import MediaInfo
from enhancer import benchmark, calibration, cli, doctor
from enhancer.benchmark import Trial
from enhancer.calibration import GpuConfig
from enhancer.options import Options
from enhancer.stages import interpolate, upscale

DEFAULT = GpuConfig("1:2:2", "0")


def video(frames: int = 100, width: int = 576, height: int = 1024) -> MediaInfo:
    return MediaInfo("video", width, height, frames / 30, 30.0, frames, False, False, None, 0)


# --- storage ----------------------------------------------------------------
def test_missing_corrupt_and_foreign_files_mean_no_calibration(tmp_path: Path) -> None:
    file = calibration.path()
    assert calibration.load() == {}
    file.write_text("{not json")
    assert calibration.load() == {}
    file.write_text(json.dumps({"version": 99, "speeds": {}}))
    assert calibration.load() == {}
    assert calibration.tool_config("realesrgan", "m", DEFAULT) == DEFAULT


def test_save_is_atomic_and_versioned() -> None:
    calibration.save({"x": 1})
    assert calibration.load()["x"] == 1
    assert not list(calibration.path().parent.glob("*.part"))


def test_env_and_xdg_paths(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv(calibration.ENV_PATH)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    assert calibration.path() == tmp_path / "enhance" / "calibracion.json"


def test_tool_config_uses_tile_only_for_the_measured_model() -> None:
    calibration.save_benchmark({"realesrgan": {"threads": "2:2:2", "tile": "256",
                                               "model": "realesr-animevideov3"}}, "gpu")
    assert calibration.tool_config("realesrgan", "realesr-animevideov3", DEFAULT) == \
        GpuConfig("2:2:2", "256")
    assert calibration.tool_config("realesrgan", "realesrgan-x4plus", DEFAULT) == \
        GpuConfig("2:2:2", "0")
    assert calibration.tool_config("rife", "x", GpuConfig("1:2:2")) == GpuConfig("1:2:2")


def test_benchmark_summary_for_doctor() -> None:
    assert calibration.benchmark_summary() is None
    assert doctor.check_calibration().status == "warn"
    calibration.save_benchmark({"realesrgan": {"threads": "2:2:2", "tile": "0"}}, "gpu")
    result = doctor.check_calibration()
    assert result.status == "ok" and "-j 2:2:2" in result.detail


# --- learning ---------------------------------------------------------------
def test_record_blends_and_ignores_short_runs() -> None:
    assert not calibration.record("upscale", "m", 2, 0.59, 5, 10.0)
    assert calibration.cost("upscale", "m", 2, 0.59) is None
    assert calibration.record("upscale", "m", 2, 0.5, 100, 50.0)      # 1.0 s per MP-frame
    assert calibration.cost("upscale", "m", 2, 0.5) == pytest.approx(1.0)
    calibration.record("upscale", "m", 2, 0.5, 100, 150.0)            # 3.0 -> blend 2.0
    assert calibration.cost("upscale", "m", 2, 0.5) == pytest.approx(2.0)


def test_cost_uses_nearest_bucket_within_factor() -> None:
    calibration.record("upscale", "m", 2, 0.5, 100, 50.0)
    assert calibration.cost("upscale", "m", 2, 0.8) == pytest.approx(1.0)
    assert calibration.cost("upscale", "m", 2, 2.0) is None            # 4x away
    assert calibration.cost("upscale", "m", 4, 0.5) is None            # other scale


def test_record_keeps_benchmark_and_plan_note_text() -> None:
    calibration.save_benchmark({"rife": {"threads": "1:1:1"}}, "gpu")
    calibration.record("upscale", "m", 2, 0.5, 100, 50.0)
    assert calibration.load()["benchmark"]["rife"]["threads"] == "1:1:1"
    assert calibration.plan_note([]) is None
    assert "calibrada" in (calibration.plan_note([True, True]) or "")
    assert "benchmark" in (calibration.plan_note([True, False]) or "")


# --- stages -----------------------------------------------------------------
def test_upscale_weight_falls_back_then_uses_measurement() -> None:
    stage, options = upscale.UpscaleStage(), Options(mode="ai", model="fast")
    info = video(100)
    default = stage.weight(info, options)
    assert not stage.is_calibrated(info, options)
    calibration.record("upscale", "realesr-animevideov3", 2, 576 * 1024 / 1e6, 100, 30.0)
    assert stage.is_calibrated(info, options)
    assert stage.weight(info, options) == pytest.approx(30.0, rel=1e-3)
    assert default != 30.0


def test_upscale_command_reads_calibrated_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(upscale.tools, "find", lambda name: Path(name))
    monkeypatch.setattr(upscale.tools, "models_dir", lambda name: Path(name))
    spec = upscale.MODELS["fast"]
    cmd = [str(c) for c in upscale.realesrgan_cmd(Path("a"), Path("b"), spec, 2)]
    assert cmd[cmd.index("-j") + 1] == "1:2:2" and cmd[cmd.index("-t") + 1] == "0"
    calibration.save_benchmark({"realesrgan": {"threads": "2:2:2", "tile": "256",
                                               "model": spec.name}}, "gpu")
    cmd = [str(c) for c in upscale.realesrgan_cmd(Path("a"), Path("b"), spec, 2)]
    assert cmd[cmd.index("-j") + 1] == "2:2:2" and cmd[cmd.index("-t") + 1] == "256"


def test_interpolate_reads_threads_and_measured_cost(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(interpolate.tools, "find", lambda name: Path(name))
    monkeypatch.setattr(interpolate.tools, "models_dir", lambda name: Path(name))
    assert interpolate.rife_cmd(Path("a"), Path("b"), 10)[-1] == "1:2:2"
    calibration.save_benchmark({"rife": {"threads": "2:4:2"}}, "gpu")
    assert interpolate.rife_cmd(Path("a"), Path("b"), 10)[-1] == "2:4:2"
    stage, options, info = interpolate.InterpolateStage(), Options(fps=60), video(300)
    assert not stage.is_calibrated(info, options)
    calibration.record("interpolate", interpolate.MODEL, 1, 576 * 1024 / 1e6, 600, 120.0)
    assert stage.is_calibrated(info, options)
    assert stage.weight(info, options) == pytest.approx(120.0, rel=1e-3)


# --- benchmark selection ----------------------------------------------------
def fake(speeds: dict[tuple[str, str], float | None]) -> benchmark.Measure:
    return lambda config: speeds.get((config.threads, config.tile), 1.0)


def test_search_two_phases_and_choice() -> None:
    speeds = {("1:2:2", "0"): 1.0, ("1:2:2", "256"): 1.5, ("2:2:2", "256"): 2.0}
    trials = benchmark.search(fake(speeds), DEFAULT, ("0", "256"), ("1:2:2", "2:2:2"), False)
    assert [(t.config.threads, t.config.tile) for t in trials] == [
        ("1:2:2", "0"), ("1:2:2", "256"), ("2:2:2", "256")]
    chosen = benchmark.choose(trials, DEFAULT)
    assert chosen.config == GpuConfig("2:2:2", "256")
    assert benchmark.gain(chosen, trials, DEFAULT) == pytest.approx(2.0)


def test_full_search_tries_every_pair() -> None:
    trials = benchmark.search(fake({}), DEFAULT, ("0", "128"), ("1:2:2", "2:2:2"), True)
    assert len(trials) == 4


def test_default_wins_within_noise_and_failures_are_skipped() -> None:
    trials = [Trial(DEFAULT, 1.0), Trial(GpuConfig("2:2:2", "0"), 1.05)]
    assert benchmark.choose(trials, DEFAULT).config == DEFAULT
    trials = [Trial(DEFAULT, None), Trial(GpuConfig("2:2:2", "0"), 1.05),
              Trial(GpuConfig("1:1:1", "0"), None)]
    assert benchmark.choose(trials, DEFAULT).config == GpuConfig("2:2:2", "0")
    assert benchmark.choose([Trial(DEFAULT, None)], DEFAULT).fps is None


# --- CLI --------------------------------------------------------------------
def test_cli_benchmark_missing_video(tmp_path: Path) -> None:
    assert cli._benchmark([str(tmp_path / "nope.mp4")], Console()) == cli.EXIT_USAGE


def test_confirm_averages_and_can_overturn_a_lucky_winner() -> None:
    lucky = GpuConfig("1:2:2", "512")
    trials = [Trial(DEFAULT, 0.67), Trial(lucky, 0.83)]
    second = {DEFAULT: 1.04, lucky: 0.9}
    refreshed = benchmark.confirm(lambda config: second[config], trials, DEFAULT)
    assert benchmark.choose(refreshed, DEFAULT).config == DEFAULT
    steady = benchmark.confirm(lambda config: 1.0, [Trial(DEFAULT, 1.0)], DEFAULT)
    assert steady == [Trial(DEFAULT, 1.0)]


def test_interpolate_calibration_accounts_for_the_ai_scale() -> None:
    stage, info = interpolate.InterpolateStage(), video(300)
    ai = Options(mode="ai", model="fast", scale=2, fps=60)
    calibration.record("interpolate", interpolate.MODEL, 1, 576 * 1024 * 4 / 1e6, 600, 120.0)
    assert stage.is_calibrated(info, ai)
    assert not stage.is_calibrated(info, Options(fps=60))


def test_dry_run_note_reports_calibrated_or_default(capsys: pytest.CaptureFixture[str]) -> None:
    from enhancer import runner

    class Stage:
        def __init__(self, flag: bool) -> None:
            self.flag = flag

        def is_calibrated(self, info: object, options: object) -> bool:
            return self.flag

    class Item:
        runs, info = True, object()

        def __init__(self, flag: bool) -> None:
            self.stages = (Stage(flag),)

    console = Console(width=200)
    with console.capture() as out:
        runner._print_calibration_note(console, [Item(False)], Options())  # type: ignore[list-item]
    assert "benchmark" in out.get()
    with console.capture() as out:
        runner._print_calibration_note(console, [Item(True)], Options())  # type: ignore[list-item]
    assert "calibrada" in out.get()
    with console.capture() as out:
        runner._print_calibration_note(console, [], Options())
    assert out.get() == ""
