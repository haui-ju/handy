"""The editor's preview clip: the 5 s window rule and POST /api/clip."""
from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest

from enhance_shared import tools
from enhance_shared.editor.render import clip_window
from enhance_shared.editor.server import EditorServer, make_server
from enhance_shared.probe import probe
from tests.conftest import needs_ffmpeg
from tests.test_editor_server import call


@pytest.mark.parametrize(("t", "duration", "expected"), [
    (10.0, 60.0, (10.0, 5.0)),
    (10.0, 11.0, (6.0, 5.0)),
    (38.0, 40.2, (35.2, 5.0)),
    (0.0, 3.0, (0.0, 3.0)),
    (2.5, 3.0, (0.0, 3.0)),
    (-4.0, 30.0, (0.0, 5.0)),
    (30.0, 30.0, (25.0, 5.0)),
])
def test_clip_window(t: float, duration: float, expected: tuple[float, float]) -> None:
    assert clip_window(t, duration) == pytest.approx(expected)


@pytest.fixture
def video_server(tmp_path: Path, video_progressive: Path) -> Iterator[EditorServer]:
    filters = tmp_path / "filtros"
    filters.mkdir()
    srv = make_server(video_progressive, filters_dir=filters, workdir=tmp_path / "work")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv
    srv.shutdown()
    srv.server_close()


@needs_ffmpeg
def test_clip_endpoint_returns_filtered_video(video_server: EditorServer, tmp_path: Path) -> None:
    values = {"basico": {"sombras": 30}}
    status, body, headers = call(video_server, "/api/clip", {"start": 1.5, "values": values})
    assert status == 200 and headers["X-Clip-Cached"] == "0"
    assert float(headers["X-Clip-Start"]) == pytest.approx(0.0)      # 2 s video: whole video
    assert float(headers["X-Clip-Duration"]) == pytest.approx(2.0, abs=0.01)
    target = tmp_path / "clip.mp4"
    target.write_bytes(body)
    info = probe(target)
    assert info.kind == "video" and not info.has_audio and info.height <= 540


@needs_ffmpeg
def test_clip_is_cached_by_values(video_server: EditorServer,
                                  monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[int] = []
    real = tools.run
    def counting(cmd, **kwargs):
        if "libx264" in cmd:            # clip encodes, not the clipping check
            runs.append(1)
        return real(cmd, **kwargs)

    monkeypatch.setattr(tools, "run", counting)
    values = {"basico": {"sombras": 30}}
    first = call(video_server, "/api/clip", {"start": 0, "values": values})
    again = call(video_server, "/api/clip", {"start": 0, "values": values})
    assert again[2]["X-Clip-Cached"] == "1" and again[1] == first[1] and len(runs) == 1
    call(video_server, "/api/clip", {"start": 0, "values": {"basico": {"sombras": 31}}})
    assert len(runs) == 2
    original = call(video_server, "/api/clip", {"start": 0, "original": True})
    assert original[0] == 200 and original[1] != first[1] and len(runs) == 3


@needs_ffmpeg
def test_clip_rejects_bad_requests(video_server: EditorServer) -> None:
    status, body, _ = call(video_server, "/api/clip", {"start": "x", "values": {}})
    assert status == 400 and json.loads(body)["error"]
    bad = {"start": 0, "values": {"basico": {"contraste": 900}}}
    assert call(video_server, "/api/clip", bad)[0] == 422


@needs_ffmpeg
def test_clip_on_a_photo_is_refused(tmp_path: Path, image_png: Path) -> None:
    srv = make_server(image_png, filters_dir=tmp_path, workdir=tmp_path / "work")
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        status, body, _ = call(srv, "/api/clip", {"start": 0, "values": {}})
        assert status == 400 and "video" in json.loads(body)["error"]
        state = json.loads(call(srv, "/api/state")[1])["source"]
        assert state["kind"] == "image" and state["fps"] is None
    finally:
        srv.shutdown()
        srv.server_close()


@needs_ffmpeg
def test_state_reports_fps(video_server: EditorServer) -> None:
    assert json.loads(call(video_server, "/api/state")[1])["source"]["fps"] == pytest.approx(25)
