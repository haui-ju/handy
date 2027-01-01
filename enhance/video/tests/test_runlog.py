from datetime import datetime

import pytest

from enhance_shared.probe import MediaInfo
from enhancer import runlog
from enhancer.options import Options
from enhancer.runlog import MediaFacts, Outcome, RunLog
from enhancer.stages.base import Progress


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def event(step, done, total, chunk=(1, 2), span=(0.0, 10.0), unit="cuadros"):
    return Progress(step, 0.5, chunk=chunk, chunk_span=span, done=done, total=total, unit=unit)


def outcome(**kw):
    base = dict(status="listo", detail="", estimated=100.0, peak_disk=3 * 1024**3,
                before=MediaFacts(640, 360, 12_000_000, 4.0e6),
                after=MediaFacts(1280, 720, 80_000_000, 27.0e6), frames=600, duration=20.0)
    return Outcome(**{**base, **kw})


@pytest.fixture
def log(tmp_path):
    clock = Clock()
    result = RunLog(tmp_path / "v.log", clock=clock, wall=lambda: datetime(2026, 1, 2, 3, 4, 5))
    result.begin(["cabecera"])
    return result, clock


def simulate_chunk(log, clock, chunk=(1, 2), ia=60.0):
    log.progress(event("extraer cuadros", 0, 300, chunk))
    clock.now += 5
    log.progress(event("extraer cuadros", 300, 300, chunk))
    log.progress(event("escalar con IA", 0, 300, chunk))
    clock.now += ia
    log.progress(event("escalar con IA", 300, 300, chunk))
    log.progress(event("armar tramo", 0, 300, chunk))
    clock.now += 10
    log.progress(event("armar tramo", 300, 300, chunk))


def test_step_lines_have_duration_units_and_speed(log, tmp_path):
    runlog_, clock = log
    simulate_chunk(runlog_, clock)
    clock.now += 2
    runlog_.finish(outcome())
    text = (tmp_path / "v.log").read_text()
    assert ("tramo 1/2 (0:00–0:10) · extraer cuadros · 5.0 s (inicio 03:04:05) · 300 cuadros"
            " · 60.00 cuadros/s") in text
    assert "escalar con IA · 60.0 s (inicio 03:04:05) · 300 cuadros · 5.00 cuadros/s" in text
    assert "armar tramo · 12.0 s" in text and "cuadros/s" in text


def test_breakdown_sums_to_100_percent_and_ia_dominates(log, tmp_path):
    runlog_, clock = log
    simulate_chunk(runlog_, clock)
    clock.now += 3
    runlog_.finish(outcome())
    text = (tmp_path / "v.log").read_text()
    rows = [line for line in text.splitlines() if line.endswith(" %") and line.startswith("  ")]
    assert sum(float(line.split()[-2]) for line in rows) == pytest.approx(100.0, abs=0.2)
    assert rows[0].split()[0] == "IA"
    assert "velocidad efectiva (IA): 5.00 cuadros/s" in text
    assert "estimado: 100 s · real: 78 s" in text
    assert "pico de disco de trabajo: 3.0 GB" in text
    assert "antes:   640x360 · 11.4 MB · 4.00 Mb/s" in text
    assert "después: 1280x720" in text


def test_clean_units_are_seconds_with_real_time_multiple(log, tmp_path):
    runlog_, clock = log
    runlog_.progress(Progress("limpiando", 0.5, unit="s", done=0.0, total=20.0))
    clock.now += 10
    runlog_.progress(Progress("limpiando", 1.0, unit="s", done=20.0, total=20.0))
    runlog_.finish(outcome())
    text = (tmp_path / "v.log").read_text()
    assert "limpiando · 10.0 s (inicio 03:04:05) · 20 s · 2.00 × tiempo real" in text
    assert "limpiar" in text


def test_commands_are_logged_and_failures_keep_the_stderr_tail(log, tmp_path):
    runlog_, _ = log
    runlog_.command(["ffmpeg", "-i", "a.mp4"], 3.21, 0, "")
    runlog_.command(["realesrgan", "-i", "x"], 1.0, 1, "no vulkan\nout of memory")
    runlog_.finish(outcome(status="falló", detail="Real-ESRGAN falló"))
    text = (tmp_path / "v.log").read_text()
    assert "$ ffmpeg -i a.mp4  (3.2 s, código 0)" in text
    assert "$ realesrgan -i x  (1.0 s, código 1)" in text
    assert "| out of memory" in text
    assert "resultado: falló · Real-ESRGAN falló" in text


def test_notes_are_logged_immediately(log, tmp_path):
    runlog_, _ = log
    runlog_.progress(Progress("escalar con IA", None, note="factor reducido a x2"))
    runlog_.close()
    assert "aviso: factor reducido a x2" in (tmp_path / "v.log").read_text()


def test_resumed_run_appends_under_a_marker_and_fresh_run_overwrites(tmp_path):
    path = tmp_path / "v.log"
    first = RunLog(path)
    first.begin(["primera corrida"])
    first.close()
    second = RunLog(path)
    second.begin(["segunda corrida"], resumed=True)
    second.close()
    text = path.read_text()
    assert "primera corrida" in text and runlog.RESUME_MARK in text
    assert text.index("primera") < text.index(runlog.RESUME_MARK) < text.index("segunda")
    RunLog(path).begin(["otra"], resumed=False)
    assert "primera" not in path.read_text()


def test_header_has_environment_options_command_and_media(monkeypatch):
    monkeypatch.setattr(runlog.doctor, "ffmpeg_version", lambda: "ffmpeg version 7.1")
    monkeypatch.setattr(runlog.doctor, "gpu_names", lambda: "Intel Arc")
    monkeypatch.setattr(runlog, "_git_commit", lambda: "commit abc1234")
    monkeypatch.setattr(runlog.tools, "find", lambda name: f"/vendor/bin/{name}")
    options = Options(mode="ai", model="fast", scale=2, log=True)
    env = runlog.environment_lines(["upscale", "interpolate"], options)
    info = MediaInfo("video", 640, 360, 20.0, 30.0, 600, False, True, "aac", 90)
    lines = runlog.header_lines(["enhance.py", "in", "out", "--log"], options, info,
                                MediaFacts(640, 360, 1000, 400.0), env, datetime(2026, 1, 1))
    text = "\n".join(lines)
    for key in ("comando: enhance.py in out --log", "mode=ai", "enhance: commit abc1234",
                "python:", "ffmpeg: ffmpeg version 7.1", "realesrgan: /vendor/bin/realesrgan",
                "realesr-animevideov3", "rife:", "gpu: Intel Arc", "original: video 640x360",
                "30.000 fps", "audio aac", "rotación 90°", "entrelazado no", "bitrate"):
        assert key in text, key


def test_a_failing_probe_becomes_text_not_an_exception(monkeypatch):
    def boom() -> str:
        raise RuntimeError("sin ffmpeg")

    monkeypatch.setattr(runlog.doctor, "ffmpeg_version", boom)
    monkeypatch.setattr(runlog, "_git_commit", boom)
    lines = runlog.environment_lines([], Options())
    assert any("ffmpeg: no disponible (sin ffmpeg)" in line for line in lines)


def test_header_shows_only_options_of_the_mode_plus_filter_and_hash():
    from enhance_shared.grading import Grade, fingerprint
    from enhance_shared.grading.schema import Basic

    grade = Grade(name="pelicula-fria", basico=Basic(contraste=10))
    ai = runlog.options_lines(Options(mode="ai", filter_name="pelicula-fria", filter_grade=grade))
    text = "\n".join(ai)
    assert "filtro: pelicula-fria" in text and fingerprint(grade) in text
    assert "preset" not in text and "stabilize" not in text and "scale=2" in text
    clean = "\n".join(runlog.options_lines(Options(mode="clean", fps=60)))
    assert "preset=medium" in clean and "scale" not in clean and "model" not in clean
    assert "fps=60" in clean and "filtro" not in clean


def test_resume_is_marked_even_when_the_earlier_run_left_no_log(tmp_path):
    path = tmp_path / "v.log"
    RunLog(path).begin(["corrida con avance previo"], resumed=True)
    assert runlog.RESUME_MARK in path.read_text()
    assert "no dejó registro" in path.read_text()


def test_step_timer_works_without_a_log():
    clock = Clock()
    timer = runlog.StepTimer(clock)
    timer.progress(event("extraer cuadros", 0, 10))
    clock.now += 2
    timer.progress(Progress("escalar con IA", None, note="aviso"))
    timer.progress(event("escalar con IA", 0, 10))
    clock.now += 30
    kinds = timer.result(32.0)
    assert kinds == {"extraer": 2.0, "IA": 30.0}


def test_motion_stats_in_summary_and_header_shows_strength(log):
    from enhancer.stabilize import STEP_RESULT, MotionStats
    result, clock = log
    result.progress(Progress(STEP_RESULT, None, motion=MotionStats(300, 3.04, 12.4, 6.2)))
    result.finish(outcome())
    text = result.path.read_text()
    assert "estabilización: zoom 6,2 %, movimiento corregido medio 3,0 px (máx 12,4 px)" in text
    assert "analizar" not in text          # the result event is not a timed step
    assert "estabilizar=fuerte" in "\n".join(runlog.options_lines(
        Options(mode="ai", stabilize="fuerte")))
    assert "estabilizar=no" in "\n".join(runlog.options_lines(Options()))


def test_no_stabilization_line_without_stats(log):
    result, _ = log
    result.finish(outcome())
    assert "estabilización:" not in result.path.read_text()


def test_options_lines_show_the_encoder_used():
    from enhancer import encode
    cpu = "\n".join(runlog.options_lines(Options()))
    assert "codificador: libx265 (CPU) (pedido: auto)" in cpu
    encode._availability["hw"] = True
    hw = "\n".join(runlog.options_lines(Options(crf=18)))
    assert "codificador: hevc_vaapi (hardware) (pedido: auto) · qp=22" in hw
