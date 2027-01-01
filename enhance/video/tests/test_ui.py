from pathlib import Path

from rich.console import Console

from enhancer.ui import LiveScreen, PlainLog, Summary, clock


def render(screen: LiveScreen) -> str:
    console = Console(record=True, width=100, height=40, file=open("/dev/null", "w"))
    console.print(screen.render())
    return console.export_text()


def test_live_screen_shows_all_labels_and_state():
    screen = LiveScreen(Console(file=open("/dev/null", "w"), width=100), total=4)
    screen.active["clip.mp4"] = ("mejorando", 0.5)
    screen.finish_file("a.mp4", "done", "")
    screen.finish_file("foto.jpg", "skipped", "las fotos solo se mejoran con --mode ai")
    screen.finish_file("b.mp4", "failed", "boom")
    screen.progress(0.5, 125)
    text = render(screen)
    for label in ("PROGRESO", "LISTOS", "FALTAN", "TIEMPO", "EN PROCESO", "COMPLETADOS"):
        assert label in text
    assert "50%" in text and "2m" in text
    assert "clip.mp4" in text and "mejorando" in text and "50%" in text
    assert "las fotos solo se mejoran con --mode ai" in text and "boom" in text


def test_recent_list_shows_latest_first():
    screen = LiveScreen(Console(file=open("/dev/null", "w")), total=2)
    screen.finish_file("first.mp4", "done", "")
    screen.finish_file("second.mp4", "done", "")
    text = render(screen)
    assert text.index("second.mp4") < text.index("first.mp4")


def test_plain_log_has_one_line_per_event_without_control_codes():
    console = Console(record=True, force_terminal=False, width=200)
    log = PlainLog(console)
    with console.capture() as capture:
        log.start_file("a.mp4")
        log.finish_file("a.mp4", "done", "")
        log.finish_file("b.mp4", "failed", "boom")
        log.close(Summary(1, 0, 1, False, 12.0, Path("/x/enhance.log")))
    out = capture.get()
    assert "\x1b" not in out
    lines = out.splitlines()
    assert lines[:3] == ["inicio: a.mp4", "listo: a.mp4", "falló: b.mp4 (boom)"]
    assert any("enhance.log" in line for line in lines)
    assert any("failed.md" in line for line in lines)


def test_cancelled_summary_says_progress_saved():
    console = Console(force_terminal=False, width=200)
    with console.capture() as capture:
        PlainLog(console).close(Summary(0, 0, 0, True, 1.0, None))
    assert "avance guardado" in capture.get()


def test_clock_formats():
    assert [clock(None), clock(30), clock(90), clock(3900)] == ["-", "30s", "2m", "1h05"]


def _report(name="clip.mp4", status="done", **extra):
    from enhancer.ui import FileReport

    base = dict(mode="ai · realesr-animevideov3 x2", device="GPU (Vulkan)", filter="pelicula-fria",
                before="480x864", after="960x1728", size_before=1_043_000, size_after=7_550_000,
                bitrate_before=0.94e6, bitrate_after=6.8e6, seconds=128.0,
                steps={"IA": 103.0, "codificar": 22.0, "extraer": 2.0}, estimated=180.0,
                result_path=Path("/out/enhanced/clip.mp4"),
                log_path=Path("/out/enhanced/clip.log"))
    return FileReport(name, status, **{**base, **extra})


def test_final_summary_of_one_file_has_everything_in_plain_and_rich():
    summary = Summary(1, 0, 0, False, 150.0, Path("/out/enhanced/enhance.log"),
                      files=(_report(reused="1–2"),), preview_seconds=20.0, choose_seconds=45.0)
    plain = Console(force_terminal=False, width=120)
    with plain.capture() as capture:
        PlainLog(plain).close(summary)
    text = capture.get()
    assert "\x1b" not in text
    rich = Console(record=True, width=120, file=open("/dev/null", "w"))
    LiveScreen(rich, 1).close(summary)
    rich_text = rich.export_text()
    for out in (text, rich_text):
        for needle in ("ai · realesr-animevideov3 x2", "GPU (Vulkan)", "pelicula-fria",
                       "480x864 → 960x1728", "1018.6 KB → 7.2 MB", "0.94 → 6.80 Mb/s",
                       "2m08s", "estimado 3m00s", "real/estimado 0.71", "IA", "81 %",
                       "1–2 reutilizados", "/out/enhanced/clip.mp4", "/out/enhanced/clip.log",
                       "vistas previas", "20 s", "elección del filtro (aparte)", "45 s"):
            assert needle in out, needle


def test_final_summary_of_many_files_is_a_table_with_totals():
    files = (_report("a.mp4"), _report("b.mp4", seconds=60.0, size_after=3_000_000),
             _report("c.mp4", "failed", detail="boom", before="320x240", seconds=0.0),
             _report("d.jpg", "skipped", detail="ya estaba hecho", before="10x10"))
    summary = Summary(2, 1, 1, False, 200.0, Path("/o/enhance.log"), files=files)
    console = Console(force_terminal=False, width=120)
    with console.capture() as capture:
        PlainLog(console).close(summary)
    text = capture.get()
    assert "estado" in text and "archivo" in text and "resolución" in text
    for name in ("a.mp4", "b.mp4", "c.mp4", "d.jpg"):
        assert name in text
    assert "falló" in text and "saltado" in text and "480x864 → 960x1728" in text
    assert "3m08s procesando" in text           # totals: 128 s + 60 s of the done files
    assert "Modo" not in text                   # per-file blocks only for a single file


def test_precise_clock():
    from enhancer.ui import precise

    assert (precise(45.2), precise(128), precise(3912)) == ("45 s", "2m08s", "1h05m12s")


def test_final_summary_shows_the_stabilization_line():
    text = "fuerte · zoom 6,2 %, movimiento corregido medio 3,0 px (máx 12,4 px)"
    summary = Summary(1, 0, 0, False, 10.0, None, files=(_report(stabilization=text),))
    console = Console(force_terminal=False, width=140)
    with console.capture() as capture:
        PlainLog(console).close(summary)
    assert "Estabilización" in capture.get() and "zoom 6,2 %" in capture.get()
    plain = Summary(1, 0, 0, False, 10.0, None, files=(_report(),))
    with console.capture() as capture:
        PlainLog(console).close(plain)
    assert "Estabilización" not in capture.get()
