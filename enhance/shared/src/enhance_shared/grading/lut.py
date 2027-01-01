"""Bake the point-wise color block of a grade into a HaldCLUT and cache it.

The color operations of a grade (white balance, levels, exposure, curves, eq, HSL, ...) map each
pixel color independently, so a whole chain of them is one color-to-color function. Running it
once over an identity HaldCLUT (`haldclutsrc`, 16 bit) and applying the result with
`haldclut=interp=tetrahedral` costs a fraction of running every filter on every frame
(measured 6x faster on a 56 s clip).

`prepare` returns the path of the baked PNG (cached under the file's workdir, keyed by the
point-wise chain, which already carries the grade and the measured values, plus the user's LUT
file) or `None` when there is nothing worth baking or baking failed; callers then keep the live
chain, which gives the same picture more slowly.
"""
from __future__ import annotations

import hashlib
from collections.abc import Callable
from pathlib import Path

import numpy as np

from enhance_shared import tools
from enhance_shared.grading import mapping
from enhance_shared.grading.analysis import Measured
from enhance_shared.grading.graph import point_ops
from enhance_shared.grading.schema import Grade

LEVEL = 8                    # HaldCLUT level: a 64^3 grid in a 512x512 image
MIN_OPS = 2                  # a single point-wise filter is already cheap: do not bake it
CACHE_DIR = "lut"
BAKE_FORMAT_IN, BAKE_FORMAT_OUT = mapping.WORKING_FORMAT, "rgb48le"

Run = Callable[..., None]


def bake_chain(ops: list[str]) -> str:
    """Filter chain run over the identity image: the point-wise operations in graph order."""
    return ",".join([f"format={BAKE_FORMAT_IN}", *ops, f"format={BAKE_FORMAT_OUT}"])


def _lut_stamp(grade: Grade) -> str:
    """Identity of the user's LUT file (its path is in the chain; this adds size and mtime)."""
    path = grade.lut.path
    if path is None or not path.exists():
        return ""
    stat = path.stat()
    return f"{stat.st_size}:{stat.st_mtime_ns}"


def cache_key(chain: str, level: int, stamp: str = "") -> str:
    """Stable key: any change in the chain (grade or measured values), level or LUT file."""
    return hashlib.sha1(f"{level}|{chain}|{stamp}".encode()).hexdigest()[:16]


def identity_raw(level: int) -> bytes:
    """Identity HaldCLUT as raw rgb48le: exact 16-bit grid values (`haldclutsrc` is only 8 bit,
    which puts every node up to half a level off). Pixel i holds r = i % n, g = i // n % n,
    b = i // n^2 with n = level^2."""
    n = level * level
    index = np.arange(n ** 3)
    grid = np.stack([index % n, index // n % n, index // (n * n)], axis=1)
    return np.round(grid * (65535 / (n - 1))).astype("<u2").tobytes()


def bake_command(chain: str, out: Path, level: int = LEVEL, *,
                 identity: Path | None = None) -> list[str | Path]:
    """ffmpeg command baking `chain` over the identity grid (`identity` raw file, else the 8-bit
    `haldclutsrc`)."""
    side = level ** 3
    source = (["-f", "rawvideo", "-pixel_format", "rgb48le", "-video_size", f"{side}x{side}",
               "-i", identity] if identity else ["-f", "lavfi", "-i", f"haldclutsrc=level={level}"])
    return [tools.find("ffmpeg"), "-v", "error", "-nostdin", "-y", *source,
            "-frames:v", "1", "-vf", chain, out]


def prepare(grade: Grade, measured: Measured | None, scope: str, workdir: Path, run: Run, *,
            level: int = LEVEL, protect: bool = True) -> Path | None:
    """Baked HaldCLUT for the point-wise `scope` block ("pre", "post" or "all"), or None."""
    ops = point_ops(grade, measured, scope, protect=protect)
    if len(ops) < MIN_OPS:
        return None
    chain = bake_chain(ops)
    folder = workdir / CACHE_DIR
    final = (folder / f"{scope}-{cache_key(chain, level, _lut_stamp(grade))}.png").resolve()
    if final.exists():
        return final
    folder.mkdir(parents=True, exist_ok=True)
    partial = final.with_name(final.stem + ".part.png")
    try:
        raw = folder / f"identity-{level}.raw"
        if not raw.exists():
            raw.write_bytes(identity_raw(level))
        run(bake_command(chain, partial, level, identity=raw))
        partial.replace(final)
    except tools.ToolFailed:
        partial.unlink(missing_ok=True)
        return None
    return final
