import re

import pytest
from rich.console import Console

from enhancer.stages.base import Progress
from enhancer.ui import FileMeta, LiveScreen, PlainLog, SpeedMeter, remaining_text, speed_text

AI_STEPS = ("extraer cuadros", "escalar con IA", "armar tramo", "unir tramos y audio")


class FakeClock:
    def __init__(self) -> None:
        self.now = 100.0

    def __call__(self) -> float:
        return self.now


def render(screen: LiveScreen) -> str:
    """Rendered panel with runs of spaces collapsed, so assertions ignore column padding."""
    console = Console(record=True, width=100, height=40, file=open("/dev/null", "w"))
    console.print(screen.render())
    return re.sub(r" +", " ", console.export_text())


def screen_for(meta: FileMeta) -> tuple[LiveScreen, FakeClock]:
    clock = FakeClock()
    screen = LiveScreen(Console(file=open("/dev/null", "w"), width=100), 1, clock)
    screen.start_file("video.mp4", meta)
    return screen, clock


def ai_event(step, done, total, chunk=(2, 5), fraction=0.3, span=(10.0, 20.0)):
    return Progress(step, fraction, chunk=chunk, chunk_span=span, done=done, total=total)


# --- speed (3.1) ---------------------------------------------------------------------------
def test_speed_is_calculating_until_there_is_data():
    meter = SpeedMeter()
    assert meter.rate() is None and meter.remaining(0, 300) is None
    meter.add(0, 0.0)
    assert meter.rate() is None
    meter.add(0, 3.0)                       # no unit completed yet
    assert meter.rate() is None
    assert speed_text(None, "cuadros") == "calculando…" == remaining_text(None)


def test_speed_and_remaining_from_recent_progress():
    meter = SpeedMeter()
    for second in range(0, 6):
        meter.add(second * 5, float(second))
    assert meter.rate() == pytest.approx(5.0)
    assert meter.remaining(25, 300) == pytest.approx(55.0)
    assert speed_text(5.0, "cuadros") == "5,0 cuadros/s"
    assert speed_text(1.84, "s") == "1,8× tiempo real"


def test_window_forgets_old_speed():
    meter = SpeedMeter(window=10.0)
    for second in range(0, 11):
        meter.add(second * 10, float(second))           # fast: 10 per second
    for second in range(11, 31):
        meter.add(100 + (second - 10) * 1, float(second))   # slow: 1 per second
    assert meter.rate() == pytest.approx(1.0)


# --- panel (3.2) ---------------------------------------------------------------------------
def test_panel_for_ai_shows_chunk_steps_speed_and_global():
    meta = FileMeta("640x360", "1280x720", "ai · realesr-animevideov3 x2", "GPU (Vulkan)",
                    frames=1200, steps=AI_STEPS)
    screen, clock = screen_for(meta)
    screen.report("video.mp4", ai_event("extraer cuadros", 300, 300, fraction=0.2))
    for index in range(6):
        clock.now += 1.0
        screen.report("video.mp4", ai_event("escalar con IA", 120 + index * 5, 300))
    text = render(screen)
    for expected in ("640x360 → 1280x720", "realesr-animevideov3 x2", "GPU (Vulkan)",
                     "Tramo 2 de 5 (0:10 – 0:20)", "✔ extraer cuadros", "300 cuadros",
                     "cuadro 145 / 300", "5,0 cuadros/s", "quedan 31s", "armar tramo",
                     "tramos 1 de 5 hechos", "cuadros 360 / 1200"):
        assert expected in text, expected


def test_panel_shows_calculating_at_step_start():
    screen, _ = screen_for(FileMeta("a", "b", "ai", "GPU (Vulkan)", steps=AI_STEPS))
    screen.report("video.mp4", ai_event("escalar con IA", 0, 300))
    assert text_has(screen, "calculando…")


def text_has(screen, needle):
    return needle in render(screen)


def test_panel_for_clean_shows_pass_seconds_and_real_time_multiple():
    meta = FileMeta("640x360", "640x360", "clean · medium + estabilizar normal", "CPU",
                    steps=("analizando movimiento", "limpiando"))
    screen, clock = screen_for(meta)
    screen.report("video.mp4", Progress("analizando movimiento", 0.4, unit="s", done=30.0,
                                        total=30.0))
    for index in range(1, 6):
        clock.now += 1.0
        screen.report("video.mp4", Progress("limpiando", 0.5, unit="s", done=index * 1.8,
                                            total=30.0))
    text = render(screen)
    assert "✔ analizando movimiento" in text and "CPU" in text
    assert "9 s / 30 s" in text and "1,8× tiempo real" in text
    assert "Tramo" not in text and "cuadros /" not in text


def test_panel_for_photo_has_no_chunks_or_frames():
    screen, _ = screen_for(FileMeta("64x48", "128x96", "ai · realesr-animevideov3 x2",
                                    "GPU (Vulkan)"))
    screen.report("video.mp4", Progress("orientar imagen", None))
    screen.report("video.mp4", Progress("escalar con IA", None))
    text = render(screen)
    assert "64x48 → 128x96" in text and "escalar con IA" in text and "✔ orientar imagen" in text
    assert "Tramo" not in text and "cuadros" not in text


def test_next_chunk_resets_steps():
    screen, _ = screen_for(FileMeta("a", "b", "ai", "GPU", frames=100, steps=AI_STEPS))
    screen.report("video.mp4", ai_event("armar tramo", 10, 10, chunk=(1, 5), span=(0.0, 10.0)))
    screen.report("video.mp4", ai_event("extraer cuadros", 0, 300))
    text = render(screen)
    assert "Tramo 2 de 5" in text and "✔ armar tramo" not in text


def test_note_becomes_the_screen_message():
    screen, _ = screen_for(FileMeta())
    screen.report("video.mp4", Progress("escalar con IA", None, note="factor reducido a x2"))
    assert "factor reducido a x2" in render(screen)


def test_plain_log_prints_one_line_per_step_change_not_per_frame():
    console = Console(force_terminal=False, width=200)
    log = PlainLog(console)
    with console.capture() as capture:
        log.start_file("v.mp4")
        for chunk in (1, 2):
            log.report("v.mp4", ai_event("extraer cuadros", 0, 300, chunk=(chunk, 5)))
            for done in range(0, 301, 10):
                log.report("v.mp4", ai_event("escalar con IA", done, 300, chunk=(chunk, 5)))
        log.report("v.mp4", Progress("escalar con IA", None, note="aviso"))
    lines = capture.get().splitlines()
    assert "\x1b" not in "".join(lines)
    assert "tramo 2/5 · escalar con IA · 300 cuadros" in lines
    assert len(lines) == 1 + 4 + 1
