"""The single list of valid input formats."""
from __future__ import annotations

from pathlib import Path

import pytest

from enhance_shared.formats import IMAGE_FORMATS, VIDEO_FORMATS
from enhance_shared.media import kind_of, list_files, list_media


@pytest.mark.parametrize("formats", [VIDEO_FORMATS, IMAGE_FORMATS])
def test_lists_load_without_duplicates_and_with_comments(formats):
    assert formats
    normalized = [extension.lower() for extension in formats]
    assert len(normalized) == len(set(normalized))
    assert all(e.startswith(".") and e == e.lower() for e in formats)
    assert all(note.strip() for note in formats.values())


def test_no_extension_is_both_video_and_image():
    assert not set(VIDEO_FORMATS) & set(IMAGE_FORMATS)


def test_kind_is_case_insensitive():
    assert kind_of(Path("a.MP4")) == "video"
    assert kind_of(Path("a.JpG")) == "image"
    assert kind_of(Path("a.txt")) is None


def test_list_media_skips_hidden_and_output(tmp_path):
    for name in ("b.mp4", "a.jpg", "notes.txt", ".oculto.mp4", "sub/d.png", "out/e.mp4"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.touch()
    found = list_media(tmp_path, tmp_path / "out")
    assert [(p.relative_to(tmp_path).as_posix(), kind) for p, kind in found] == [
        ("a.jpg", "image"), ("b.mp4", "video"), ("sub/d.png", "image")]


def test_list_files_reads_one_level_of_the_given_formats(tmp_path):
    for name in ("b.PNG", "a.jpg", "clip.mp4", ".oculta.jpg", "sub/c.jpg", "d.jpg/e.jpg"):
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.touch()
    assert [p.name for p in list_files(tmp_path, IMAGE_FORMATS)] == ["a.jpg", "b.PNG"]
    assert list_files(tmp_path / "clip.mp4", IMAGE_FORMATS) == []
    assert list_files(tmp_path / "clip.mp4", VIDEO_FORMATS) == [tmp_path / "clip.mp4"]
