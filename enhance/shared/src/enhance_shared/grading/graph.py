"""Assemble the ffmpeg filtergraph of a grade, in a colorist's order.

Public API of the `enhance_shared.grading` package (re-exported by `__init__`):

- `schema.load_filters(directory, lut_dirs=()) -> FilterSet` (`.filters`, `.errors`),
  `FILTERS_DIR`, `fingerprint(grade)`, `is_identity(grade)`, the section dataclasses and `Grade`.
- `analysis.measure(src, info, run, samples=5) -> Measured` and
  `analysis.measure_frames(paths) -> Measured` (white balance gains and levels, measured once).
- `build_graph(grade, measured, *, vulkan) -> Graph` and `ffmpeg_args(graph)`.
- `lut.prepare(...)` bakes the point-wise color block into a cached HaldCLUT that `baked=` swaps
  in for those operations (video only; the live chain is the fallback and what stills use).
- `build_pre` / `build_post` split that graph in two (technical correction before the AI, look
  at chunk assembly); `Share` + `build_share` say which part a stage absorbs.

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
6 color grade; 7 LUT and the protection shoulder/toe;
8 texture, clarity; 9 cas; 10 deband; 11 vignette; 12 black and white;
back to `yuv420p10le`; 13 luma-only grain. If `measured` is None the automatic corrections are
skipped. For a single image (previews, photos) pass `for_still(grade)`: `antiparpadeo`
(deflicker) blanks a lone frame.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass
from pathlib import Path

from enhance_shared.grading import mapping
from enhance_shared.grading.analysis import Measured
from enhance_shared.grading.schema import Grade

WORKING_FORMAT = mapping.WORKING_FORMAT
OUTPUT_FORMAT = "yuv420p10le"
PRE_OUTPUT_FORMAT = "rgb24"          # what the extracted PNG frames hold
VULKAN_ARGS = ["-init_hw_device", "vulkan=vk:0", "-filter_hw_device", "vk"]


@dataclass(frozen=True)
class Graph:
    chain: str                          # filtergraph for -vf; "" when nothing applies
    extra_inputs: tuple[Path, ...]      # additional `-i` files (reserved; empty today)
    needs_vulkan: bool                  # the chain uses hwupload/libplacebo


def _join(parts: list[str]) -> str:
    return ",".join(part for part in parts if part)


def _prepare(grade: Grade, vulkan: bool,
             research: int = mapping.NLMEANS_RESEARCH) -> tuple[list[str], bool]:
    """Steps 1-2, run in the source format: technical fixes and denoise."""
    denoise, used = mapping.denoise(grade.detalle, vulkan=vulkan, research=research)
    return [mapping.deflicker(grade.correccion), mapping.deblock(grade.correccion), denoise], used


def _fixes(grade: Grade, measured: Measured | None) -> list[str]:
    """Step 3, technical color corrections: measured white balance and levels, zone tint."""
    fix = grade.correccion
    auto: list[str] = []
    if measured is not None:
        if fix.balance_blancos_auto:
            auto.append(mapping.white_balance(measured.gains))
        if fix.niveles_auto:
            auto.append(mapping.levels(measured.black, measured.white))
    return [*auto, mapping.zone_tint(fix)]


def _look(grade: Grade) -> list[str]:
    """Steps 4-7: primaries, secondaries and look."""
    b = grade.basico
    return [
        mapping.exposure(b), mapping.temperature(b), mapping.tint(b), mapping.basic_curve(b),
        mapping.haze_levels(b), mapping.contrast_curve(b), mapping.eq(b),
        mapping.vibrance(b),
        mapping.user_curve(grade.curva),
        *mapping.color_mix(grade.mezcla_colores),
        mapping.color_grade(grade.gradacion_color),
        mapping.lut(grade.lut),
    ]


def _protection(grade: Grade, measured: Measured | None, protect: bool) -> list[str]:
    """Shoulder and toe, only for a grade that changes colour (never for `normal`)."""
    changes = protect and any([*_fixes(grade, measured), *_look(grade)])
    return [mapping.shoulder_toe()] if changes else []


def _finish(grade: Grade, vulkan: bool) -> tuple[list[str], bool]:
    """Steps 8-12, still in the working format."""
    deband, used = mapping.deband(grade.detalle, vulkan=vulkan)
    parts = [mapping.luma_detail(grade.basico),
             mapping.sharpen(grade.detalle), deband, mapping.vignette(grade.efectos),
             mapping.black_and_white(grade.efectos)]
    return parts, used


def point_ops(grade: Grade, measured: Measured | None, scope: str, *,
              protect: bool = True) -> list[str]:
    """The point-wise color operations (each maps a pixel color independently of its neighbours,
    its position and the frame number) of `scope`: "pre" (technical fixes), "post" (the look) or
    "all". They are contiguous in the graph, so a LUT baked from them keeps the order.
    With `protect`, the look ends in the highlight shoulder and shadow toe."""
    fixes = [part for part in _fixes(grade, measured) if part]
    look = [part for part in _look(grade) if part]
    look += _protection(grade, measured, protect)
    return {"pre": fixes, "post": look, "all": [*fixes, *look]}[scope]


def lut_step(baked: Path) -> str:
    """Filter segment applying a baked HaldCLUT in the working format (read with `movie=`).
    haldclut reads planar gbr formats with the planes swapped, so it runs in packed rgb48le."""
    return (f"format={mapping.HALD_FORMAT}[m];movie={mapping.quote(baked)},"
            f"format={mapping.HALD_FORMAT}[h];[m][h]haldclut=interp=tetrahedral,"
            f"format={WORKING_FORMAT}")


def _compose(prepare: list[str], body: list[str], grain: str) -> str:
    """prepare (source format) + body in the working format + grain."""
    body = [part for part in body if part]
    parts = list(prepare)
    if body:
        enter = [] if body[0].startswith(f"format={mapping.HALD_FORMAT}[m]") else [
            f"format={WORKING_FORMAT}"]
        parts += [*enter, *body, f"format={OUTPUT_FORMAT}"]
    if grain:
        parts += [f"format={OUTPUT_FORMAT}", grain] if not body else [grain]
    return _join(parts)


def build_graph(grade: Grade, measured: Measured | None, *, vulkan: bool,
                baked: Path | None = None, research: int = mapping.NLMEANS_RESEARCH,
                protect: bool = True) -> Graph:
    """Translate `grade` into a filtergraph. `vulkan=False` falls back to CPU nlmeans/deband.
    `baked` is a HaldCLUT of `point_ops(..., "all")` (see `lut.py`) that replaces them."""
    prepare, gpu_denoise = _prepare(grade, vulkan, research)
    finish, gpu_deband = _finish(grade, vulkan)
    color = [lut_step(baked)] if baked else point_ops(grade, measured, "all", protect=protect)
    body = [*color, *finish]
    chain = _compose(prepare, body, mapping.grain(grade.efectos))
    return Graph(chain, (), gpu_denoise or gpu_deband)


def build_pre(grade: Grade, measured: Measured | None, *, vulkan: bool,
              baked: Path | None = None, research: int = mapping.NLMEANS_RESEARCH) -> Graph:
    """Technical correction applied before the AI: deflicker, deblock, denoise and the measured
    white balance / levels / zone tint. Outputs `rgb24` when the color block runs (PNG frames)."""
    prepare, gpu = _prepare(grade, vulkan, research)
    fixes = [lut_step(baked)] if baked else [part for part in _fixes(grade, measured) if part]
    parts = list(prepare)
    if fixes:
        parts += [f"format={WORKING_FORMAT}", *fixes, f"format={PRE_OUTPUT_FORMAT}"]
    return Graph(_join(parts), (), gpu)


def build_post(grade: Grade, measured: Measured | None, *, vulkan: bool,
               baked: Path | None = None, protect: bool = True) -> Graph:
    """The look, applied while assembling a chunk: everything `build_pre` does not cover.
    `build_pre` + `build_post` do the same work as `build_graph`, without repeating a step."""
    finish, gpu = _finish(grade, vulkan)
    look = [lut_step(baked)] if baked else point_ops(grade, measured, "post", protect=protect)
    chain = _compose([], [*look, *finish], mapping.grain(grade.efectos))
    return Graph(chain, (), gpu)


@dataclass(frozen=True)
class Share:
    """The part of a filter that a stage absorbs: `pre` (before the AI) and/or `post` (look)."""

    grade: Grade
    measured: Measured | None
    pre: bool
    post: bool
    protect: bool = True    # highlight shoulder and shadow toe (off with --sin-proteccion)

    def whole(self) -> bool:
        return self.pre and self.post


def share_scope(share: Share) -> str:
    """Which point-wise block `share` covers: "all", "pre" or "post"."""
    return "all" if share.whole() else "pre" if share.pre else "post"


def build_share(share: Share, *, vulkan: bool, baked: Path | None = None,
                research: int = mapping.NLMEANS_RESEARCH) -> Graph:
    """Graph for what `share` covers: pre+post together is exactly `build_graph`.
    `baked` is the LUT of `share_scope(share)`."""
    if share.whole():
        return build_graph(share.grade, share.measured, vulkan=vulkan, baked=baked,
                           research=research, protect=share.protect)
    if share.pre:
        return build_pre(share.grade, share.measured, vulkan=vulkan, baked=baked,
                         research=research)
    return build_post(share.grade, share.measured, vulkan=vulkan, baked=baked,
                      protect=share.protect)


def ffmpeg_args(graph: Graph) -> tuple[list[str], list[str]]:
    """Return (hardware args for before the inputs, extra input args after the main `-i`)."""
    hardware = list(VULKAN_ARGS) if graph.needs_vulkan else []
    inputs = [arg for path in graph.extra_inputs for arg in ("-i", str(path))]
    return hardware, inputs


def for_still(grade: Grade) -> Grade:
    """Grade for a single image: drops `antiparpadeo` (deflicker needs a sequence of frames)."""
    return dataclasses.replace(
        grade, correccion=dataclasses.replace(grade.correccion, antiparpadeo=False))
