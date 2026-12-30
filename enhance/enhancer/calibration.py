"""Per-machine calibration: the GPU settings the benchmark chose and the speeds learned.

Stored as JSON in `~/.config/enhance/calibracion.json` (`$XDG_CONFIG_HOME` respected,
`ENHANCE_CALIBRATION` overrides the whole path). A missing, corrupt or foreign-version file
behaves exactly like no calibration, so callers always have a default to fall back to.

Layout:
    {"version": 1,
     "benchmark": {"date": iso, "gpu": text,
                   "realesrgan": {"threads": "2:2:2", "tile": "0", "model": "...", "fps": 1.2},
                   "rife": {"threads": "...", "fps": 9.0}},
     "speeds": {"upscale|realesr-animevideov3|x2": {"0.59": {"cost": 0.9, "samples": 2,
                                                            "updated": iso}}}}
"""
from __future__ import annotations

import json
import math
import os
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

VERSION = 1
ENV_PATH = "ENHANCE_CALIBRATION"
MIN_FRAMES = 10             # shorter runs are dominated by start-up and are not recorded
BLEND = 0.5                 # weight of the new measurement in the moving average
NEAREST_FACTOR = 3.0        # a megapixel bucket this close (ratio) may stand in for another

Data = dict[str, Any]


@dataclass(frozen=True)
class GpuConfig:
    """Thread layout (`-j load:proc:save`) and tile size (`-t`) for an ncnn tool."""

    threads: str
    tile: str = "0"


def path() -> Path:
    override = os.environ.get(ENV_PATH)
    if override:
        return Path(override)
    base = os.environ.get("XDG_CONFIG_HOME")
    root = Path(base) if base else Path.home() / ".config"
    return root / "enhance" / "calibracion.json"


def load(file: Path | None = None) -> Data:
    """The calibration data, or `{}` when absent, unreadable or of another version."""
    try:
        data = json.loads((file or path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    if not isinstance(data, dict) or data.get("version") != VERSION:
        return {}
    return data


def save(data: Data, file: Path | None = None) -> None:
    """Atomic write (temp file + replace)."""
    target = file or path()
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_name(target.name + ".part")
    tmp.write_text(json.dumps({**data, "version": VERSION}, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    tmp.replace(target)


def _now() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")


# --- GPU settings -----------------------------------------------------------
def tool_config(tool: str, model: str, default: GpuConfig) -> GpuConfig:
    """Calibrated settings for `tool` ("realesrgan" | "rife"); `default` where not measured.

    The tile was measured with one model only: other models keep the default tile.
    """
    entry = load().get("benchmark", {}).get(tool)
    if not isinstance(entry, dict) or not entry.get("threads"):
        return default
    measured = entry.get("model")
    tile = str(entry.get("tile", default.tile)) if measured in (None, model) else default.tile
    return GpuConfig(str(entry["threads"]), tile)


def save_benchmark(results: dict[str, Data], gpu: str) -> None:
    """Store the chosen settings (one entry per tool) keeping the learned speeds."""
    data = load()
    data["benchmark"] = {"date": _now(), "gpu": gpu, **results}
    save(data)


def benchmark_summary() -> tuple[str, str] | None:
    """(date text, settings text) of the stored benchmark, or None."""
    bench = load().get("benchmark")
    if not isinstance(bench, dict) or "date" not in bench:
        return None
    parts = []
    for tool, label in (("realesrgan", "Real-ESRGAN"), ("rife", "RIFE")):
        entry = bench.get(tool)
        if isinstance(entry, dict):
            tile = f" -t {entry['tile']}" if "tile" in entry else ""
            parts.append(f"{label} -j {entry.get('threads', '?')}{tile}")
    return str(bench["date"])[:16].replace("T", " "), "; ".join(parts) or "sin detalle"


# --- Learned speeds ---------------------------------------------------------
def _key(stage: str, model: str, scale: int) -> str:
    return f"{stage}|{model}|x{scale}"


def _bucket(megapixels: float) -> str:
    return f"{megapixels:.2f}"


def cost(stage: str, model: str, scale: int, megapixels: float) -> float | None:
    """Seconds per megapixel-frame measured for this case (nearest bucket), or None."""
    buckets = load().get("speeds", {}).get(_key(stage, model, scale), {})
    return _nearest(buckets, megapixels)


def _nearest(buckets: Data, megapixels: float) -> float | None:
    best: tuple[float, float] | None = None
    for text, entry in buckets.items():
        try:
            size, value = float(text), float(entry["cost"])
        except (ValueError, KeyError, TypeError):
            continue
        if size <= 0 or megapixels <= 0 or value <= 0:
            continue
        distance = abs(math.log(size / megapixels))
        if distance <= math.log(NEAREST_FACTOR) and (best is None or distance < best[0]):
            best = (distance, value)
    return best[1] if best else None


def record(stage: str, model: str, scale: int, megapixels: float, frames: int,
           seconds: float) -> bool:
    """Blend a finished run into the stored speed; return whether it was recorded."""
    if frames < MIN_FRAMES or seconds <= 0 or megapixels <= 0:
        return False
    measured = seconds / (frames * megapixels)
    data = load()
    buckets = data.setdefault("speeds", {}).setdefault(_key(stage, model, scale), {})
    old = buckets.get(_bucket(megapixels))
    previous = old.get("cost") if isinstance(old, dict) else None
    samples = int(old.get("samples", 0)) if isinstance(old, dict) else 0
    value = measured if not previous else BLEND * measured + (1 - BLEND) * float(previous)
    buckets[_bucket(megapixels)] = {"cost": round(value, 4), "samples": samples + 1,
                                    "updated": _now()}
    try:
        save(data)
    except OSError:
        return False
    return True


def plan_note(calibrated: Sequence[bool]) -> str | None:
    """Dry-run note from the per-stage "is the estimate measured" flags (None: no AI stage)."""
    if not calibrated:
        return None
    if all(calibrated):
        return "Estimación calibrada con velocidades medidas en esta máquina."
    return ("Estimación con valores por defecto; mídela en tu GPU con "
            "`uv run enhance.py benchmark`.")
