"""Previews (real ffmpeg) and the interactive choice."""
from __future__ import annotations

import shutil

import pytest
from rich.console import Console

from enhancer import preview, vulkan
from enhancer.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, Grade, load_filters
from enhancer.grading.schema import Basic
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
    assert page.count('class="cell"') == len(FILTERS) * 3 and 'src="invierno/2.jpg"' in page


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
