"""Keep a filter from burning highlights or crushing shadows.

The clipping of the original frames (the sample measured once per file) is compared with the
clipping of the same pixels after the colour block of the filter with its shoulder/toe curve
(whose ends stay beyond the thresholds, so what the filter clips is still counted). While
the filter adds more near-white or near-black pixels than the margins allow, the light
controls that push that way (exposure, whites, blacks, contrast) are scaled back step by step.
Detail and local effects (clarity, sharpening, vignette) are not part of the measurement.

Tools call `protect(grade, measured, enabled=...)` and render the returned grade with
`protect=enabled` (see `graph.Share` / `build_graph`), which adds the curve to the baked LUT.
"""
from __future__ import annotations

import dataclasses
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from enhance_shared import tools
from enhance_shared.debug import NullDebug
from enhance_shared.grading.analysis import LUMA, SAMPLE_SIDE, Measured
from enhance_shared.grading.graph import WORKING_FORMAT, point_ops
from enhance_shared.grading.schema import Grade

NEAR_WHITE, NEAR_BLACK = 0.98, 0.02   # luminance
# Extra clipped fraction allowed over the original. Blacks get more room: deep shadows are part
# of the dark looks and much less visible than burnt highlights.
WHITE_MARGIN, BLACK_MARGIN = 0.015, 0.03
STEPS = (0.75, 0.5, 0.25, 0.0)        # share of each reduced control kept, step by step
LIGHT_FIELDS = ("exposicion", "blancos", "negros", "contraste")


@dataclass(frozen=True)
class Clipping:
    white: float    # fraction of near-white pixels
    black: float    # fraction of near-black pixels


@dataclass(frozen=True)
class Protection:
    grade: Grade                                  # the grade to render
    original: Clipping | None = None              # None: nothing was measured
    unprotected: Clipping | None = None           # the filter as written
    final: Clipping | None = None                 # the filter with the reductions
    reduced: tuple[tuple[str, float, float], ...] = ()   # (control, before, after)

    @property
    def warning(self) -> str:
        """Spanish notice when the filter still clips much more than the original ("" if not)."""
        if self.final is None or self.original is None:
            return ""
        white, black = _over(self.final, self.original)
        parts = [text for over, text in ((white, "quema luces"), (black, "aplasta sombras"))
                 if over]
        return " y ".join(parts)


def clipping(pixels: np.ndarray) -> Clipping:
    """Clipped fractions of N x 3 uint8 pixels."""
    luma = (pixels @ LUMA) / 255.0
    return Clipping(float(np.mean(luma > NEAR_WHITE)), float(np.mean(luma < NEAR_BLACK)))


def _over(filtered: Clipping, original: Clipping) -> tuple[bool, bool]:
    return (filtered.white - original.white > WHITE_MARGIN,
            filtered.black - original.black > BLACK_MARGIN)


def _pushes(name: str, value: float, white: bool, black: bool) -> bool:
    """Whether the control, at this value, adds clipping on an end that is over the limit."""
    if name == "contraste":
        return value > 0 and (white or black)
    if name == "exposicion":
        return (value > 0 and white) or (value < 0 and black)
    if name == "blancos":
        return value > 0 and white
    return value < 0 and black


def _scaled(grade: Grade, keep: float, white: bool, black: bool) -> Grade:
    changes = {name: round(getattr(grade.basico, name) * keep, 3) for name in LIGHT_FIELDS
               if _pushes(name, getattr(grade.basico, name), white, black)}
    return dataclasses.replace(grade, basico=dataclasses.replace(grade.basico, **changes))


def _filtered(grade: Grade, measured: Measured, run: Callable[..., None], *,
              curve: bool = True) -> Clipping:
    """Clipping of the measured sample after the colour block of `grade`, with the shoulder and
    toe curve unless `curve` is False (the filter as written)."""
    ops = point_ops(grade, measured, "all", protect=curve)
    sample = measured.sample
    assert sample is not None
    if not ops:
        return clipping(sample)
    with tempfile.TemporaryDirectory(prefix="enhance-protect-") as tmp:
        source, out = Path(tmp) / "in.rgb", Path(tmp) / "out.rgb"
        sample.tofile(source)
        size = f"{SAMPLE_SIDE}x{len(sample) // SAMPLE_SIDE}"
        chain = ",".join([f"format={WORKING_FORMAT}", *ops, "format=rgb24"])
        run([tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", "-f", "rawvideo",
             "-pixel_format", "rgb24", "-video_size", size, "-i", source, "-frames:v", "1",
             "-vf", chain, "-f", "rawvideo", "-pix_fmt", "rgb24", out])
        return clipping(np.fromfile(out, dtype=np.uint8).reshape(-1, 3))


def _default_run(cmd: list) -> None:
    tools.run(cmd, cancel=threading.Event(), low_priority=True)


def protect(grade: Grade, measured: Measured | None, *, enabled: bool = True,
            run: Callable[..., None] = _default_run,
            debug: NullDebug | None = None) -> Protection:
    """The grade to render for this file: `grade` itself, or with its light controls reduced.

    Nothing is measured when disabled, without a sample, or for a grade that changes no colour.
    A measurement that fails keeps the grade (the curve still applies)."""
    if not (enabled and measured is not None and measured.sample is not None
            and point_ops(grade, measured, "all", protect=False)):
        return Protection(grade)
    original = clipping(measured.sample)
    try:
        first = _filtered(grade, measured, run, curve=False)
        final = _filtered(grade, measured, run)
        current = grade
        for keep in STEPS:
            white, black = _over(final, original)
            if not (white or black):
                break
            candidate = _scaled(grade, keep, white, black)
            if candidate == current:
                continue
            current, final = candidate, _filtered(candidate, measured, run)
    except tools.ToolFailed:
        return Protection(grade)
    reduced = tuple((name, getattr(grade.basico, name), getattr(current.basico, name))
                    for name in LIGHT_FIELDS
                    if getattr(grade.basico, name) != getattr(current.basico, name))
    result = Protection(current, original, first, final, reduced)
    if debug is not None and debug.enabled:
        _record(debug, result)
    return result


def _record(debug: NullDebug, result: Protection) -> None:
    for key, value in (("recorte_original", result.original),
                       ("recorte_sin_proteger", result.unprotected),
                       ("recorte_final", result.final)):
        assert value is not None
        debug.event("filtro", key, f"blanco {value.white:.1%} · negro {value.black:.1%}")
    for name, before, after in result.reduced:
        debug.event("filtro", "reducido", f"{name}: {before:g} -> {after:g}")
    if result.warning:
        debug.event("filtro", "aviso", result.warning)
