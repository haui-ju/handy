"""Video stabilization building blocks (libvidstab): strengths, analysis, per-chunk transforms.

Standalone and stateless: commands are returned or executed through a `run` callable that is
compatible with `StageContext.run` (so every process still goes through tools.py).

Chunk alignment (see openspec/changes/estabilizacion/design.md): motion is analysed ONCE over the
whole video into an ASCII .trf (one `Frame N (...)` line per frame). To stabilize one chunk
without a jump at its borders we decode `margin` extra frames on each side, give vidstabtransform
only the matching slice of the .trf (renumbered from 1), force the zoom computed once for the
whole video (optzoom=0 + zoom=Z) and drop the lead-in frames with `trim`. The gaussian smoothing
only looks `smoothing` frames away, so with margin >= smoothing the result equals the one-pass
result.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from enhance_shared import tools

DEFAULT_STRENGTH = "normal"
TRF_NAME = "motion.trf"
TRF_TRIPOD_NAME = "motion-tripod.trf"
ZOOM_SUFFIX = ".zoom"
TRF_HEADER = "VID.STAB 1"
FRAME_LINE = re.compile(r"^Frame \d+ ")
FINAL_ZOOM = re.compile(r"Final zoom:\s*(-?\d+(?:\.\d+)?)")
LM = re.compile(r"\(LM (-?\d+) (-?\d+) ")
MARGIN_EXTRA = 2             # frames beyond `smoothing` kept as lead-in/lead-out

Run = Callable[..., None]    # ctx.run-compatible: run(cmd, on_line=..., cwd=...)


@dataclass(frozen=True)
class Strength:
    """vidstab parameters of one stabilization strength."""

    smoothing: int           # frames on each side used to smooth the camera path
    tripod: bool = False     # lock the camera to the reference frame (analysis and transform)


STRENGTHS: dict[str, Strength] = {
    "suave": Strength(smoothing=6),
    "normal": Strength(smoothing=15),
    "fuerte": Strength(smoothing=45),
    "tripode": Strength(smoothing=0, tripod=True),
}
ALIASES = {"stabilize": "normal"}
LADDER = ("tripode", "fuerte", "normal", "suave")    # from the most zoom to the least
DEFAULT_ZOOM_MAX = 8                                 # percent
ZOOM_MAX_RANGE = (0, 30)                             # the upper end means "no cap"


@dataclass(frozen=True)
class MotionStats:
    """Estimated correction applied: pixels the picture is moved (mean/max) and zoom in percent."""

    frames: int
    mean_px: float
    max_px: float
    zoom_percent: float
    requested: str = ""                            # strength the user asked for
    used: str = ""                                 # strength applied after the zoom cap
    zoom_max: int = ZOOM_MAX_RANGE[1]
    tried: tuple[tuple[str, float], ...] = ()      # (strength, zoom percent) probed, in order


@dataclass(frozen=True)
class Selection:
    """Strength chosen for one video so the zoom stays under the cap."""

    requested: str
    used: str
    strength: Strength
    trf: Path
    zoom: float                                    # percent
    zoom_max: int
    tried: tuple[tuple[str, float], ...]

    def stats(self) -> MotionStats:
        return replace(motion_stats(self.trf, self.strength, self.zoom),
                       requested=self.requested, used=self.used, zoom_max=self.zoom_max,
                       tried=self.tried)


class StabilizeError(Exception):
    """The stabilization data is missing or unusable (Spanish message)."""


class StabilizeUnavailable(StabilizeError):
    """ffmpeg lacks libvidstab (Spanish message)."""


ANALYSIS_COST = 0.3          # CPU seconds per video second at 1080p (vidstabdetect, measured)
REFERENCE_PIXELS = 1920 * 1080


def analysis_weight(duration: float | None, width: int, height: int) -> float:
    """Estimated seconds of the one-time motion analysis (used by the planner)."""
    return (duration or 0.0) * width * height / REFERENCE_PIXELS * ANALYSIS_COST


def require(run: Run) -> None:
    """Fail early (Spanish message) when this ffmpeg has no libvidstab."""
    lines: list[str] = []
    run([tools.find("ffmpeg"), "-hide_banner", "-filters"], on_line=lines.append)
    if not any("vidstabdetect" in line for line in lines):
        raise StabilizeUnavailable(
            "Este ffmpeg no incluye libvidstab, necesaria para --estabilizar. "
            "Ejecuta `python3 enhance.py doctor` para ver cómo instalarla."
        )


STEP_RESULT = "estabilización"     # step name of the result event (carries stats, no progress)


def describe(stats: MotionStats) -> str:
    """One-line Spanish summary of the correction, for the log and the final summary."""
    text = (f"zoom {_number(stats.zoom_percent)} %, movimiento corregido medio "
            f"{_number(stats.mean_px)} px (máx {_number(stats.max_px)} px)")
    if stats.used != stats.requested:
        text += (f" · intensidad {stats.used} en lugar de {stats.requested} "
                 f"(tope de zoom {stats.zoom_max} %)")
    return text


def cap_warning(stats: MotionStats) -> str | None:
    """Spanish notice when the zoom cap changed the strength or could not be met."""
    zoom = f"{_number(stats.zoom_percent)} %"
    if _over(stats.zoom_percent, stats.zoom_max):
        return (f"Estabilización: ni `suave` respeta el tope de {stats.zoom_max} %; se usa "
                f"`{stats.used}` con {zoom} de zoom.")
    if stats.used != stats.requested:
        wanted = stats.tried[0][1]
        return (f"Estabilización: `{stats.requested}` necesitaba {_number(wanted)} % de zoom "
                f"(tope {stats.zoom_max} %); se usa `{stats.used}` con {zoom}.")
    return None


def _over(zoom: float, zoom_max: int) -> bool:
    return zoom_max < ZOOM_MAX_RANGE[1] and zoom > zoom_max + 1e-6


def _number(value: float) -> str:
    return f"{value:.1f}".replace(".", ",")


def resolve(name: str | None) -> Strength:
    """Strength by name (None or the legacy flag means `normal`)."""
    key = DEFAULT_STRENGTH if name is None else ALIASES.get(name, name)
    if key not in STRENGTHS:
        raise StabilizeError(
            f"Estabilización desconocida '{name}'. Opciones: {', '.join(STRENGTHS)}."
        )
    return STRENGTHS[key]


def margin(strength: Strength) -> int:
    """Extra frames decoded on each side of a chunk so smoothing sees its whole window."""
    return strength.smoothing + MARGIN_EXTRA


def trf_name(strength: Strength) -> str:
    """Analysis file name; strengths with the same analysis share it (cache across strengths)."""
    return TRF_TRIPOD_NAME if strength.tripod else TRF_NAME


def detect_filter(strength: Strength, *, result: str, fps: str | None = None) -> str:
    """Analysis filter chain; `fps` pins frame numbering to the one used when extracting chunks."""
    detect = f"vidstabdetect=shakiness=5:accuracy=15:result={result}:fileformat=ascii"
    if strength.tripod:
        detect += ":tripod=1"
    return f"fps={fps},{detect}" if fps else detect


def detect_command(src: Path, strength: Strength, *, result: str, fps: str | None = None
                   ) -> list[str | Path]:
    """ffmpeg command that analyses the whole video (run with cwd = the .trf folder)."""
    return [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-i", src.resolve(),
            "-vf", detect_filter(strength, result=result, fps=fps), "-an",
            "-progress", "pipe:1", "-nostats", "-f", "null", "-"]


def is_analyzed(workdir: Path, strength: Strength) -> bool:
    """True when the analysis of this video is already cached in `workdir`."""
    return (workdir / trf_name(strength)).is_file()


def analyze(src: Path, workdir: Path, strength: Strength, run: Run, *, fps: str | None = None,
            on_line: Callable[[str], None] | None = None) -> Path:
    """Motion analysis once per video, cached in `workdir`; returns the .trf (resume-safe)."""
    trf = workdir / trf_name(strength)
    if trf.is_file():
        return trf
    workdir.mkdir(parents=True, exist_ok=True)
    part = workdir / (trf.name + ".part")
    part.unlink(missing_ok=True)
    run(detect_command(src, strength, result=part.name, fps=fps), on_line=on_line, cwd=workdir)
    part.rename(trf)
    return trf


def transform_filter(trf: str | Path, strength: Strength, *, zoom: float | None = None) -> str:
    """vidstabtransform for a whole video (`zoom` None: vidstab picks the optimal static zoom)."""
    if strength.tripod:
        mode = ":tripod=1"
    else:
        mode = f":smoothing={strength.smoothing}:optalgo=gauss"
    zoom_part = ":optzoom=1" if zoom is None else f":optzoom=0:zoom={zoom:.6f}"
    return f"vidstabtransform=input={trf}{mode}{zoom_part}:interpol=bicubic"


def zoom_command(src: Path, trf: Path, strength: Strength) -> list[str | Path]:
    """Decode one frame so vidstabtransform logs the `Final zoom` it computed for the whole path."""
    return [tools.find("ffmpeg"), "-hide_banner", "-nostdin", "-y", "-i", src.resolve(),
            "-frames:v", "1", "-vf", transform_filter(trf.resolve(), strength), "-an",
            "-f", "null", "-"]


def parse_zoom(lines: Sequence[str]) -> float | None:
    """Percent zoom from vidstabtransform's `Final zoom: X` log line, if present."""
    for line in lines:
        match = FINAL_ZOOM.search(line)
        if match:
            return float(match.group(1))
    return None


def probe_zoom(src: Path, trf: Path, strength: Strength, run: Run) -> float:
    """Zoom (percent) that hides the borders for the whole video; cached next to the .trf."""
    cache = trf.with_name(f"{trf.stem}-{_strength_key(strength)}{ZOOM_SUFFIX}")
    if cache.is_file():
        return float(cache.read_text().strip())
    lines: list[str] = []
    run(zoom_command(src, trf, strength), on_line=lines.append)
    zoom = parse_zoom(lines)
    if zoom is None:
        raise StabilizeError("No se pudo calcular el zoom de la estabilización.")
    cache.write_text(f"{zoom:.6f}\n")
    return zoom


def ladder(requested: str, zoom_max: int) -> tuple[str, ...]:
    """Strengths to try: the requested one, then each softer one (none when there is no cap)."""
    resolve(requested)
    name = ALIASES.get(requested, requested)
    return (name,) if zoom_max >= ZOOM_MAX_RANGE[1] else LADDER[LADDER.index(name):]


def select(src: Path, workdir: Path, requested: str, zoom_max: int, run: Run, *,
           fps: str | None = None, on_line: Callable[[str], None] | None = None) -> Selection:
    """Analyse and probe the zoom from `requested` downwards until it is under `zoom_max`.

    `suave` is used when nothing fits. Strengths with the same analysis share the cached .trf,
    so only the zoom is probed again (only `tripode` has an analysis of its own).
    """
    tried: list[tuple[str, float]] = []
    names = ladder(requested, zoom_max)
    for name in names:
        strength = STRENGTHS[name]
        trf = analyze(src, workdir, strength, run, fps=fps, on_line=on_line)
        zoom = probe_zoom(src, trf, strength, run)
        tried.append((name, zoom))
        if not _over(zoom, zoom_max):
            break
    return Selection(names[0], name, strength, trf, zoom, zoom_max, tuple(tried))


def _strength_key(strength: Strength) -> str:
    return "tripod" if strength.tripod else f"s{strength.smoothing}"


@dataclass(frozen=True)
class ChunkPlan:
    """How to decode one chunk for stabilization."""

    decode_first: int        # first frame to decode (0-based, includes the lead-in)
    lead: int                # frames at the start that are decoded only as context and trimmed
    count: int               # frames the chunk outputs


def plan_chunk(first: int, count: int, total: int, strength: Strength) -> ChunkPlan:
    """Lead-in clipped at the start of the video (so border chunks behave like the full pass)."""
    lead = min(margin(strength), first)
    return ChunkPlan(first - lead, lead, min(count, max(0, total - first)))


def slice_trf(trf: Path, dest: Path, plan: ChunkPlan, strength: Strength, total: int) -> Path:
    """Write the .trf lines of [decode_first, chunk end + margin) renumbered from 1."""
    frames = [ln for ln in trf.read_text().splitlines() if FRAME_LINE.match(ln)]
    end = min(len(frames), plan.decode_first + plan.lead + plan.count + margin(strength), total)
    selected = frames[plan.decode_first:end]
    if not selected:
        raise StabilizeError("El archivo de análisis de movimiento no cubre este tramo.")
    out = [TRF_HEADER]
    for number, line in enumerate(selected, start=1):
        out.append(f"Frame {number} {line.split(' ', 2)[2]}")
    dest.write_text("\n".join(out) + "\n")
    return dest


def chunk_filter(trf_slice: Path, plan: ChunkPlan, strength: Strength, zoom: float) -> str:
    """Filter for one chunk: transform with the global zoom, then drop the lead-in frames."""
    chain = transform_filter(trf_slice, strength, zoom=zoom)
    if plan.lead:
        chain += f",trim=start_frame={plan.lead},setpts=PTS-STARTPTS"
    return chain


def read_motion(trf: Path) -> np.ndarray:
    """Per-frame (x, y) camera motion in pixels: median of the local motion vectors."""
    rows: list[tuple[float, float]] = []
    for line in trf.read_text().splitlines():
        if not FRAME_LINE.match(line):
            continue
        vectors = [(int(a), int(b)) for a, b in LM.findall(line)]
        rows.append(tuple(np.median(vectors, axis=0)) if vectors else (0.0, 0.0))
    return np.array(rows, dtype=float).reshape(-1, 2)


def motion_stats(trf: Path, strength: Strength, zoom_percent: float) -> MotionStats:
    """Estimate the picture displacement: path minus its smoothed version (tripod: the offset)."""
    motion = read_motion(trf)
    if len(motion) == 0:
        return MotionStats(0, 0.0, 0.0, zoom_percent)
    if strength.tripod:     # vectors are already relative to the reference frame
        correction = motion
    else:
        path = np.cumsum(motion, axis=0)
        correction = path - _gauss(path, strength.smoothing)
    size = np.hypot(correction[:, 0], correction[:, 1])
    return MotionStats(len(motion), float(size.mean()), float(size.max()), zoom_percent)


def _gauss(path: np.ndarray, smoothing: int) -> np.ndarray:
    """Gaussian low-pass of a camera path with edge clipping (window +-smoothing frames)."""
    offsets = np.arange(-smoothing, smoothing + 1)
    kernel = np.exp(-0.5 * (offsets / max(1.0, smoothing / 2)) ** 2)
    out = np.empty_like(path)
    n = len(path)
    for i in range(n):
        idx = np.clip(i + offsets, 0, n - 1)
        out[i] = (path[idx] * kernel[:, None]).sum(axis=0) / kernel.sum()
    return out
