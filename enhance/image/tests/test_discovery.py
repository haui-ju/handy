from pathlib import Path

from imager.runner import discover


def touch(root: Path, *names: str) -> None:
    for name in names:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")


def test_only_first_level_images_any_case(tmp_path):
    src = tmp_path / "in"
    touch(src, "a.JPG", "b.png", "c.HeIc", "v.mp4", "notas.txt", ".oculta.jpg", "sub/d.jpg",
          "x.jpg/e.jpg")
    jobs = discover(src, tmp_path / "out", "png")
    assert [j.src.name for j in jobs] == ["a.JPG", "b.png", "c.HeIc"]
    assert jobs[0].dst == (tmp_path / "out").resolve() / "enhanced" / "a.png"


def test_single_file_and_jpg_output(tmp_path):
    touch(tmp_path, "foto.jpg", "otra.jpg")
    [job] = discover(tmp_path / "foto.jpg", tmp_path / "out", "jpg")
    assert job.dst.name == "foto.jpg"


def test_name_collisions_get_distinct_outputs(tmp_path):
    src = tmp_path / "in"
    touch(src, "a.jpg", "a.png", "b.jpg")
    names = [j.dst.name for j in discover(src, tmp_path / "out", "png")]
    assert names == ["a.jpg.png", "a.png.png", "b.png"]
