from pathlib import Path

from enhancer.discovery import discover
from tests.fakes import FakeStage


def touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")


def rels(jobs):
    return [j.rel for j in jobs]


def test_mixed_folder_keeps_only_first_level_videos(tmp_path):
    src = tmp_path / "in"
    touch(src, "b.mp4", "a.MOV", "foto.jpg", "otra.PNG", "notas.txt", "sub/c.mp4",
          "x.mp4/d.mp4")
    jobs = discover(src, tmp_path / "out", [FakeStage()])
    assert rels(jobs) == ["a.MOV", "b.mp4"]
    assert {j.kind for j in jobs} == {"video"}


def test_hidden_files_ignored(tmp_path):
    src = tmp_path / "in"
    touch(src, ".clip.mp4", "ok.MKV")
    assert rels(discover(src, tmp_path / "out", [FakeStage()])) == ["ok.MKV"]


def test_single_file_input(tmp_path):
    touch(tmp_path, "clip.mov", "other.mp4")
    jobs = discover(tmp_path / "clip.mov", tmp_path / "out", [FakeStage()])
    assert rels(jobs) == ["clip.mov"]
    assert jobs[0].dst == (tmp_path / "out").resolve() / "enhanced" / "clip.mp4"


def test_image_file_gives_no_jobs(tmp_path):
    touch(tmp_path, "foto.jpg")
    assert discover(tmp_path / "foto.jpg", tmp_path / "out", [FakeStage()]) == []


def test_name_collisions_get_distinct_outputs(tmp_path):
    src = tmp_path / "in"
    touch(src, "a.mov", "a.mp4", "b.mov")
    names = {j.rel: j.dst.name for j in discover(src, tmp_path / "out", [FakeStage()])}
    assert names == {"a.mov": "a.mov.mp4", "a.mp4": "a.mp4.mp4", "b.mov": "b.mp4"}
