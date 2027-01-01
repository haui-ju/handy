"""YAML filter loading, validation and fingerprint."""
from __future__ import annotations

from pathlib import Path

from enhance_shared.grading import FILTERS_DIR, fingerprint, is_identity, load_filters


def _write(directory: Path, name: str, text: str) -> None:
    (directory / f"{name}.yaml").write_text(text, encoding="utf-8")


def test_valid_filter_with_comments(tmp_path: Path) -> None:
    _write(tmp_path, "mio", "nombre: mio\ndescripcion: hola\nbasico:\n  sombras: 20  # abre\n")
    result = load_filters(tmp_path)
    assert not result.errors
    assert result.filters["mio"].basico.sombras == 20.0
    assert result.filters["mio"].description == "hola"


def test_unknown_field_suggests_close_name(tmp_path: Path) -> None:
    _write(tmp_path, "mio", "basico:\n  sombra: 20\n")
    _write(tmp_path, "ok", "basico:\n  sombras: 20\n")
    result = load_filters(tmp_path)
    assert "basico.sombra" in result.errors["mio.yaml"]
    assert "sombras" in result.errors["mio.yaml"]
    assert "ok" in result.filters and "mio" not in result.filters


def test_out_of_range_names_the_range(tmp_path: Path) -> None:
    _write(tmp_path, "mio", "basico:\n  contraste: 150\n")
    message = load_filters(tmp_path).errors["mio.yaml"]
    assert "basico.contraste" in message and "-100 a 100" in message and "mio.yaml" in message


def test_wrong_type_and_unknown_section(tmp_path: Path) -> None:
    _write(tmp_path, "mio", "basico:\n  contraste: mucho\nefecto: {}\n")
    message = load_filters(tmp_path).errors["mio.yaml"]
    assert "número" in message and "efecto" in message


def test_broken_yaml_reports_line(tmp_path: Path) -> None:
    _write(tmp_path, "roto", "basico:\n  sombras: [1, 2\n  contraste: 3\n")
    _write(tmp_path, "bueno", "nombre: bueno\n")
    result = load_filters(tmp_path)
    assert "línea" in result.errors["roto.yaml"]
    assert "bueno" in result.filters


def test_missing_lut_is_rejected(tmp_path: Path) -> None:
    _write(tmp_path, "mio", "lut:\n  archivo: /no/existe.cube\n")
    assert "/no/existe.cube" in load_filters(tmp_path).errors["mio.yaml"]


def test_lut_resolved_in_lut_dirs(tmp_path: Path) -> None:
    packs = tmp_path / "packs"
    packs.mkdir()
    (packs / "a.cube").write_text("x")
    _write(tmp_path, "mio", "lut:\n  archivo: a.cube\n  intensidad: 40\n")
    result = load_filters(tmp_path, [packs])
    assert result.filters["mio"].lut.path == packs / "a.cube"


def test_curve_parsing(tmp_path: Path) -> None:
    _write(tmp_path, "mio", 'curva:\n  maestra: "0/0.02 0.5/0.5 1/0.97"\n')
    assert load_filters(tmp_path).filters["mio"].curva.maestra[0] == (0.0, 0.02)
    _write(tmp_path, "mal", 'curva:\n  maestra: "0.5/0.5 0.2/0.2"\n')
    assert "creciente" in load_filters(tmp_path).errors["mal.yaml"]


def test_name_must_match_file(tmp_path: Path) -> None:
    _write(tmp_path, "mio", "nombre: otro\n")
    assert "deben coincidir" in load_filters(tmp_path).errors["mio.yaml"]


def test_order_normal_first(tmp_path: Path) -> None:
    for name in ("zeta", "normal", "alfa"):
        _write(tmp_path, name, f"nombre: {name}\n")
    assert list(load_filters(tmp_path).filters) == ["normal", "alfa", "zeta"]


def test_fingerprint_ignores_comments_and_description(tmp_path: Path) -> None:
    _write(tmp_path, "a", "descripcion: uno\nbasico:\n  sombras: 20\n")
    first = load_filters(tmp_path).filters["a"]
    _write(tmp_path, "a", "# nuevo comentario\ndescripcion: dos\nbasico:\n  sombras: 20  # x\n")
    assert fingerprint(load_filters(tmp_path).filters["a"]) == fingerprint(first)
    _write(tmp_path, "a", "basico:\n  sombras: 21\n")
    assert fingerprint(load_filters(tmp_path).filters["a"]) != fingerprint(first)


def test_is_identity() -> None:
    filters = load_filters(FILTERS_DIR).filters
    assert is_identity(filters["normal"])
    assert not is_identity(filters["invierno"])
