"""Thumbnails endpoint (`/api/thumbs`) and the round-trip of the curve values."""
from __future__ import annotations

import base64
import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from enhance_shared.editor import render, values
from enhance_shared.editor.server import EditorServer, make_server
from enhance_shared.grading.yaml_writer import dump, to_values
from tests.conftest import needs_ffmpeg
from tests.test_editor_server import call

S_CURVE = "0/0 0.25/0.18 0.75/0.82 1/1"


@pytest.fixture
def server(tmp_path: Path, image_png: Path) -> Iterator[EditorServer]:
    srv = make_server(image_png, filters_dir=tmp_path / "filtros", workdir=tmp_path / "work")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


def thumbs(srv: EditorServer, variants: list[dict], **extra: object) -> tuple[int, dict]:
    status, body, _ = call(srv, "/api/thumbs", {"values": {}, "variants": variants, **extra})
    return status, json.loads(body)


def jpeg(uri: str) -> bytes:
    assert uri.startswith("data:image/jpeg;base64,")
    return base64.b64decode(uri.split(",", 1)[1])


@needs_ffmpeg
def test_thumbs_one_per_variant(server: EditorServer) -> None:
    status, data = thumbs(server, [{"id": "a", "set": {"curva.maestra": S_CURVE}},
                                   {"id": "b", "set": {"curva.maestra": "0/0.2 1/1"}}], size=96)
    assert status == 200 and data["size"] == 96 and set(data["thumbs"]) == {"a", "b"}
    first, second = jpeg(data["thumbs"]["a"]), jpeg(data["thumbs"]["b"])
    assert first[:2] == b"\xff\xd8" and first != second


@needs_ffmpeg
def test_thumbs_cached_by_frame_and_values(server: EditorServer, monkeypatch) -> None:
    variants = [{"id": "x", "set": {"curva.maestra": S_CURVE}}]
    assert thumbs(server, variants)[0] == 200
    monkeypatch.setattr(render.tools, "run", lambda *a, **k: pytest.fail("ffmpeg again"))
    status, data = thumbs(server, variants)
    assert status == 200 and "x" in data["thumbs"]


@needs_ffmpeg
def test_thumbs_errors(server: EditorServer) -> None:
    status, data = thumbs(server, [{"id": "m", "set": {"curva.maestra": "0/0 abc"}}])
    assert status == 422 and data["error"]
    assert thumbs(server, [{"id": "m", "set": {"curva": "0/0 1/1"}}])[0] == 422
    assert thumbs(server, [])[0] == 400
    assert thumbs(server, [{"id": "m"}], size="grande")[0] == 400


def test_thumbs_without_frame(tmp_path: Path) -> None:
    srv = make_server(None, filters_dir=tmp_path, workdir=tmp_path / "w")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, data = thumbs(srv, [{"id": "a"}])
        assert status == 400 and "cargado" in data["error"]
    finally:
        srv.shutdown()
        srv.server_close()


def test_apply_set_copies_and_sets() -> None:
    base = {"basico": {"sombras": 5}}
    out = values.apply_set(base, {"curva.maestra": S_CURVE, "basico.sombras": 9})
    assert out == {"basico": {"sombras": 9}, "curva": {"maestra": S_CURVE}}
    assert base == {"basico": {"sombras": 5}}
    with pytest.raises(values.ValuesError):
        values.apply_set(base, {"solo": 1})


def test_curve_values_round_trip() -> None:
    editor_values = {"curva": {"maestra": S_CURVE, "rojo": "0/0.05 1/1", "verde": "", "azul": ""}}
    grade = values.to_grade("prueba", "", editor_values)
    assert [p for p in grade.curva.maestra] == [(0, 0), (0.25, 0.18), (0.75, 0.82), (1, 1)]
    assert "curves=master='0/0 0.25/0.18 0.75/0.82 1/1'" in values_chain(grade)
    back = to_values(values.to_grade("prueba", "", to_values(grade)))
    assert back["curva"]["maestra"] == S_CURVE and back["curva"]["rojo"] == "0/0.05 1/1"
    assert "0.25/0.18" in dump(grade)


def values_chain(grade) -> str:
    from enhance_shared.grading import build_graph
    return build_graph(grade, None, vulkan=False).chain


@needs_ffmpeg
def test_thumbs_variant_values_replace_base(server: EditorServer) -> None:
    full = {"curva": {"maestra": S_CURVE}}
    _, data = thumbs(server, [{"id": "base"}, {"id": "full", "values": full},
                              {"id": "same", "set": {"curva.maestra": S_CURVE}}])
    assert jpeg(data["thumbs"]["full"]) == jpeg(data["thumbs"]["same"])
    assert jpeg(data["thumbs"]["full"]) != jpeg(data["thumbs"]["base"])


def test_thumbs_variant_values_must_be_object(server: EditorServer) -> None:
    status, data = thumbs(server, [{"id": "a", "values": "no"}])
    assert status == 422 and "bloque" in data["error"]
