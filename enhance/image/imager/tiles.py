"""Tiled inference with feathered overlap and per-tile validation (lab's engine.py)."""
from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np

from imager.resample import block_mean

OVERLAP, BORDER, DROP = 48, 16, 8
ATTEMPTS = 4
MAX_DRIFT = 0.05                # a good tile, shrunk back, looks like its input
CHECK_CELLS = 16

Infer = Callable[[np.ndarray], np.ndarray]      # tile H x W x 3 -> sH x sW x 3


class BadTile(Exception):
    """A tile failed the sanity check repeatedly (Spanish message)."""


def starts(size: int, tile: int, overlap: int = OVERLAP) -> list[int]:
    """Evenly spread tile origins covering `size` with at least `overlap` between neighbours."""
    if size <= tile:
        return [0]
    count = math.ceil((size - tile) / (tile - overlap)) + 1
    return [round(i * (size - tile) / (count - 1)) for i in range(count)]


def _padded(size: int, tile: int) -> int:
    return max(size + 2 * BORDER, tile)


def count(height: int, width: int, tile: int) -> int:
    return len(starts(_padded(height, tile), tile)) * len(starts(_padded(width, tile), tile))


def _ramp(length: int, scale: int, first: bool, last: bool) -> np.ndarray:
    """Blend weight along one axis: the outer pixels of interior edges count almost nothing."""
    skip = DROP * scale
    span = max(OVERLAP * scale - 2 * skip, 1)
    up = np.clip((np.arange(length) - skip + 0.5) / span, 1e-4, 1).astype(np.float32)
    weight = np.ones(length, np.float32)
    if not first:
        weight *= up
    if not last:
        weight *= up[::-1]
    return weight


def sane(result: np.ndarray, source: np.ndarray, scale: int) -> bool:
    """Catches the GPU's silent failures: NaN, or a tile of coloured garbage."""
    if not np.isfinite(result).all():
        return False
    drift = block_mean(np.clip(result, 0, 1), scale) - source
    cell = source.shape[0] // CHECK_CELLS
    return bool(np.abs(block_mean(drift, cell)).mean() < MAX_DRIFT)


def _checked(infer: Infer, source: np.ndarray, scale: int,
             retried: Callable[[str], None], where: str) -> np.ndarray:
    for attempt in range(1, ATTEMPTS + 1):
        result = infer(source)
        if sane(result, source, scale):
            return result
        retried(f"tile {where} defectuoso (intento {attempt})")
    raise BadTile(f"un tile salió mal {ATTEMPTS} veces: la GPU está fallando")


def run(rgb: np.ndarray, infer: Infer, scale: int, *, tile: int, reduce: int = 1,
        on_tile: Callable[[int, int], None] = lambda done, total: None,
        on_retry: Callable[[str], None] = lambda message: None) -> np.ndarray:
    """Run `infer` (x`scale`) over `rgb` by tiles; the result is x(scale / reduce)."""
    height, width = rgb.shape[:2]
    ph, pw = _padded(height, tile), _padded(width, tile)
    padded = np.pad(rgb, ((BORDER, ph - height - BORDER), (BORDER, pw - width - BORDER), (0, 0)),
                    "symmetric")
    k = scale // reduce
    side = tile * k
    out = np.zeros((ph * k, pw * k, 3), np.float32)
    total_weight = np.zeros((ph * k, pw * k), np.float32)
    ys, xs = starts(ph, tile), starts(pw, tile)
    for row, y in enumerate(ys):
        wy = _ramp(side, k, row == 0, row == len(ys) - 1)
        for col, x in enumerate(xs):
            source = padded[y:y + tile, x:x + tile]
            result = _checked(infer, source, scale, on_retry, f"{row},{col}")
            weight = wy[:, None] * _ramp(side, k, col == 0, col == len(xs) - 1)[None, :]
            area = (slice(y * k, y * k + side), slice(x * k, x * k + side))
            out[area] += block_mean(result, reduce) * weight[..., None]
            total_weight[area] += weight
            on_tile(row * len(xs) + col + 1, len(ys) * len(xs))
    edge = BORDER * k
    crop = (slice(edge, edge + height * k), slice(edge, edge + width * k))
    result = out[crop]
    result /= total_weight[crop][..., None]
    return np.clip(result, 0, 1, out=result)
