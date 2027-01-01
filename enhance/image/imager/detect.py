"""How damaged a JPEG is: the 8 px block grid (lab/imagen/RESULTADOS.md) and the quality its
quantization table stands for. Together they give how much de-JPEG the photo gets."""
from __future__ import annotations

from collections.abc import Mapping, Sequence

import numpy as np

# Grid score: no de-JPEG up to the first value, full from the second. Blocky sources measured
# 1.36-1.45, clean ones 1.01-1.16; a good quality-87 photo measured 1.32 and must be left alone.
GRID_RANGE = (1.33, 1.40)
# Estimated JPEG quality: no de-JPEG from the first value up, full from the second down.
QUALITY_RANGE = (75, 50)
IJG_LUMA_SUM = 3688             # sum of the standard luma table (quality 50)
BLOCK = 8


def jpeg_quality(tables: Mapping[int, Sequence[int]] | None) -> int | None:
    """Quality 1..100 (libjpeg's scale) of a JPEG from its luma quantization table."""
    if not tables or 0 not in tables:
        return None
    scale = 100 * sum(tables[0]) / IJG_LUMA_SUM
    quality = (200 - scale) / 2 if scale <= 100 else 5000 / scale
    return int(round(min(100.0, max(1.0, quality))))


def _ramp(value: float, start: float, full: float) -> float:
    return min(1.0, max(0.0, (value - start) / (full - start)))


def deblock_weight(score: float, quality: int | None = None) -> float:
    """Share (0..1) of the de-JPEG result: the worse of what the grid and the header say.
    A good header alone does not clear a photo: recompressed damage keeps its grid."""
    by_grid = _ramp(score, *GRID_RANGE)
    by_header = 0.0 if quality is None else _ramp(quality, *QUALITY_RANGE)
    return round(max(by_grid, by_header), 2)


def blockiness(rgb: np.ndarray) -> float:
    """Mean jump on the best of the 8 phases over the mean jump, on the weaker axis.

    1.0 = no grid. Trying every phase makes it independent of cropping."""
    gray = rgb.mean(axis=2, dtype=np.float32)
    if min(gray.shape) <= 2 * BLOCK:
        return 1.0
    scores = []
    for axis in (0, 1):
        jumps = np.abs(np.diff(gray, axis=axis)).mean(axis=1 - axis, dtype=np.float64)
        mean = jumps.mean()
        if mean <= 1e-9:
            return 1.0
        scores.append(max(jumps[phase::BLOCK].mean() for phase in range(BLOCK)) / mean)
    return float(min(scores))
