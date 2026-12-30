"""Assemble the ffmpeg filtergraph of a grade, in a colorist's order.

Public API of the `enhancer.grading` package (re-exported by `__init__`):

- `schema.load_filters(directory, lut_dirs=()) -> FilterSet` (`.filters`, `.errors`),
  `FILTERS_DIR`, `fingerprint(grade)`, `is_identity(grade)`, the section dataclasses and `Grade`.
- `analysis.measure(src, info, run, samples=5) -> Measured` and
  `analysis.measure_frames(paths) -> Measured` (white balance gains and levels, measured once).
- `build_graph(grade, measured, *, vulkan) -> Graph` and `ffmpeg_args(graph)`.

A `Graph` has `chain` (a plain `-vf` string, "" when nothing applies), `extra_inputs` (extra
`-i` files; always empty today because a HaldCLUT is read inside the chain with `movie=`) and
`needs_vulkan`. To build a command:

    graph = build_graph(grade, measured, vulkan=has_vulkan)
    hw_args, input_args = ffmpeg_args(graph)
    cmd = [ffmpeg, *hw_args, "-i", src, *input_args, "-vf", graph.chain, ...encode args...]

(`hw_args` is `-init_hw_device vulkan=vk:0 -filter_hw_device vk` only when the chain uses the GPU.)

Order: 1 deflicker, deblock; 2 denoise (hqdn3d, or nlmeans on GPU/CPU); then the whole color
block in 16 bit (`gbrp16le`: colorlevels is broken in 10 bit): 3 measured white balance,
measured levels, zone tint; 4 exposure, temperature, tint, tone curve, haze,
contrast/saturation, vibrance,
user curve; 5 HSL;
6 color grade; 7 LUT; 8 texture, clarity; 9 cas; 10 deband; 11 vignette; 12 black and white;
back to `yuv420p10le`; 13 luma-only grain. If `measured` is None the automatic corrections are
skipped. For a single image (previews, photos) pass `for_still(grade)`: `antiparpadeo`
(deflicker) blanks a lone frame.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

from enhancer.grading import mapping
from enhancer.grading.analysis import Measured
from enhancer.grading.schema import Grade

WORKING_FORMAT = mapping.WORKING_FORMAT
OUTPUT_FORMAT = "yuv420p10le"
VULKAN_ARGS = ["-init_hw_device", "vulkan=vk:0", "-filter_hw_device", "vk"]


@dataclass(frozen=True)
class Graph:
    chain: str                          # filtergraph for -vf; "" when nothing applies
    extra_inputs: tuple[Path, ...]      # additional `-i` files (reserved; empty today)
    needs_vulkan: bool                  # the chain uses hwupload/libplacebo


def _join(parts: list[str]) -> str:
    return ",".join(part for part in parts if part)


def _prepare(grade: Grade, vulkan: bool) -> tuple[list[str], bool]:
    """Steps 1-2, run in the source format: technical fixes and denoise."""
    denoise, used = mapping.denoise(grade.detalle, vulkan=vulkan)
    return [mapping.deflicker(grade.correccion), mapping.deblock(grade.correccion), denoise], used


def _color(grade: Grade, measured: Measured | None) -> list[str]:
    """Steps 3-7: corrections, primaries, secondaries and look."""
    fix = grade.correccion
    auto: list[str] = []
    if measured is not None:
        if fix.balance_blancos_auto:
            auto.append(mapping.white_balance(measured.gains))
        if fix.niveles_auto:
            auto.append(mapping.levels(measured.black, measured.white))
    b = grade.basico
    return [
        *auto, mapping.zone_tint(fix),
        mapping.exposure(b), mapping.temperature(b), mapping.tint(b), mapping.basic_curve(b),
        mapping.haze_levels(b), mapping.eq(b), mapping.vibrance(b),
        mapping.user_curve(grade.curva),
        *mapping.color_mix(grade.mezcla_colores),
        mapping.color_grade(grade.gradacion_color),
        mapping.lut(grade.lut),
    ]


def _finish(grade: Grade, vulkan: bool) -> tuple[list[str], bool]:
    """Steps 8-12, still in the working format."""
    deband, used = mapping.deband(grade.detalle, vulkan=vulkan)
    parts = [mapping.luma_detail(grade.basico),
             mapping.sharpen(grade.detalle), deband, mapping.vignette(grade.efectos),
             mapping.black_and_white(grade.efectos)]
    return parts, used


def build_graph(grade: Grade, measured: Measured | None, *, vulkan: bool) -> Graph:
    """Translate `grade` into a filtergraph. `vulkan=False` falls back to CPU nlmeans/deband."""
    prepare, gpu_denoise = _prepare(grade, vulkan)
    color = [part for part in _color(grade, measured) if part]
    finish, gpu_deband = _finish(grade, vulkan)
    body = [part for part in [*color, *finish] if part]
    grain = mapping.grain(grade.efectos)
    parts = list(prepare)
    if body:
        parts += [f"format={WORKING_FORMAT}", *body, f"format={OUTPUT_FORMAT}"]
    if grain:
        parts += [f"format={OUTPUT_FORMAT}", grain] if not body else [grain]
    return Graph(_join(parts), (), gpu_denoise or gpu_deband)


def ffmpeg_args(graph: Graph) -> tuple[list[str], list[str]]:
    """Return (hardware args for before the inputs, extra input args after the main `-i`)."""
    hardware = list(VULKAN_ARGS) if graph.needs_vulkan else []
    inputs = [arg for path in graph.extra_inputs for arg in ("-i", str(path))]
    return hardware, inputs


def for_still(grade: Grade) -> Grade:
    """Grade for a single image: drops `antiparpadeo` (deflicker needs a sequence of frames)."""
    return dataclasses.replace(
        grade, correccion=dataclasses.replace(grade.correccion, antiparpadeo=False))
