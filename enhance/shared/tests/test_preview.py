"""Previews (real ffmpeg) and the interactive choice."""
from __future__ import annotations

import shutil
import subprocess
import threading
import time

import pytest
from rich.console import Console

from enhance_shared import preview, tools, vulkan
from enhance_shared.debug import Debug
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, Grade, load_filters
from enhance_shared.grading.schema import Basic
from enhance_shared.probe import probe
from tests.conftest import needs_ffmpeg

FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters
QUIET = Console(file=open("/dev/null", "w"))


@pytest.fixture(autouse=True)
def cpu_only(monkeypatch):
    monkeypatch.setattr(vulkan, "available", lambda: False)


@needs_ffmpeg
def test_file_input_creates_folders_next_to_the_video(tmp_path, video_progressive):
    movie = tmp_path / "clip.mp4"
    shutil.copyfile(video_progressive, movie)
    folder = preview.generate(movie, tmp_path / "out", FILTERS, console=QUIET)
    assert folder == tmp_path / "filtros"
    assert len(FILTERS) >= 24
    assert list(FILTERS)[0] == "normal" and list(FILTERS)[-3:] == [
        "bn-clasico", "bn-contraste", "bn-dramatico"]
    for name in FILTERS:
        assert sorted(p.name for p in (folder / name).iterdir()) == ["1.jpg", "2.jpg", "3.jpg"]
    assert not (tmp_path / "out").exists()
    page = (folder / "index.html").read_text(encoding="utf-8")
    assert page.count('class="cell') == len(FILTERS) * 3 and 'src="invierno/2.jpg"' in page


@needs_ffmpeg
def test_folder_input_uses_output_and_leaves_the_input_alone(tmp_path, video_progressive,
                                                             image_png):
    src = tmp_path / "in"
    src.mkdir()
    shutil.copyfile(video_progressive, src / "a.mp4")
    shutil.copyfile(image_png, src / "b.png")
    before = sorted(p.name for p in src.iterdir())
    folder = preview.generate(src, tmp_path / "out", {"normal": FILTERS["normal"]}, console=QUIET)
    assert folder == tmp_path / "out" / "filtros"
    assert (folder / "normal" / "3.jpg").is_file()
    assert sorted(p.name for p in src.iterdir()) == before


@needs_ffmpeg
def test_rerun_replaces_images_and_photo_input_works(tmp_path, image_png):
    photo = tmp_path / "p.png"
    shutil.copyfile(image_png, photo)
    grades = {"a": Grade(name="a", basico=Basic(sombras=20))}
    folder = preview.generate(photo, tmp_path / "o", grades, console=QUIET)
    first = (folder / "a" / "1.jpg").stat().st_mtime_ns
    preview.generate(photo, tmp_path / "o", grades, console=QUIET)
    assert (folder / "a" / "1.jpg").stat().st_mtime_ns >= first


def answers(*texts):
    queue = iter(texts)
    return lambda prompt: next(queue)


GRADES = {"normal": Grade(name="normal"), "cine": Grade(name="cine"),
          "invierno": Grade(name="invierno")}


@pytest.mark.parametrize("typed, expected", [
    (("",), "normal"), (("3",), "invierno"), (("cine",), "cine"), (("1",), "normal"),
    (("9", "x", "2"), "cine"), (("0", ""), "normal"),
])
def test_choose(typed, expected, tmp_path):
    assert preview.choose(GRADES, tmp_path, QUIET, answers(*typed)) == expected


def test_invalid_answer_prints_a_warning_and_asks_again(tmp_path, capsys):
    console = Console()
    assert preview.choose(GRADES, tmp_path, console, answers("zzz", "cine")) == "cine"
    assert "no es un filtro válido" in capsys.readouterr().out


@needs_ffmpeg
def test_generate_fills_the_recommendations_and_marks_the_page(tmp_path, image_png):
    photo = tmp_path / "p.png"
    shutil.copyfile(image_png, photo)
    grades = {name: Grade(name=name) for name in
              ("normal", "natural", "documental", "vivido", "comercial", "invierno", "luminoso")}
    recommended: dict[str, str] = {}
    folder = preview.generate(photo, tmp_path / "o", grades, console=QUIET,
                              recommended=recommended)
    assert len(recommended) == 3 and set(recommended) <= set(grades) - {"normal"}
    assert "★ Recomendados" in (folder / "index.html").read_text(encoding="utf-8")


def test_choose_shows_recommendations_and_enter_is_still_normal(tmp_path, capsys):
    chosen = preview.choose(GRADES, tmp_path, Console(), answers(""),
                            recommended={"invierno": "tinte cálido de luz interior"})
    assert chosen == "normal"
    assert "★ recomendado — tinte cálido de luz interior" in capsys.readouterr().out


@needs_ffmpeg
def test_generate_renders_in_parallel_at_960_and_records_it(tmp_path, image_png):
    photo = tmp_path / "big.png"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "testsrc=size=1600x900",
                    "-frames:v", "1", str(photo)], check=True)
    grades = {name: Grade(name=name) for name in ("a", "b", "c")}
    debug = Debug()
    folder = preview.generate(photo, tmp_path / "o", grades, console=QUIET, debug=debug)
    assert probe(folder / "c" / "3.jpg").width == preview.PAGE_SIDE
    assert debug.last("arranque", "vistas_en_paralelo") == preview.workers()
    assert debug.last("arranque", "vistas_s") > 0


def test_render_runs_concurrently_but_gpu_filters_one_at_a_time(monkeypatch):
    monkeypatch.setattr(preview, "workers", lambda: 4)
    lock, running, peak = threading.Lock(), {}, {}

    def fake(cmd, *, cancel, low_priority):
        assert low_priority
        kind = cmd[0]
        with lock:
            running[kind] = running.get(kind, 0) + 1
            peak[kind] = max(peak.get(kind, 0), running[kind])
        time.sleep(0.05)
        with lock:
            running[kind] -= 1

    monkeypatch.setattr(tools, "run", fake)
    preview._render([(["cpu"], False)] * 8 + [(["gpu"], True)] * 4, threading.Event())
    assert peak["cpu"] > 1 and peak["gpu"] == 1


def test_render_stops_at_the_first_failure(monkeypatch):
    monkeypatch.setattr(preview, "workers", lambda: 1)
    ran = []

    def fake(cmd, *, cancel, low_priority):
        ran.append(cmd)
        raise tools.ToolFailed("boom")

    monkeypatch.setattr(tools, "run", fake)
    with pytest.raises(tools.ToolFailed):
        preview._render([(["x"], False)] * 20, threading.Event())
    assert len(ran) < 20
