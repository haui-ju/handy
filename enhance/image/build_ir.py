"""Build the OpenVINO IRs of the photo models from their official .pth weights.

Only `install.sh image` runs this, in a throwaway uv environment with CPU torch and spandrel;
the tool itself never needs torch. Usage: build_ir.py <weights dir> <ir dir>
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

# (weights file, IR stem, forced JPEG quality); must match imager/models.py (tested).
TARGETS = (
    ("RealESRGAN_x4plus.pth", "RealESRGAN_x4plus-256", None),
    ("4xNomosWebPhoto_RealPLKSR.pth", "4xNomosWebPhoto_RealPLKSR-256", None),
    ("fbcnn_color.pth", "fbcnn_color_q20-256", 20),
)


def build(weights: Path, target: Path, qf: int | None) -> None:
    import openvino as ov
    import torch
    from spandrel import ModelLoader

    net = ModelLoader().load_from_file(str(weights)).model.eval()
    if qf is not None:
        net = _fixed_quality(net, qf)
    example = torch.rand(1, 3, 256, 256)
    with torch.no_grad():
        traced = torch.jit.trace(net, example, check_trace=False, strict=False)
        model = ov.convert_model(traced, example_input=example, input=[(1, 3, 256, 256)])
    partial = target.with_name(target.stem + ".tmp.xml")
    ov.save_model(model, str(partial), compress_to_fp16=False)
    partial.with_suffix(".bin").replace(target.with_suffix(".bin"))
    partial.replace(target)


def _fixed_quality(net: Any, qf: int) -> Any:
    """FBCNN with the JPEG quality forced (spandrel's qf_input is 1 - QF/100)."""
    import torch

    class Fixed(torch.nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.net = net

        def forward(self, x: torch.Tensor) -> torch.Tensor:
            result = self.net(x, torch.full((1, 1), 1 - qf / 100))
            return result[0] if isinstance(result, tuple) else result

    return Fixed()


def main(weights_dir: Path, ir_dir: Path) -> None:
    import torch

    torch.set_num_threads(4)
    ir_dir.mkdir(parents=True, exist_ok=True)
    for weights, stem, qf in TARGETS:
        target = ir_dir / f"{stem}.xml"
        if target.is_file() and target.with_suffix(".bin").is_file():
            continue
        print(f"Convirtiendo {weights} a OpenVINO...", flush=True)
        build(weights_dir / weights, target, qf)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
