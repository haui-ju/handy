"""What will be done to a photo of a given size: factor, networks, output size and cost."""
from __future__ import annotations

from dataclasses import dataclass

from imager import models, tiles

BIG_PIXELS = 2_500_000          # above this only x4plus, at x2
MAX_LONG_SIDE = 7680
BIG_FACTOR, SMALL_FACTOR = 2.0, 4.0


@dataclass(frozen=True)
class Plan:
    width: int
    height: int
    factor: float               # output / input; <= 1 means no AI upscaling
    out_width: int
    out_height: int
    networks: tuple[models.Model, ...]
    reduce: int                 # the x4 tiles are area-reduced by this before blending
    capped: bool

    @property
    def note(self) -> str:
        """Spanish notice when the factor is not the usual one ("" otherwise)."""
        if self.capped:
            kind = "sin ampliación de IA" if not self.networks else f"factor x{self.factor:.2f}"
            return f"tope de salida de {MAX_LONG_SIDE} px: {kind}"
        if self.factor == BIG_FACTOR:
            return "imagen de más de 2,5 MP: solo x4plus, salida x2"
        return ""


def make(width: int, height: int) -> Plan:
    big = width * height > BIG_PIXELS
    wanted = BIG_FACTOR if big else SMALL_FACTOR
    limit = MAX_LONG_SIDE / max(width, height)
    factor = min(wanted, limit)
    if factor > 1:
        networks = (models.X4PLUS,) if big else (models.X4PLUS, models.PLKSR)
    else:
        networks = ()
    return Plan(width, height, factor, max(1, round(width * factor)),
                max(1, round(height * factor)), networks, 2 if factor <= 2 else 1,
                limit < wanted)


def tile_count(plan: Plan) -> int:
    return tiles.count(plan.height, plan.width, models.TILE)


def estimate_seconds(plan: Plan, deblock: float) -> float:
    per_tile = sum(m.seconds_per_tile for m in plan.networks)
    per_tile += models.FBCNN.seconds_per_tile if deblock > 0 else 0.0
    return tile_count(plan) * per_tile
