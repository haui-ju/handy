"""The editor server: every endpoint, over real HTTP on a free local port."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from enhance_shared.editor.server import EditorServer, make_server
from enhance_shared.grading import load_filters
from tests.conftest import needs_ffmpeg

YAML = "nombre: base\ndescripcion: Base\nbasico:\n  sombras: 10\n"


@pytest.fixture
def server(tmp_path: Path, image_png: Path) -> Iterator[EditorServer]:
    filters = tmp_path / "filtros"
    filters.mkdir()
    (filters / "base.yaml").write_text(YAML, encoding="utf-8")
    srv = make_server(image_png, filters_dir=filters, workdir=tmp_path / "work")
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    yield srv
    srv.shutdown()
    srv.server_close()


def call(srv: EditorServer, path: str, payload: Any = None, *, headers: dict | None = None,
         data: bytes | None = None) -> tuple[int, bytes, Any]:
    body = data if data is not None else (None if payload is None else json.dumps(payload).encode())
    request = urllib.request.Request(srv.url.rstrip("/") + path, data=body, headers=headers or {})
    try:
        with urllib.request.urlopen(request) as response:
            return response.status, response.read(), response.headers
    except urllib.error.HTTPError as err:
        return err.code, err.read(), err.headers


def values_of(srv: EditorServer) -> dict:
    return json.loads(call(srv, "/api/filters")[1])["filters"][0]["values"]


@needs_ffmpeg
def test_binds_only_to_loopback(server: EditorServer) -> None:
    assert server.server_address[0] == "127.0.0.1"
    assert call(server, "/")[0] == 200
    assert call(server, "/api/state", headers={"Host": "evil.example"})[0] == 403


@needs_ffmpeg
def test_schema_and_filters(server: EditorServer) -> None:
    status, body, _ = call(server, "/api/schema")
    assert status == 200 and len(json.loads(body)["schema"]["sections"]) == 8
    filters = json.loads(call(server, "/api/filters")[1])["filters"]
    assert filters[0]["name"] == "base" and filters[0]["values"]["basico"]["sombras"] == 10


@needs_ffmpeg
def test_render_returns_jpeg(server: EditorServer) -> None:
    values = values_of(server)
    status, body, headers = call(server, "/api/render", {"values": values})
    assert status == 200 and body[:2] == b"\xff\xd8" and headers["X-Render-Ms"]


@needs_ffmpeg
def test_render_rejects_invalid_values(server: EditorServer) -> None:
    status, body, _ = call(server, "/api/render", {"values": {"basico": {"contraste": 900}}})
    assert status == 422 and "-100 a 100" in json.loads(body)["error"]


@needs_ffmpeg
def test_source_upload_and_seek(server: EditorServer, video_progressive: Path) -> None:
    status, body, _ = call(server, "/api/source?t=1", data=video_progressive.read_bytes(),
                           headers={"X-Filename": "clip.mp4"})
    info = json.loads(body)["source"]
    assert status == 200 and info["kind"] == "video" and info["name"] == "clip.mp4"
    assert info["duration"] and 0.9 < info["t"] < 1.1
    again = json.loads(call(server, "/api/source?t=0.2", data=b"")[1])["source"]
    assert again["version"] > info["version"] and call(server, "/api/frame")[0] == 200


@needs_ffmpeg
def test_save_rejects_bad_names(server: EditorServer, tmp_path: Path) -> None:
    for name in ("../x", "", "a/b", "normal", "con espacio"):
        status, body, _ = call(server, "/api/save", {"name": name, "values": values_of(server)})
        assert status == 400 and json.loads(body)["error"], name
    assert sorted(p.name for p in (tmp_path / "filtros").iterdir()) == ["base.yaml"]


@needs_ffmpeg
def test_save_writes_commented_yaml_and_confirms_overwrite(server: EditorServer,
                                                           tmp_path: Path) -> None:
    values = values_of(server)
    values["basico"]["temperatura"] = -14
    payload = {"name": "mio", "description": "Mi filtro", "values": values}
    assert call(server, "/api/save", payload)[0] == 200
    target = tmp_path / "filtros" / "mio.yaml"
    text = target.read_text(encoding="utf-8")
    assert "temperatura: -14" in text and "-100..100" in text
    assert load_filters(tmp_path / "filtros").filters["mio"].basico.temperatura == -14
    values["basico"]["temperatura"] = 5
    status, body, _ = call(server, "/api/save", payload | {"values": values})
    assert status == 409 and json.loads(body)["exists"]
    assert "temperatura: -14" in target.read_text(encoding="utf-8")
    assert call(server, "/api/save", payload | {"values": values, "overwrite": True})[0] == 200
    assert "temperatura: 5" in target.read_text(encoding="utf-8")
    assert (tmp_path / "filtros" / "base.yaml").read_text(encoding="utf-8") == YAML


@needs_ffmpeg
def test_yaml_preview(server: EditorServer) -> None:
    status, body, _ = call(server, "/api/yaml", {"name": "mio", "values": values_of(server)})
    assert status == 200 and body.decode().startswith("# ====")
