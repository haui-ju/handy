"""Detail transfer: gives the AI result back the fine texture of the original.

The networks flatten stone, wood, skin or cloth into smooth planes with drawn edges. The high
frequencies of the source (luma only, so no colour noise) are upscaled with lanczos and added on
top of the AI output. A soft limit keeps strong edges (already sharp in the AI result) from
getting halos. The source given is the one the networks saw, so a removed block grid stays out.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

AMOUNT = 0.7            # share of the source's fine detail added back
SIGMA = 1.0             # source pixels: what is finer than this counts as detail
LIMIT = 0.035           # soft limit of the added detail (0..1), so edges get no halos
LUMA = np.array([0.299, 0.587, 0.114], np.float32)


def _blur(plane: np.ndarray, sigma: float) -> np.ndarray:
    """Separable gaussian with mirrored borders."""
    radius = max(1, int(3 * sigma + 0.5))
    kernel = np.exp(-0.5 * (np.arange(-radius, radius + 1) / sigma) ** 2)
    kernel = (kernel / kernel.sum()).astype(np.float32)
    for axis in (0, 1):
        pad = [(radius, radius) if a == axis else (0, 0) for a in (0, 1)]
        padded = np.pad(plane, pad, "symmetric")
        size = plane.shape[axis]
        plane = sum(weight * (padded[i:i + size] if axis == 0 else padded[:, i:i + size])
                    for i, weight in enumerate(kernel))
    return plane


def residual(source: np.ndarray, sigma: float = SIGMA, limit: float = LIMIT) -> np.ndarray:
    """Soft-limited fine detail of `source` (H x W x 3), one float32 plane."""
    luma = source @ LUMA
    return limit * np.tanh((luma - _blur(luma, sigma)) / limit)


def transfer(output: np.ndarray, source: np.ndarray, *, amount: float = AMOUNT,
             sigma: float = SIGMA, limit: float = LIMIT) -> np.ndarray:
    """`output` (the enlarged result, H' x W' x 3) plus the fine detail of `source`."""
    if amount <= 0:
        return output
    height, width = output.shape[:2]
    fine = Image.fromarray(residual(source, sigma, limit).astype(np.float32))
    enlarged = np.asarray(fine.resize((width, height), Image.Resampling.LANCZOS), np.float32)
    result = output + (amount * enlarged)[..., None]
    return np.clip(result, 0, 1, out=result)
