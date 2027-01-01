"""Colour looks start from normalised levels, are not milky and keep their character."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pytest

from enhance_shared.grading import (
    DEFAULT_LUT_DIRS,
    FILTERS_DIR,
    Grade,
    build_graph,
    for_still,
    load_filters,
    measure_frames,
)
from tests.conftest import needs_ffmpeg

FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters
COLOUR = ("natural", "sobrio", "claro-aireado", "invierno", "moody", "pelicula-calida",
          "pelicula-fria", "cine", "vivido", "mate-pastel", "hora-dorada",
          "comercial", "teal-naranja", "editorial", "energia", "documental", "neon-noche",
          "retro-70", "luminoso", "ektar-vivo")
SIDE = 64


def _frame(path: Path, expr: str) -> Path:
    """Synthetic 64x64 frame; `expr` is a geq luma expression (X = column, W = width)."""
    source = f"color=c=gray:s={SIDE}x{SIDE}"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", source,
                    "-vf", f"format=rgb24,geq=r='{expr}':g='{expr}':b='{expr}'",
                    "-frames:v", "1", str(path)], check=True)
    return path


def _render(grade: Grade, frame: Path, tmp: Path) -> np.ndarray:
    """RGB (0-1) pixels of the frame after the grade, measuring it like the real pipeline does."""
    graph = build_graph(for_still(grade), measure_frames([frame]), vulkan=False)
    out = tmp / f"{grade.name}.rgb"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(frame), "-vf", graph.chain or "null",
                    "-pix_fmt", "rgb24", "-frames:v", "1", "-f", "rawvideo", str(out)], check=True)
    return np.frombuffer(out.read_bytes(), np.uint8).reshape(SIDE, SIDE, 3) / 255.0


def _luma(rgb: np.ndarray) -> np.ndarray:
    return rgb @ np.array([0.2126, 0.7152, 0.0722])


@pytest.fixture(scope="module")
def flat(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Low-contrast phone-like frame: a ramp from 0.14 to 0.82."""
    return _frame(tmp_path_factory.mktemp("flat") / "flat.png", "36+174*X/W")


@needs_ffmpeg
@pytest.mark.parametrize("name", COLOUR)
def test_no_milky_blacks(name: str, flat: Path, tmp_path: Path) -> None:
    if name not in FILTERS:
        pytest.skip("falta el pack de LUT (../install.sh --luts)")
    limit = 0.18 if name == "mate-pastel" else 0.12
    assert np.percentile(_luma(_render(FILTERS[name], flat, tmp_path)), 2) < limit


@needs_ffmpeg
def test_colour_looks_enable_auto_levels() -> None:
    assert all(FILTERS[name].correccion.niveles_auto for name in COLOUR if name in FILTERS)


@needs_ffmpeg
def test_cine_separates_cold_shadows_and_warm_highlights(flat: Path, tmp_path: Path) -> None:
    base = _render(Grade(name="base"), flat, tmp_path)
    cine = _render(FILTERS["cine"], flat, tmp_path)
    shadows, highlights = slice(0, SIDE // 4), slice(3 * SIDE // 4, SIDE)

    def ratio(rgb: np.ndarray, zone: slice) -> float:
        return float(rgb[:, zone, 2].mean() / max(rgb[:, zone, 0].mean(), 1e-6))

    assert ratio(cine, shadows) > ratio(base, shadows)
    assert ratio(cine, highlights) < ratio(base, highlights)


@needs_ffmpeg
def test_hora_dorada_shifts_highlights_to_yellow_orange(flat: Path, tmp_path: Path) -> None:
    base = _render(Grade(name="base"), flat, tmp_path)
    gold = _render(FILTERS["hora-dorada"], flat, tmp_path)
    highlights = slice(3 * SIDE // 4, SIDE)
    r, b = gold[:, highlights, 0].mean(), gold[:, highlights, 2].mean()
    assert r / b > base[:, highlights, 0].mean() / base[:, highlights, 2].mean() + 0.1
