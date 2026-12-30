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
