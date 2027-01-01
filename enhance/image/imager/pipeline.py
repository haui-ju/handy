"""The winning recipe: de-JPEG as strong as the damage, the average of the upscaling networks,
and the fine texture of the original added back."""
from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

import numpy as np

from enhance_shared.debug import NullDebug
from imager import detail, models, tiles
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


def enhance(rgb: np.ndarray, plan: Plan, networks: Networks, *, deblock: float,
            say: Say = lambda message: None, debug: NullDebug | None = None) -> np.ndarray:
    """RGB float32 in, RGB float32 of `plan.out_width` x `plan.out_height` out.

    `deblock` (0..1) is the share of the FBCNN result. No blend with the whole source and no
    sharpening: both bring back the block grid or halos. Only the source's fine detail returns,
    taken after the de-JPEG and less of it the more the photo needed cleaning."""
    debug = debug or NullDebug()
    if deblock > 0:
        clean = _apply(rgb, networks, models.FBCNN, 1, say, debug)
        rgb = clean if deblock >= 1 else rgb + deblock * (clean - rgb)
    if not plan.networks:
        return area_downscale(rgb, plan.out_width, plan.out_height)
    total: np.ndarray | None = None
    for model in plan.networks:
        part = _apply(rgb, networks, model, plan.reduce, say, debug)
        total = part if total is None else np.add(total, part, out=total)
    assert total is not None
    total /= len(plan.networks)
    result = area_downscale(total, plan.out_width, plan.out_height)
    with debug.timer("ia", "detalle_s"):
        return detail.transfer(result, rgb, amount=detail.AMOUNT * (1 - deblock / 2))


def used(plan: Plan, deblock: float) -> str:
    """Spanish description of the model path, for the summary and the log."""
    strength = "" if deblock >= 1 else f" al {deblock:.0%}".replace("%", " %")
    parts = [models.FBCNN.label + strength] if deblock > 0 else []
    if plan.networks:
        parts.append(" + ".join(m.label for m in plan.networks) + " + detalle original")
    return " → ".join(parts) or "sin IA"
