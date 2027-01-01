import os
import shutil
import subprocess
import sys
import types
from pathlib import Path

import pytest

from enhancer import cli
from enhancer.options import Options
from enhancer.ui import Summary
from tests.conftest import needs_ffmpeg
from tests.fakes import FakeStage

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture
def captured(monkeypatch):
    """Replace run_batch; record the Options it receives."""
    calls: list[Options] = []

    def fake(input_path, output, options, **kwargs):
        calls.append(options)
        return Summary(1, 0, 0, False, 0.1, None)

    monkeypatch.setattr(cli, "run_batch", fake)
    return calls


@pytest.fixture
def inp(tmp_path):
    (tmp_path / "in").mkdir()
    return tmp_path / "in"


def test_defaults(captured, inp, tmp_path):
    assert cli.main([str(inp), str(tmp_path / "out")]) == 0
    assert captured == [Options()]


def test_all_options_are_parsed(captured, inp, tmp_path, capsys):
    code = cli.main([str(inp), str(tmp_path / "o"), "--mode", "ai", "--scale", "4", "--model",
                     "quality", "--fps", "60", "--crf", "20", "--dry-run"])
    assert code == 0
    assert captured[0] == Options(mode="ai", scale=4, model="quality", fps=60, crf=20,
                                  dry_run=True)


def test_codificador_is_parsed_and_validated(captured, inp, tmp_path, capsys):
    assert cli.main([str(inp), str(tmp_path / "o"), "--codificador", "cpu"]) == 0
    assert captured == [Options(encoder="cpu")]
    assert cli.main([str(inp), str(tmp_path / "o"), "--codificador", "gpu"]) == 2
    assert "--codificador" in capsys.readouterr().out


def test_codificador_hw_without_hardware_is_a_usage_error(captured, inp, tmp_path, capsys):
    assert cli.main([str(inp), str(tmp_path / "o"), "--codificador", "hw"]) == 2
    assert "VAAPI" in capsys.readouterr().out and captured == []


def test_log_flag_is_parsed(captured, inp, tmp_path):
    assert cli.main([str(inp), str(tmp_path / "o"), "--log"]) == 0
    assert captured == [Options(log=True)]


@pytest.mark.parametrize("extra", [["--crf", "60"], ["--mode", "ai", "--scale", "5"],
                                   ["--fps", "0"], ["--preset", "huge"]])
def test_out_of_range_values_exit_2_with_spanish_message(captured, inp, tmp_path, capsys, extra):
    assert cli.main([str(inp), str(tmp_path / "o"), *extra]) == 2
    assert "Error" in capsys.readouterr().out
    assert captured == []


def test_non_integer_is_spanish_error(inp, tmp_path, capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main([str(inp), str(tmp_path / "o"), "--crf", "abc"])
    assert exc.value.code == 2
    assert "no es un número entero" in capsys.readouterr().err


def test_missing_input_creates_nothing(captured, tmp_path, capsys):
    assert cli.main([str(tmp_path / "nope"), str(tmp_path / "out")]) == 2
    assert "no existe" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


@pytest.mark.parametrize("sub", ["", "sub"])
def test_output_inside_input_is_rejected(captured, inp, capsys, sub):
    assert cli.main([str(inp), str(inp / sub)]) == 2
    assert "dentro de la entrada" in capsys.readouterr().out


def test_output_that_is_a_file_is_rejected(captured, inp, tmp_path, capsys):
    target = tmp_path / "file.txt"
    target.write_text("x")
    assert cli.main([str(inp), str(target)]) == 2
    assert "carpeta" in capsys.readouterr().out


def test_warning_text_mentions_ignored_flags(captured, inp, tmp_path, capsys):
    cli.main([str(inp), str(tmp_path / "o"), "--scale", "4", "--model", "quality"])
    out = capsys.readouterr().out
    assert captured[0].mode == "clean"
    assert "--scale, --model" in out and "se ignora" in out


def test_clean_only_options_warn_in_ai_mode(captured, inp, tmp_path, capsys):
    cli.main([str(inp), str(tmp_path / "o"), "--mode", "ai", "--preset", "strong"])
    out = capsys.readouterr().out
    assert "--preset solo aplica" in out and "--mode clean" in out
    assert captured[0].mode == "ai"


@pytest.mark.parametrize("args, expected", [
    ([], None), (["--stabilize"], "normal"), (["--estabilizar"], "normal"),
    (["--estabilizar", "suave"], "suave"), (["--estabilizar=tripode"], "tripode"),
])
def test_stabilization_strength_reaches_options_in_every_mode(captured, inp, tmp_path, capsys,
                                                              args, expected):
    for mode in ("clean", "ai"):
        captured.clear()
        cli.main([str(inp), str(tmp_path / "o"), "--mode", mode, *args])
        assert captured[0].stabilize == expected
        assert "estabiliz" not in capsys.readouterr().out.lower()   # no ignored-option warning


def test_unknown_strength_fails_before_processing(captured, inp, tmp_path, capsys):
    assert cli.main([str(inp), str(tmp_path / "o"), "--estabilizar", "enorme"]) == 2
    out = capsys.readouterr().out
    assert "suave, normal, fuerte, tripode" in " ".join(out.split()) and not captured


def test_help_warns_tripod_crops_with_pans(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--estabilizar" in text and "recorta mucho" in text and "paneos" in text


def test_no_warning_without_ignored_options(captured, inp, tmp_path, capsys):
    cli.main([str(inp), str(tmp_path / "o")])
    assert "Aviso" not in capsys.readouterr().out


@pytest.mark.parametrize("summary, code", [
    (Summary(1, 0, 0, False, 0, None), 0), (Summary(1, 0, 1, False, 0, None), 1),
    (Summary(0, 0, 0, True, 0, None), 130),
])
def test_exit_codes(monkeypatch, inp, tmp_path, summary, code):
    monkeypatch.setattr(cli, "run_batch", lambda *a, **k: summary)
    assert cli.main([str(inp), str(tmp_path / "o")]) == code


def test_missing_stage_exits_3_with_message(monkeypatch, inp, tmp_path, capsys):
    def boom(*a, **k):
        raise NotImplementedError("La etapa 'clean' aún no está implementada.")

    monkeypatch.setattr(cli, "run_batch", boom)
    assert cli.main([str(inp), str(tmp_path / "o")]) == 3
    assert "aún no está implementada" in capsys.readouterr().out


def test_doctor_without_module_prints_message_and_fails(monkeypatch, capsys):
    monkeypatch.setitem(sys.modules, "enhancer.doctor", None)
    assert cli.main(["doctor"]) == 3
    assert "aún no está instalado" in capsys.readouterr().out


def test_doctor_delegates_and_returns_its_code(monkeypatch):
    import types
    module = types.ModuleType("enhancer.doctor")
    module.main = lambda: 7
    monkeypatch.setitem(sys.modules, "enhancer.doctor", module)
    assert cli.main(["doctor"]) == 7


def test_help_is_in_spanish(capsys):
    with pytest.raises(SystemExit) as exc:
        cli.main(["--help"])
    assert exc.value.code == 0
    out = capsys.readouterr().out
    for flag in ("--mode", "--preset", "--estabilizar", "--stabilize", "--scale", "--model",
                 "--fps", "--crf", "--dry-run", "--log"):
        assert flag in out
    assert "opciones" in out and "options:" not in out


@needs_ffmpeg
def test_end_to_end_with_registered_fake_stage(monkeypatch, tmp_path, video_progressive,
                                               image_png):
    """Full CLI path: build_chain -> runner -> outputs; second run reprocesses nothing."""
    stage = FakeStage("clean")
    monkeypatch.setattr("enhancer.runner.build_chain", lambda options: [stage])
    src = tmp_path / "in"
    (src / "sub").mkdir(parents=True)
    shutil.copyfile(video_progressive, src / "sub" / "clip.mp4")
    shutil.copyfile(video_progressive, src / "top.mp4")
    shutil.copyfile(image_png, src / "foto.png")
    args = [str(src), str(tmp_path / "out")]
    assert cli.main(args) == 0
    assert (tmp_path / "out/enhanced/top.mp4").exists()
    assert not (tmp_path / "out/enhanced/sub").exists()
    assert not (tmp_path / "out/enhanced/foto.png").exists()
    assert cli.main(args) == 0
    assert stage.processed == ["top.mp4"]


@pytest.mark.parametrize("name", ["foto.jpg", "FOTO.HEIC"])
def test_image_input_is_rejected_pointing_to_the_image_tool(tmp_path, capsys, name):
    (tmp_path / name).write_bytes(b"x")
    assert cli.main([str(tmp_path / name), str(tmp_path / "out")]) == cli.EXIT_USAGE
    out = capsys.readouterr().out
    assert "imagen" in out and "image/enhance.py" in out.replace("\n", "")
    assert not (tmp_path / "out").exists()


def test_enhance_script_runs_as_a_program(tmp_path):
    result = subprocess.run([sys.executable, str(ROOT / "enhance.py"), "--help"],
                            capture_output=True, text=True, env={**os.environ})
    assert result.returncode == 0 and result.stdout.startswith("uso:")


# ----------------------------------------------------------------------- --filtro

def test_named_filter_is_loaded_into_options(captured, inp, tmp_path):
    assert cli.main([str(inp), str(tmp_path / "o"), "--filtro", "invierno"]) == 0
    assert captured[0].filter_name == "invierno" and captured[0].has_filter
    assert not (tmp_path / "o").exists() and not (inp.parent / "filtros").exists()


def test_without_filtro_there_is_no_filter(captured, inp, tmp_path):
    cli.main([str(inp), str(tmp_path / "o")])
    assert captured[0].filter_grade is None


def test_unknown_filter_exits_2_and_lists_the_available_ones(captured, inp, tmp_path, capsys):
    assert cli.main([str(inp), str(tmp_path / "o"), "--filtro", "primavera"]) == 2
    out = capsys.readouterr().out
    assert "primavera" in out and "invierno" in out and "sobrio" in out
    assert captured == []


def test_invalid_yaml_shows_the_file_error(captured, inp, tmp_path, capsys, monkeypatch):
    folder = tmp_path / "filtros"
    folder.mkdir()
    (folder / "mio.yaml").write_text("nombre: mio\nbasico: { sombra: 20 }\n")
    monkeypatch.setattr(cli, "FILTERS_DIR", folder)
    assert cli.main([str(inp), str(tmp_path / "o"), "--filtro", "mio"]) == 2
    out = capsys.readouterr().out
    assert "mio.yaml" in out and "sombras" in out
    assert captured == []


def test_bare_filtro_without_a_terminal_exits_2(captured, inp, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(sys, "stdin", open(os.devnull))
    assert cli.main([str(inp), str(tmp_path / "o"), "--filtro"]) == 2
    assert "--filtro <nombre>" in capsys.readouterr().out
    assert captured == []


def test_bare_filtro_previews_then_asks_before_processing(monkeypatch, inp, tmp_path):
    order: list[str] = []
    (inp / "clip.mp4").write_bytes(b"x")
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True))
    monkeypatch.setattr(cli.preview, "generate",
                        lambda *a, **k: order.append("previews") or tmp_path / "filtros")
    monkeypatch.setattr(cli.preview, "choose",
                        lambda *a, **k: order.append("ask") or "cine")
    seen: list[Options] = []

    def fake(input_path, output, options, **kwargs):
        order.append("run")
        seen.append(options)
        return Summary(1, 0, 0, False, 0.1, None)

    monkeypatch.setattr(cli, "run_batch", fake)
    assert cli.main([str(inp), str(tmp_path / "o"), "--filtro"]) == 0
    assert order == ["previews", "ask", "run"]
    assert seen[0].filter_name == "cine"


def test_bare_filtro_without_videos_exits_2_before_previews(captured, inp, tmp_path, capsys,
                                                           monkeypatch):
    (inp / "foto.jpg").write_bytes(b"x")
    monkeypatch.setattr(sys, "stdin", types.SimpleNamespace(isatty=lambda: True))
    assert cli.main([str(inp), str(tmp_path / "o"), "--filtro"]) == 2
    assert "no hay videos" in capsys.readouterr().out
    assert captured == []


def test_help_describes_filtro_and_lists_filters(capsys):
    with pytest.raises(SystemExit):
        cli.main(["--help"])
    out = capsys.readouterr().out
    assert "--filtro" in out and "invierno" in out and "normal" in out


def test_zoom_cap_reaches_options(captured, inp, tmp_path):
    cli.main([str(inp), str(tmp_path / "o"), "--estabilizar", "--estabilizar-zoom-max", "15"])
    assert captured[-1].stabilize_zoom_max == 15
    assert cli.main([str(inp), str(tmp_path / "o"), "--estabilizar-zoom-max", "40"]) == 2
