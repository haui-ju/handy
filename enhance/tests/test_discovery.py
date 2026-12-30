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


def test_recursive_case_insensitive_sorted(tmp_path):
    src = tmp_path / "in"
    touch(src, "foto.jpg", "a/b/clip.MP4", "notas.txt", "datos.csv")
    jobs = discover(src, tmp_path / "out", [FakeStage()])
    assert rels(jobs) == ["a/b/clip.MP4", "foto.jpg"]
    assert [j.kind for j in jobs] == ["video", "image"]


def test_hidden_files_and_folders_ignored(tmp_path):
    src = tmp_path / "in"
    touch(src, ".cache/clip.mp4", ".clip.mp4", "ok.mp4")
    assert rels(discover(src, tmp_path / "out", [FakeStage()])) == ["ok.mp4"]


def test_single_file_input(tmp_path):
    touch(tmp_path, "clip.mov", "other.mp4")
    jobs = discover(tmp_path / "clip.mov", tmp_path / "out", [FakeStage()])
    assert rels(jobs) == ["clip.mov"]
    assert jobs[0].dst == (tmp_path / "out").resolve() / "enhanced" / "clip.mp4"


def test_mirrored_output_path(tmp_path):
    src = tmp_path / "in"
    touch(src, "viaje/dia1/clip.mov")
    (job,) = discover(src, tmp_path / "out", [FakeStage()])
    assert job.dst == (tmp_path / "out").resolve() / "enhanced/viaje/dia1/clip.mp4"


def test_output_folder_inside_input_is_excluded(tmp_path):
    src = tmp_path / "in"
    touch(src, "clip.mp4", "out/enhanced/old.mp4")
    assert rels(discover(src, src / "out", [FakeStage()])) == ["clip.mp4"]


def test_name_collisions_get_distinct_outputs(tmp_path):
    src = tmp_path / "in"
    touch(src, "a.mov", "a.mp4", "b.mov")
    names = {j.rel: j.dst.name for j in discover(src, tmp_path / "out", [FakeStage()])}
    assert names == {"a.mov": "a.mov.mp4", "a.mp4": "a.mp4.mp4", "b.mov": "b.mp4"}


def test_suffix_follows_media_kind(tmp_path):
    src = tmp_path / "in"
    touch(src, "foto.jpg", "clip.mp4")
    dsts = {j.rel: j.dst.suffix for j in discover(src, tmp_path / "out", [FakeStage()])}
    assert dsts == {"foto.jpg": ".png", "clip.mp4": ".mp4"}
