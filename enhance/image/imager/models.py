"""The three networks of the winning recipe (lab/imagen/RESULTADOS.md) and where they live."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from enhance_shared.tools import VENDOR

MODEL_DIR = VENDOR / "image"
WEIGHTS_DIR, IR_DIR = MODEL_DIR / "weights", MODEL_DIR / "ir"
TILE = 256                      # the IRs have a static 256 x 256 input


@dataclass(frozen=True)
class Model:
    key: str
    label: str
    weights: str                # .pth file under weights/ (pinned in install.sh)
    ir: str                     # stem of the OpenVINO IR under ir/
    scale: int
    seconds_per_tile: float     # measured on the lab laptop, only for estimates

    @property
    def xml(self) -> Path:
        return IR_DIR / f"{self.ir}.xml"

    def installed(self) -> bool:
        return self.xml.is_file() and self.xml.with_suffix(".bin").is_file()


FBCNN = Model("fbcnn", "FBCNN q20", "fbcnn_color.pth", f"fbcnn_color_q20-{TILE}", 1, 0.15)
X4PLUS = Model("x4plus", "RealESRGAN x4plus", "RealESRGAN_x4plus.pth",
               f"RealESRGAN_x4plus-{TILE}", 4, 1.3)
PLKSR = Model("plksr", "4xNomosWebPhoto RealPLKSR", "4xNomosWebPhoto_RealPLKSR.pth",
              f"4xNomosWebPhoto_RealPLKSR-{TILE}", 4, 1.1)
ALL = (FBCNN, X4PLUS, PLKSR)
