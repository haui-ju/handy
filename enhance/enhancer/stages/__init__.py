"""Stage registry: stages are imported lazily so the core works before they exist.

Convention for stage modules: `enhancer/stages/<name>.py` defines a class named
`<Name>Stage` (e.g. `CleanStage`) whose constructor takes no arguments.
"""
from __future__ import annotations

import importlib

from enhancer.options import Options
from enhancer.stages.base import Stage

PACKAGE = "enhancer.stages"


def build_chain(options: Options) -> list[Stage]:
    """Stages for these options, in order: clean | upscale, filter (if any), interpolate."""
    names = ["clean" if options.mode == "clean" else "upscale"]
    if options.has_filter:
        names.append("filter")
    if options.fps is not None:
        names.append("interpolate")
    return [_load(name) for name in names]


def _load(name: str) -> Stage:
    module_name = f"{PACKAGE}.{name}"
    try:
        module = importlib.import_module(module_name)
    except ModuleNotFoundError as exc:
        if exc.name != module_name:
            raise  # a missing dependency inside the stage must not be masked
        raise NotImplementedError(
            f"La etapa '{name}' aún no está implementada en esta versión."
        ) from exc
    return getattr(module, f"{name.capitalize()}Stage")()
