"""Detector of the 8 px JPEG block grid (from the lab: lab/imagen/RESULTADOS.md)."""
from __future__ import annotations

import numpy as np

THRESHOLD = 1.3                 # blocky sources measured 1.36-1.44, clean ones 1.01-1.16
BLOCK = 8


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
