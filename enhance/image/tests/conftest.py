"""Synthetic photos and fake networks (nearest-neighbour upscaling, identity de-JPEG)."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from imager import models


def gradient(width: int, height: int) -> np.ndarray:
    """Smooth float32 RGB with a different ramp in every channel."""
    x = np.linspace(0.1, 0.9, width, dtype=np.float32)[None, :].repeat(height, 0)
    y = np.linspace(0.1, 0.9, height, dtype=np.float32)[:, None].repeat(width, 1)
    return np.stack([x, y, (x + y) / 2], axis=2)


def write_photo(path: Path, width: int = 64, height: int = 48, **save: object) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((gradient(width, height) * 255 + 0.5).astype(np.uint8)).save(path, **save)
    return path


class FakeNetworks:
    """Stands in for the OpenVINO engine; records which models were asked for."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def network(self, model: models.Model):
        self.asked.append(model.key)
        k = model.scale
        return lambda tile: tile.repeat(k, axis=0).repeat(k, axis=1)


@pytest.fixture
def fake() -> FakeNetworks:
    return FakeNetworks()
