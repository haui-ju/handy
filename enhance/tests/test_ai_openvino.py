"""OpenVINO engine pieces: the torch-free weights reader and (when present) the real GPU."""
from __future__ import annotations

import pickle
import zipfile
from pathlib import Path

import numpy as np
import pytest

from enhancer import ai_openvino as ov

has_weights = ov.weights_path().is_file()
usable = ov.has_module("openvino") and has_weights and ov.unavailable() is None


def test_refuses_unsafe_pickles(tmp_path):
    class Evil:
        def __reduce__(self):
            return (__import__("os").system, ("true",))

    bad = tmp_path / "bad.pth"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("arch/data.pkl", pickle.dumps(Evil()))
    with pytest.raises(pickle.UnpicklingError):
        ov.load_pth(bad)


def test_not_a_checkpoint(tmp_path):
    bad = tmp_path / "x.pth"
    with zipfile.ZipFile(bad, "w") as archive:
        archive.writestr("readme.txt", "hi")
    with pytest.raises(ov.OpenVinoError):
        ov.load_pth(bad)


def test_calibration_loader(tmp_path):
    raw = tmp_path / "c.raw"
    np.zeros(2 * 4 * 6 * 3 + 5, np.uint8).tofile(raw)
    assert ov.load_calibration(raw, 4, 6).shape == (2, 4, 6, 3)
    with pytest.raises(ov.OpenVinoError):
        ov.load_calibration(raw, 400, 600)


@pytest.mark.skipif(not has_weights, reason="faltan los pesos en vendor/models/openvino")
def test_weights_are_the_official_ones():
    assert ov.sha256(ov.weights_path()) == ov.WEIGHTS_SHA256
    weights = ov.load_pth(ov.weights_path())
    assert weights["body.0.weight"].shape == (64, 3, 3, 3)


@pytest.mark.skipif(not usable, reason="OpenVINO o la GPU no disponibles")
def test_real_engine_upscales_x4(tmp_path, monkeypatch):
    monkeypatch.setattr(ov, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(ov, "weights_path", lambda: Path(ov.WEIGHTS_FILE and
                        Path(__file__).resolve().parent.parent / "vendor/models/openvino" /
                        ov.WEIGHTS_FILE))
    xml, precision = ov.ensure_model(32, 48)
    assert precision == "fp16"
    engine = ov.OpenVinoEngine(xml, 32, 48)
    frame = np.full((32, 48, 3), 128, np.uint8)
    out = list(engine.infer_stream([frame, frame, frame]))
    assert len(out) == 3 and out[0].shape == (128, 192, 3) and out[0].dtype == np.uint8


@pytest.mark.skipif(not usable, reason="OpenVINO o la GPU no disponibles")
def test_recover_recompiles_once_per_generation(tmp_path, monkeypatch):
    monkeypatch.setattr(ov, "MODEL_DIR", tmp_path)
    monkeypatch.setattr(ov, "weights_path", lambda: Path(__file__).resolve().parent.parent /
                        "vendor/models/openvino" / ov.WEIGHTS_FILE)
    xml, _ = ov.ensure_model(32, 48)
    engine = ov.OpenVinoEngine(xml, 32, 48)
    before = engine._compiled
    engine.recover(0)
    engine.recover(0)                         # a sibling segment asks again: no second rebuild
    assert engine.generation == 1 and engine._compiled is not before
    frame = np.full((32, 48, 3), 128, np.uint8)
    assert len(list(engine.infer_stream([frame]))) == 1
