"""Area (box) downscaling in float32, without extra libraries."""
from __future__ import annotations

import numpy as np


def _weights(source: int, target: int) -> tuple[np.ndarray, np.ndarray]:
    """For each output pixel, the input indices it covers and the share of each (they add 1)."""
    step = source / target
    start = np.arange(target) * step
    first = np.floor(start).astype(np.int64)
    taps = int(np.ceil(step)) + 1
    index = first[:, None] + np.arange(taps)[None, :]
    cover = np.clip(np.minimum(index + 1, (start + step)[:, None])
                    - np.maximum(index, start[:, None]), 0, None)
    return np.minimum(index, source - 1), (cover / step).astype(np.float32)


def _along(pixels: np.ndarray, target: int, axis: int) -> np.ndarray:
    if pixels.shape[axis] == target:
        return pixels
    index, weight = _weights(pixels.shape[axis], target)
    shape = [1] * pixels.ndim
    shape[axis] = target
    out: np.ndarray | None = None
    for tap in range(index.shape[1]):
        part = np.take(pixels, index[:, tap], axis=axis)
        part *= weight[:, tap].reshape(shape)
        out = part if out is None else np.add(out, part, out=out)
    assert out is not None
    return out


def area_downscale(pixels: np.ndarray, width: int, height: int) -> np.ndarray:
    """H x W x C float32 reduced to `height` x `width` by area averaging (never enlarges)."""
    if width > pixels.shape[1] or height > pixels.shape[0]:
        raise ValueError("area_downscale no amplía")
    return _along(_along(pixels, height, 0), width, 1)


def block_mean(pixels: np.ndarray, factor: int) -> np.ndarray:
    """Exact area reduction by an integer factor (sides must be multiples of it)."""
    if factor == 1:
        return pixels
    h, w, c = pixels.shape
    blocks = pixels.reshape(h // factor, factor, w // factor, factor, c)
    return blocks.mean(axis=(1, 3), dtype=np.float32)
