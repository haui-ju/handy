"""The 24 included filters: they load, protect skin and behave as described."""
from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from enhance_shared.grading import (
    DEFAULT_LUT_DIRS,
    FILTERS_DIR,
    Grade,
    build_graph,
    for_still,
    load_filters,
)
from enhance_shared.grading.schema import Basic
from tests.conftest import needs_ffmpeg
from tests.shipped import SHIPPED

REQUIRED = {"normal", "natural", "sobrio", "claro-aireado", "invierno", "moody",
            "pelicula-calida", "pelicula-fria", "cine", "vivido", "mate-pastel", "hora-dorada",
            "bn-contraste", "bn-clasico"}
NEW = {"comercial", "teal-naranja", "editorial", "energia", "documental", "neon-noche",
       "retro-70", "luminoso", "bn-dramatico", "ektar-vivo"}
LUT_FILTERS = {"teal-naranja", "documental", "retro-70", "ektar-vivo"}
FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS)
HAS_LUTS = not any(FILTERS.errors.get(f"{name}.yaml") for name in LUT_FILTERS)
needs_luts = pytest.mark.skipif(not HAS_LUTS, reason="falta el pack de LUT (../install.sh --luts)")


def test_all_load_without_errors() -> None:
    failed = {k for k in FILTERS.errors if k[:-5] in SHIPPED}
    assert failed <= {f"{name}.yaml" for name in LUT_FILTERS}, FILTERS.errors
    assert set(FILTERS.filters) >= REQUIRED | (NEW - LUT_FILTERS)
    assert list(FILTERS.filters)[0] == "normal"
    assert all(grade.description for grade in FILTERS.filters.values())


@needs_luts
def test_all_twenty_four_load_with_the_lut_pack() -> None:
    assert {k for k in FILTERS.errors if k[:-5] in SHIPPED} == set()
    assert set(FILTERS.filters) >= REQUIRED | NEW


def test_without_the_lut_pack_only_lut_filters_fail() -> None:
    bare = load_filters(FILTERS_DIR)
    shipped_errors = {k: v for k, v in bare.errors.items() if k[:-5] in SHIPPED}
    assert set(shipped_errors) == {f"{name}.yaml" for name in LUT_FILTERS}
    assert all("no existe" in message for message in shipped_errors.values())
    assert set(bare.filters) >= REQUIRED | (NEW - LUT_FILTERS)


def test_lut_filters_blend_and_mention_the_pack() -> None:
    for name in LUT_FILTERS:
        text = (FILTERS_DIR / f"{name}.yaml").read_text(encoding="utf-8")
        assert "install.sh --luts" in text and "rawtherapee/" in text, name
    for name in LUT_FILTERS & set(FILTERS.filters):
        assert 0 < FILTERS.filters[name].lut.intensidad < 100


@pytest.mark.parametrize("name", sorted(REQUIRED | NEW))
def test_skin_rule(name: str) -> None:
    if name not in FILTERS.filters:
        pytest.skip("falta el pack de LUT")
    grade = FILTERS.filters[name]
    if grade.efectos.blanco_negro:
        return
    for color in (grade.mezcla_colores.naranja, grade.mezcla_colores.rojo):
        assert color.saturacion <= 10 and color.luminancia >= 0
    assert grade.gradacion_color.sombras.saturacion <= 20


def test_every_yaml_is_a_full_template() -> None:
    sections = ("correccion:", "basico:", "curva:", "mezcla_colores:", "gradacion_color:",
                "lut:", "detalle:", "efectos:")
    for path in FILTERS_DIR.glob("*.yaml"):
        text = path.read_text(encoding="utf-8")
        assert all(section in text for section in sections), path.name


def test_invierno_matches_approved_values() -> None:
    g = FILTERS.filters["invierno"]
    assert (g.basico.temperatura, g.basico.matiz, g.basico.exposicion) == (-14, 8, 0.3)
    assert (g.gradacion_color.sombras.tono, g.gradacion_color.sombras.saturacion) == (255, 18)
    assert g.detalle.reduccion_ruido.luminancia == 20 and g.detalle.enfoque.cantidad == 35


def _render_mean(grade: Grade, source: Path, tmp: Path) -> tuple[float, float, float]:
    chain = build_graph(for_still(grade), None, vulkan=False).chain or "null"
    out = tmp / f"{grade.name}.rgb"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-vf",
                    f"{chain},scale=1:1:flags=area", "-pix_fmt", "rgb24", "-frames:v", "1",
                    "-f", "rawvideo", str(out)], check=True)
    r, g, b = out.read_bytes()[:3]
    return r, g, b


@pytest.fixture(scope="module")
def gray(tmp_path_factory: pytest.TempPathFactory) -> Path:
    path = tmp_path_factory.mktemp("gray") / "gray.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x808080:s=64x64", "-frames:v", "1", str(path)], check=True)
    return path


@needs_ffmpeg
def test_temperature_sign(gray: Path, tmp_path: Path) -> None:
    cool = _render_mean(Grade(name="cool", basico=Basic(temperatura=-30)), gray, tmp_path)
    warm = _render_mean(Grade(name="warm", basico=Basic(temperatura=30)), gray, tmp_path)
    assert cool[2] / cool[0] > 1 > warm[2] / warm[0]


@needs_ffmpeg
def test_sobrio_darker_and_less_blue_than_invierno(gray: Path, tmp_path: Path) -> None:
    base = sum(_render_mean(Grade(name="n"), gray, tmp_path))
    sobrio = _render_mean(FILTERS.filters["sobrio"], gray, tmp_path)
    winter = _render_mean(FILTERS.filters["invierno"], gray, tmp_path)
    assert sum(sobrio) < base < sum(winter)
    assert abs(sobrio[2] / sobrio[0] - 1) < abs(winter[2] / winter[0] - 1)
