"""Suggest filters for a video from simple statistics of its preview frames (CPU only).

`analyze` computes `Metrics`; `recommend` applies `RULES`, most important first:

====================  ==================================  =================================
rule                  condition                           suggested filters
====================  ==================================  =================================
night with colours    mean < 0.32 and saturation > 0.45   neon-noche, energia, moody
dark and muted        mean < 0.32 and saturation < 0.30   luminoso, vivido, comercial
dark                  mean < 0.32, saturation in between  luminoso, claro-aireado, natural
warm indoor tint      red - blue > 0.10                   invierno, sobrio, pelicula-fria
cold tint             blue - red > 0.08                   hora-dorada, pelicula-calida
very bright           mean > 0.68                         sobrio, moody, documental
flat                  p95 - p5 luminance < 0.50           comercial, energia, editorial
muted colours         not dark and saturation < 0.22      vivido, comercial, ektar-vivo
noisy                 noise > 0.012                       invierno, claro-aireado, cine
fill up (good image)  always                              natural, documental, vivido
====================  ==================================  =================================

The first filter of every matching rule is taken, then the second ones, and so on, so two
problems get covered by different suggestions. Only filters of the loaded set are returned,
never `normal`.
"""
from __future__ import annotations

import tempfile
import threading
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from enhance_shared import tools
from enhance_shared.debug import NullDebug
from enhance_shared.grading.analysis import LUMA
from enhance_shared.grading.schema import NORMAL

COUNT = 3
SIDE = 96             # colour statistics: tiny frames are enough
CROP = 256            # noise: central crop at full resolution (scaling would erase it)
DARK, BRIGHT = 0.32, 0.68
NIGHT_SATURATION, DARK_MUTED_SATURATION, MUTED_SATURATION = 0.45, 0.30, 0.22
WARM, COLD = 0.10, -0.08
FLAT = 0.50
NOISY = 0.012
# The second difference in x and y amplifies white noise 6x; median |x| = 0.6745 sigma.
NOISE_SCALE = 6 * 0.6745


@dataclass(frozen=True)
class Metrics:
    mean: float         # mean luminance, 0..1
    low: float          # 5th luminance percentile
    high: float         # 95th luminance percentile
    saturation: float   # mean (max-min)/max of the pixels that are not near black
    warmth: float       # mean red - blue of the midtones: + warm, - cold
    noise: float        # approximate noise standard deviation, 0..1


@dataclass(frozen=True)
class Rule:
    reason: str
    applies: Callable[[Metrics], bool]
    filters: tuple[str, ...]


RULES = (
    Rule("escena nocturna con luces de colores",
         lambda m: m.mean < DARK and m.saturation > NIGHT_SATURATION,
         ("neon-noche", "energia", "moody")),
    Rule("video oscuro y apagado",
         lambda m: m.mean < DARK and m.saturation < DARK_MUTED_SATURATION,
         ("luminoso", "vivido", "comercial")),
    Rule("video oscuro",
         lambda m: m.mean < DARK and DARK_MUTED_SATURATION <= m.saturation <= NIGHT_SATURATION,
         ("luminoso", "claro-aireado", "natural")),
    Rule("tinte cálido de luz interior", lambda m: m.warmth > WARM,
         ("invierno", "sobrio", "pelicula-fria")),
    Rule("tinte frío azulado", lambda m: m.warmth < COLD,
         ("hora-dorada", "pelicula-calida", "natural")),
    Rule("imagen muy clara", lambda m: m.mean > BRIGHT, ("sobrio", "moody", "documental")),
    Rule("imagen plana, poco contraste", lambda m: m.high - m.low < FLAT,
         ("comercial", "energia", "editorial")),
    Rule("colores apagados",
         lambda m: m.mean >= DARK and m.saturation < MUTED_SATURATION,
         ("vivido", "comercial", "ektar-vivo")),
    Rule("imagen con ruido: limpia el grano", lambda m: m.noise > NOISY,
         ("invierno", "claro-aireado", "cine")),
)
FALLBACK = Rule("buen color: realce suave", lambda m: True,
                ("natural", "documental", "vivido", "comercial"))


def _noise(gray: np.ndarray) -> float:
    """Median of the second difference in x and y: ignores edges and gradients."""
    d = gray[:, :-2] - 2 * gray[:, 1:-1] + gray[:, 2:]
    d = d[:-2] - 2 * d[1:-1] + d[2:]
    return float(np.median(np.abs(d)) / NOISE_SCALE) if d.size else 0.0


def measure_pixels(colour: np.ndarray, grays: Sequence[np.ndarray]) -> Metrics:
    """`colour`: N x 3 RGB pixels in 0..1; `grays`: 2-D luminance crops in 0..1."""
    luma = colour @ LUMA
    low, high = (float(v) for v in np.percentile(luma, (5, 95)))
    top = colour.max(axis=1)
    lit = top > 0.10
    saturation = ((top - colour.min(axis=1))[lit] / top[lit]).mean() if lit.any() else 0.0
    mid = colour[(luma > 0.06) & (luma < 0.94)]
    warmth = (mid[:, 0] - mid[:, 2]).mean() if len(mid) else 0.0
    noise = float(np.median([_noise(g) for g in grays])) if grays else 0.0
    return Metrics(float(luma.mean()), low, high, float(saturation), float(warmth), noise)


def analyze(frames: Sequence[Path], cancel: threading.Event | None = None) -> Metrics:
    """Decode the preview frames (images) with ffmpeg and measure them."""
    cancel = cancel or threading.Event()
    colour, grays = [], []
    with tempfile.TemporaryDirectory(prefix="enhance-recommend-") as tmp:
        out = Path(tmp) / "frame.raw"

        def decode(source: Path, vf: str, pix_fmt: str) -> np.ndarray:
            tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-i", source, "-frames:v", "1",
                       "-vf", vf, "-pix_fmt", pix_fmt, "-f", "rawvideo", out], cancel=cancel)
            return np.fromfile(out, dtype=np.uint8).astype(np.float64) / 255.0

        # Frames smaller than the crop are used whole (no padding: it would hide the noise).
        width, height = f"min(iw,{CROP})", f"min(ih,{CROP})"
        for frame in frames:
            colour.append(decode(frame, f"scale={SIDE}:{SIDE}", "rgb24").reshape(-1, 3))
            raw = decode(frame, f"format=gray,crop='{width}':'{height}',"
                                f"scale={CROP}:{CROP}:flags=neighbor", "gray")
            grays.append(raw.reshape(CROP, CROP))
    return measure_pixels(np.concatenate(colour), grays)


def recommend(metrics: Metrics, available: Iterable[str],
              debug: NullDebug | None = None) -> dict[str, str]:
    """Up to `COUNT` filters of `available` mapped to the Spanish reason, best first."""
    names = set(available) - {NORMAL}
    matching = [rule for rule in RULES if rule.applies(metrics)]
    picked: dict[str, str] = {}
    for group in (matching, [FALLBACK]):
        for position in range(max((len(rule.filters) for rule in group), default=0)):
            for rule in group:
                if len(picked) < COUNT and position < len(rule.filters):
                    if rule.filters[position] in names:
                        picked.setdefault(rule.filters[position], rule.reason)
    if debug is not None and debug.enabled:
        _record(debug, metrics, names, matching, picked)
    return picked


def _record(debug: NullDebug, metrics: Metrics, names: set[str], matching: Sequence[Rule],
            picked: dict[str, str]) -> None:
    """Metrics, then each filter with the rules that propose it (its score)."""
    for key, value in vars(metrics).items():
        debug.event("recomendacion", key, round(value, 4))
    for name in sorted(names):
        reasons = [rule.reason for rule in matching if name in rule.filters]
        chosen = " · recomendado" if name in picked else ""
        debug.event("recomendacion", f"filtro {name}",
                    f"{len(reasons)} regla(s){chosen}" + "".join(f" · {r}" for r in reasons))
