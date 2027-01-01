"""Highlight/shadow protection: curve, clipping limit and `--sin-proteccion`."""
from __future__ import annotations

import numpy as np
import pytest

from enhance_shared.debug import Debug
from enhance_shared.grading import Grade, Measured, build_graph, protect, protection
from enhance_shared.grading.schema import Basic, Curve, Effects
from enhance_shared.preview_html import render
from tests.conftest import needs_ffmpeg

SIDE = protection.SAMPLE_SIDE


def _measured(low: int, high: int) -> Measured:
    """A sample that is a vertical ramp from `low` to `high` (0-255)."""
    ramp = np.round(np.linspace(low, high, SIDE)).astype(np.uint8)
    sample = np.repeat(ramp, SIDE * 3).reshape(-1, 3)
    return Measured((1.0, 1.0, 1.0), 0.0, 1.0, sample)


BURNING = Grade(name="burn", basico=Basic(exposicion=1.0, blancos=80, contraste=40))
CRUSHING = Grade(name="crush", basico=Basic(negros=-90, contraste=60, exposicion=-0.5))


@needs_ffmpeg
@pytest.mark.parametrize("grade", [BURNING, CRUSHING], ids=lambda g: g.name)
def test_clipping_filter_is_reduced_within_the_limit(grade: Grade) -> None:
    measured = _measured(12, 230)
    debug = Debug()
    result = protect(grade, measured, debug=debug)
    assert result.original and result.unprotected and result.final
    end = "white" if grade is BURNING else "black"
    margin = getattr(protection, f"{end.upper()}_MARGIN")
    original = getattr(result.original, end)
    assert getattr(result.unprotected, end) - original > margin
    assert getattr(result.final, end) - original <= margin
    assert result.reduced and not result.warning
    assert all(abs(after) < abs(before) for _, before, after in result.reduced)
    assert debug.values("filtro", "reducido") and debug.values("filtro", "recorte_final")


@needs_ffmpeg
def test_only_the_controls_that_push_are_reduced() -> None:
    grade = Grade(name="x", basico=Basic(exposicion=1.0, negros=20))
    assert protect(grade, _measured(30, 230)).grade.basico.negros == 20


def test_neutral_filter_is_unchanged() -> None:
    grade = Grade(name="normal")
    measured = _measured(0, 255)
    assert protect(grade, measured).grade is grade
    assert build_graph(grade, measured, vulkan=False).chain == ""


def test_disabled_protection_passes_the_filter_through() -> None:
    measured = _measured(12, 230)
    result = protect(BURNING, measured, enabled=False)
    assert result.grade is BURNING and result.final is None and not result.warning
    off = build_graph(BURNING, measured, vulkan=False, protect=False).chain
    on = build_graph(BURNING, measured, vulkan=False).chain
    assert "0.984" not in off and "0.984" in on


@needs_ffmpeg
def test_warns_when_reducing_light_is_not_enough() -> None:
    mono = Grade(name="x", efectos=Effects(blanco_negro=True),
                 basico=Basic(iluminaciones=100, sombras=-100))
    result = protect(mono, _measured(0, 255))
    assert not result.reduced
    result = protect(Grade(name="y", curva=Curve(maestra=((0.0, 0.0), (0.8, 1.0), (1.0, 1.0)))),
                     _measured(150, 245))
    assert result.warning == "quema luces"


def test_preview_page_marks_clipping_filters() -> None:
    page = render({"burn": BURNING}, ["1.jpg"], warnings={"burn": "quema luces"})
    assert "<em>⚠ quema luces</em>" in page


def test_more_contrast_is_an_s_curve_that_keeps_the_ends() -> None:
    chain = build_graph(Grade(name="x", basico=Basic(contraste=40)), None, vulkan=False,
                        protect=False).chain
    assert "eq=" not in chain and "curves=master='0/0 " in chain and " 1/1'" in chain
