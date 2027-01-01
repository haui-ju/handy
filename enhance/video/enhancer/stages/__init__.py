"""Stage registry: stages are imported lazily so the core works before they exist.

Convention for stage modules: `enhancer/stages/<name>.py` defines a class named
`<Name>Stage` (e.g. `CleanStage`) whose constructor takes no arguments.
"""
from __future__ import annotations

import importlib

from enhance_shared.probe import MediaInfo
from enhancer.options import Options
from enhancer.stages.base import Stage

PACKAGE = "enhancer.stages"
ABSORBERS = ("clean", "upscale", "interpolate")   # stages whose encode can carry the filter
FILTER = "filter"
Roles = dict[str, tuple[bool, bool]]              # stage name -> (applies pre, applies post)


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


def assign_filter(active: list[Stage], info: MediaInfo) -> tuple[list[Stage], Roles]:
    """Decide who applies the filter among the stages that will really run on this file.

    A video gives the technical correction (`pre`) to the first stage that can absorb it and
    the look (`post`) to the last one, so no extra encode is added; clean keeps both when
    nothing follows it. Photos, and videos with no absorbing stage, keep `FilterStage`.
    Returns the stages to run (the filter stage dropped when absorbed) and the roles.
    """
    if not any(s.name == FILTER for s in active):
        return active, {}
    absorbers = [s for s in active if s.name in ABSORBERS]
    if info.kind != "video" or not absorbers:
        return active, {FILTER: (True, True)}
    roles: Roles = {}
    for stage, pre, post in ((absorbers[0], True, False), (absorbers[-1], False, True)):
        before = roles.get(stage.name, (False, False))
        roles[stage.name] = (before[0] or pre, before[1] or post)
    return [s for s in active if s.name != FILTER], roles
