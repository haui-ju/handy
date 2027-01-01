"""End to end with fake networks."""
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

import build_ir
from enhance_shared.testing import needs_ffmpeg
from imager import cli, engine, models, previews
from tests.conftest import FakeNetworks, gradient, write_photo


def run(*args, networks=None, **kwargs):
    return cli.main([str(a) for a in args], networks=networks or FakeNetworks(), **kwargs)


def size(path: Path) -> tuple[int, int]:
    with Image.open(path) as image:
        return image.size


def test_build_targets_match_models():
    assert [(w, s) for w, s, _ in build_ir.TARGETS] == [
        (m.weights, m.ir) for m in (models.X4PLUS, models.PLKSR, models.FBCNN)]


def test_single_photo(tmp_path, fake, capsys):
    src = write_photo(tmp_path / "foto.jpg", 64, 40)
    assert run(src, tmp_path / "out", networks=fake) == 0
    out = tmp_path / "out" / "enhanced" / "foto.png"
    assert size(out) == (256, 160)
    assert fake.asked == ["x4plus", "plksr"]
    assert "64×40" in capsys.readouterr().out
    assert int(out.stat().st_mtime) == int(src.stat().st_mtime)
    assert not list((tmp_path / "out" / "enhanced").glob("*.part.*"))


def test_force_deblock_and_jpg(tmp_path, fake):
    src = write_photo(tmp_path / "a.png", 40, 64)
    assert run(src, tmp_path / "o", "--quitar-jpeg", "--formato", "jpg", networks=fake) == 0
    assert fake.asked == ["fbcnn", "x4plus", "plksr"]
    assert size(tmp_path / "o" / "enhanced" / "a.jpg") == (160, 256)


def test_folder_resumes_and_survives_a_bad_photo(tmp_path, fake, capsys):
    src = tmp_path / "in"
    write_photo(src / "a.png")
    write_photo(src / "sub" / "c.png")
    (src / "b.jpg").write_bytes(b"roto")
    assert run(src, tmp_path / "o", networks=fake) == 1
    assert [p.name for p in (tmp_path / "o" / "enhanced").iterdir()] == ["a.png"]
    again = FakeNetworks()
    assert run(src, tmp_path / "o", networks=again) == 1
    assert again.asked == [] and "ya estaba" in capsys.readouterr().out
    changed = FakeNetworks()
    run(src, tmp_path / "o", "--quitar-jpeg", networks=changed)
    assert changed.asked


def test_dry_run_writes_nothing(tmp_path, capsys):
    src = write_photo(tmp_path / "a.png", 720, 405)
    assert run(src, tmp_path / "o", "--dry-run") == 0
    assert not (tmp_path / "o").exists()
    out = capsys.readouterr().out
    assert "2880×1620" in out and "tiles" in out


@needs_ffmpeg
def test_filter_log_and_debug(tmp_path):
    src = write_photo(tmp_path / "a.png")
    assert run(src, tmp_path / "o", "--filtro", "invierno", "--debug") == 0
    folder = tmp_path / "o" / "enhanced"
    assert "aplicando filtro invierno" in (folder / "a.log").read_text()
    assert "haldclut" not in (folder / "a.debug.log").read_text()
    assert "[filtro]" in (folder / "a.debug.log").read_text()
    plain = tmp_path / "p"
    assert run(src, plain) == 0
    with Image.open(folder / "a.png") as a, Image.open(plain / "enhanced" / "a.png") as b:
        assert not np.array_equal(np.asarray(a), np.asarray(b))


@needs_ffmpeg
def test_previews_and_choice_on_the_photo(tmp_path):
    from enhance_shared.grading import FILTERS_DIR, load_filters

    src = write_photo(tmp_path / "a.png", 120, 80)
    filters = load_filters(FILTERS_DIR)
    some = type(filters)({n: filters.filters[n] for n in ("normal", "invierno")}, {})
    name = previews.ask(src, tmp_path / "o", some, cli.Console(), protect=True,
                        answer=lambda _: "invierno")
    assert name == "invierno"
    assert (tmp_path / "o" / "filtros" / "invierno" / "1.jpg").exists()


@pytest.mark.parametrize("args,message", [
    (["v.mp4", "o"], "es un video"),
    (["n.txt", "o"], "formato admitido"),
    (["nada.jpg", "o"], "no existe"),
    (["dir", "dir/out"], "dentro de la entrada"),
    (["a.png", "o", "--filtro", "nope"], "no existe el filtro"),
    (["a.png", "o", "--filtro"], "terminal interactiva"),
])
def test_usage_errors(tmp_path, monkeypatch, capsys, args, message):
    monkeypatch.chdir(tmp_path)
    write_photo(tmp_path / "a.png")
    write_photo(tmp_path / "dir" / "a.png")
    (tmp_path / "v.mp4").write_bytes(b"x")
    (tmp_path / "n.txt").write_bytes(b"x")
    assert run(*args) == 2
    assert message in capsys.readouterr().out.replace("\n", " ")


def test_help(capsys):
    with pytest.raises(SystemExit) as exit_:
        cli.main(["--help"])
    assert exit_.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--filtro", "--formato", "--quitar-jpeg", "--log", "--debug", "--dry-run",
                 "--sin-proteccion", "invierno"):
        assert flag in out


class HangingNetworks(FakeNetworks):
    def network(self, model):
        def infer(tile):
            raise engine.GpuHang("la GPU no respondió")
        return infer


def test_gpu_hang_restarts_and_gives_up(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv(cli.RESTART_ENV, raising=False)
    src = write_photo(tmp_path / "a.png")
    restarts: list[list[str]] = []
    for _attempt in range(3):
        code = run(src, tmp_path / "o", networks=HangingNetworks(), restart=restarts.append)
        assert code == 1
        monkeypatch.setenv(cli.RESTART_ENV, "1")
    assert len(restarts) == 3
    assert run(src, tmp_path / "o", networks=HangingNetworks(), restart=restarts.append) == 1
    assert len(restarts) == 3                              # given up: no more restarts
    assert "se colgó 3 veces" in capsys.readouterr().out.replace("\n", " ")


def test_restart_keeps_the_chosen_filter():
    assert cli.restart_args(["a", "b", "--filtro"], "cine") == ["a", "b", "--filtro=cine"]
    assert cli.restart_args(["a", "b", "--filtro", "--log"], "cine") == [
        "a", "b", "--filtro=cine", "--log"]
    assert cli.restart_args(["a", "b", "--filtro", "x"], "x") == ["a", "b", "--filtro", "x"]


def test_missing_models_exit_3(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(engine, "unavailable", lambda: "faltan los modelos")
    src = write_photo(tmp_path / "a.png")
    assert cli.main([str(src), str(tmp_path / "o")]) == 3
    assert "faltan los modelos" in capsys.readouterr().out


@pytest.mark.needs_vendor
@pytest.mark.skipif(engine.unavailable() is not None, reason="faltan modelos o GPU")
def test_real_models_on_a_tiny_photo(tmp_path):
    src = write_photo(tmp_path / "a.png", 64, 64)
    assert cli.main([str(src), str(tmp_path / "o"), "--quitar-jpeg"]) == 0
    with Image.open(tmp_path / "o" / "enhanced" / "a.png") as out:
        assert out.size == (256, 256)
        result = np.asarray(out, np.float32) / 255
    expected = gradient(64, 64).repeat(4, 0).repeat(4, 1)
    assert np.abs(result - expected).mean() < 0.05
