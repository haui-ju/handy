"""The winning recipe: optional de-JPEG, then the average of the upscaling networks."""
from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import numpy as np

from enhance_shared.debug import NullDebug
from imager import models, tiles
from imager.plan import Plan
from imager.resample import area_downscale


class Networks(Protocol):
    def network(self, model: models.Model) -> tiles.Infer: ...


Say = Callable[[str], None]


def _apply(rgb: np.ndarray, networks: Networks, model: models.Model, reduce: int, say: Say,
           debug: NullDebug) -> np.ndarray:
    def on_tile(done: int, total: int) -> None:
        if done == total or done % 10 == 0:
            say(f"{model.label}: tile {done}/{total}")

    def on_retry(message: str) -> None:
        say(f"{model.label}: {message}")
        debug.event("ia", "reintento", f"{model.key}: {message}")

    with debug.timer("ia", f"{model.key}_s"):
        return tiles.run(rgb, networks.network(model), model.scale, tile=models.TILE,
                         reduce=reduce, on_tile=on_tile, on_retry=on_retry)


def enhance(rgb: np.ndarray, plan: Plan, networks: Networks, *, deblock: bool,
            say: Say = lambda message: None, debug: NullDebug | None = None) -> np.ndarray:
    """RGB float32 in, RGB float32 of `plan.out_width` x `plan.out_height` out.

    No blend with the source and no sharpening: both bring back the block grid or halos."""
    debug = debug or NullDebug()
    if deblock:
        rgb = _apply(rgb, networks, models.FBCNN, 1, say, debug)
    if plan.networks:
        total: np.ndarray | None = None
        for model in plan.networks:
            part = _apply(rgb, networks, model, plan.reduce, say, debug)
            total = part if total is None else np.add(total, part, out=total)
        assert total is not None
        total /= len(plan.networks)
        rgb = total
    return area_downscale(rgb, plan.out_width, plan.out_height)


def used(plan: Plan, deblock: bool) -> str:
    """Spanish description of the model path, for the summary and the log."""
    parts = [models.FBCNN.label] if deblock else []
    if plan.networks:
        parts.append(" + ".join(m.label for m in plan.networks))
    return " → ".join(parts) or "sin IA"
