"""Large frames go through the network in overlapping tiles, so that one inference stays small
enough for the integrated GPU (a whole 720x1280 frame x4 next to another one hung it).

All tiles have the same size (the network is built for one). Neighbours are cross-faded over
their overlap, ignoring the outer `DROP` pixels, which the network computes with little context.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

OVERLAP = 48                # input pixels shared by neighbours (at least)
DROP = 8                    # outer pixels of an inner edge that do not count
ONE_PIECE = 600_000         # input pixels up to which the frame is not split
TWO_PIECES = 1_300_000      # up to here two tiles along the long side; above, 2 x 2


@dataclass(frozen=True)
class Layout:
    height: int             # input frame
    width: int
    tile_height: int
    tile_width: int
    tops: tuple[int, ...]
    lefts: tuple[int, ...]

    @property
    def count(self) -> int:
        return len(self.tops) * len(self.lefts)

    def split(self, frame: np.ndarray) -> list[np.ndarray]:
        """Row by row."""
        return [np.ascontiguousarray(frame[y:y + self.tile_height, x:x + self.tile_width])
                for y in self.tops for x in self.lefts]

    def stitch(self, outputs: list[np.ndarray], scale: int) -> np.ndarray:
        """The x`scale` frame from the x`scale` tiles, in `split` order."""
        across = len(self.lefts)
        rows = []
        for start in range(0, len(outputs), across):
            row = outputs[start]
            for left, tile in zip(self.lefts[1:], outputs[start + 1:start + across], strict=True):
                row = _join(row, tile, left * scale, DROP * scale, axis=1)
            rows.append(row)
        full = rows[0]
        for top, row in zip(self.tops[1:], rows[1:], strict=True):
            full = _join(full, row, top * scale, DROP * scale, axis=0)
        return full


def _join(first: np.ndarray, second: np.ndarray, offset: int, drop: int,
          axis: int) -> np.ndarray:
    """`second` starts at `offset` of `first` along `axis`: cross-fade what they share."""
    shared = first.shape[axis] - offset
    shape = list(first.shape)
    shape[axis] = offset + second.shape[axis]
    out = np.empty(shape, np.uint8)

    def cut(start: int, stop: int) -> tuple[slice, ...]:
        return (slice(None),) * axis + (slice(start, stop),)

    out[cut(0, offset)] = first[cut(0, offset)]
    out[cut(first.shape[axis], shape[axis])] = second[cut(shared, second.shape[axis])]
    span = max(shared - 2 * drop, 1)
    ramp = np.clip((np.arange(shared) - drop + 0.5) / span, 0.0, 1.0)
    weight = np.rint(ramp * 256).astype(np.uint16).reshape(
        [shared if i == axis else 1 for i in range(first.ndim)])
    mixed = first[cut(offset, first.shape[axis])] * (256 - weight)       # uint16, no overflow:
    mixed += second[cut(0, shared)] * weight                             # 255 * 256 + 128
    mixed += 128
    mixed >>= 8
    out[cut(offset, first.shape[axis])] = mixed
    return out


def _axis(size: int, pieces: int) -> tuple[int, tuple[int, ...]]:
    """(tile length, origins) of `pieces` tiles (1 or 2) covering `size`."""
    if pieces == 1:
        return size, (0,)
    length = (size + OVERLAP + 3) // 4 * 2          # half of size + overlap, rounded up to even
    return length, (0, size - length)


def layout(height: int, width: int) -> Layout | None:
    """Tiles for this input size, None when it is small enough to go whole."""
    pixels = height * width
    if pixels <= ONE_PIECE:
        return None
    if pixels > TWO_PIECES:
        down, across = 2, 2
    else:
        down, across = (2, 1) if height >= width else (1, 2)
    tile_height, tops = _axis(height, down)
    tile_width, lefts = _axis(width, across)
    return Layout(height, width, tile_height, tile_width, tops, lefts)
