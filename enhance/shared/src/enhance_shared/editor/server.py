"""HTTP server of the filter editor: static UI, JSON API and JPEG previews (127.0.0.1 only)."""
from __future__ import annotations

import base64
import dataclasses
import json
import mimetypes
import re
import shutil
import tempfile
import threading
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from rich.console import Console

from enhance_shared import tools
from enhance_shared.editor import values
from enhance_shared.editor.render import (
    THUMB_MAX,
    THUMB_MIN,
    THUMB_SIZE,
    Clip,
    FrameInfo,
    RenderCancelled,
    Workspace,
)
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters
from enhance_shared.grading.schema import schema_description
from enhance_shared.grading.yaml_writer import dump, to_values
from enhance_shared.probe import ProbeError

HTML_DIR = Path(__file__).resolve().parents[3] / "tools" / "html"   # enhance/shared/tools/html
HOST = "127.0.0.1"
LOCAL_HOSTS = ("127.0.0.1", "localhost")
NAME_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{0,39}$")
RESERVED_NAMES = frozenset({"normal"})
MAX_JSON_BYTES = 1_000_000
CHUNK = 1 << 20
LUT_SUFFIXES = (".cube", ".png")
MAX_THUMB_VARIANTS = 48
THUMB_WORKERS = 4


class ApiError(Exception):
    """An error answered as JSON with an HTTP status and a Spanish message."""

    def __init__(self, status: HTTPStatus, message: str, **extra: Any) -> None:
        super().__init__(message)
        self.status, self.message, self.extra = status, message, extra


def check_name(name: Any) -> str:
    """Validate a filter name for a file name; raise ApiError(400) with a clear message."""
    if not isinstance(name, str) or not name.strip():
        raise ApiError(HTTPStatus.BAD_REQUEST, "Escribe un nombre para el filtro.")
    if not NAME_PATTERN.match(name):
        raise ApiError(HTTPStatus.BAD_REQUEST,
                       "Nombre inválido: usa solo letras, números, guion y guion bajo "
                       "(máximo 40, sin espacios ni barras).")
    if name.lower() in RESERVED_NAMES:
        raise ApiError(HTTPStatus.BAD_REQUEST, f"'{name}' es un nombre reservado.")
    return name


def list_luts(filters_dir: Path, lut_dirs: tuple[Path, ...] = DEFAULT_LUT_DIRS) -> list[dict]:
    """Installed LUT files as paths relative to their base folder (how the YAML refers to them)."""
    found: list[dict] = []
    for base in (filters_dir, *lut_dirs):
        if not base.is_dir():
            continue
        for file in sorted(base.rglob("*")):
            if file.suffix.lower() in LUT_SUFFIXES and file.is_file():
                relative = file.relative_to(base)
                found.append({"path": relative.as_posix(),
                              "group": relative.parent.as_posix() if relative.parent.name
                              else "filtros"})
    return found


class RenderSlot:
    """Keeps only the newest render alive: starting one cancels the previous."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._current: threading.Event | None = None

    def begin(self) -> threading.Event:
        event = threading.Event()
        with self._lock:
            if self._current is not None:
                self._current.set()
            self._current = event
        return event


class EditorApp:
    """State shared by the request handlers."""

    def __init__(self, filters_dir: Path, html_dir: Path, workdir: Path) -> None:
        self.filters_dir, self.html_dir = filters_dir, html_dir
        self.workspace = Workspace(workdir)
        self.workdir = workdir
        self.slot = RenderSlot()
        self.clip_slot = RenderSlot()
        self.luts = list_luts(filters_dir)

    def filters(self) -> dict[str, Any]:
        loaded = load_filters(self.filters_dir, DEFAULT_LUT_DIRS)
        return {"filters": [{"name": name, "description": grade.description,
                             "familia": grade.familia, "orden": grade.orden,
                             "values": to_values(grade)} for name, grade in loaded.filters.items()],
                "errors": loaded.errors}

    def state(self) -> dict[str, Any]:
        info = self.workspace.info
        return {"source": dataclasses.asdict(info) if info else None}

    def load_source(self, query: dict[str, list[str]], body: Any, length: int,
                    filename: str) -> FrameInfo:
        t = float(query["t"][0]) if "t" in query else None
        if length > 0:
            suffix = Path(filename).suffix[:10] or ".bin"
            target = self.workdir / f"upload-{abs(hash(filename))}{suffix}"
            with target.open("wb") as out:
                remaining = length
                while remaining > 0:
                    chunk = body.read(min(CHUNK, remaining))
                    if not chunk:
                        break
                    out.write(chunk)
                    remaining -= len(chunk)
            info = self.workspace.load(target, t)
            return dataclasses.replace(info, name=Path(filename).name or info.name)
        if self.workspace.info is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "No hay ninguna imagen o video cargado.")
        return self.workspace.seek(t)

    def render(self, payload: dict[str, Any]) -> tuple[bytes, float]:
        grade = values.to_grade("editor", "", payload.get("values") or {})
        return self.workspace.render(grade, self.slot.begin())

    def clip(self, payload: dict[str, Any]) -> Clip:
        """Preview clip from `start`; `original` skips the filter. Newer filtered clips cancel."""
        try:
            start = float(payload.get("start") or 0.0)
        except (TypeError, ValueError) as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "El inicio del clip no es un número.") from exc
        if payload.get("original"):
            return self.workspace.clip(None, start, threading.Event())
        grade = values.to_grade("editor", "", payload.get("values") or {})
        return self.workspace.clip(grade, start, self.clip_slot.begin())

    def thumbs(self, payload: dict[str, Any]) -> dict[str, Any]:
        """One small JPEG (data URI) of the current frame per variant of the base values."""
        base = payload.get("values") or {}
        variants = payload.get("variants")
        if not isinstance(variants, list) or not variants:
            raise ApiError(HTTPStatus.BAD_REQUEST, "Pide al menos una variante.")
        if len(variants) > MAX_THUMB_VARIANTS:
            raise ApiError(HTTPStatus.BAD_REQUEST,
                           f"Demasiadas variantes (máximo {MAX_THUMB_VARIANTS}).")
        if self.workspace.frame is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "No hay ninguna imagen o video cargado.")
        try:
            size = int(payload.get("size") or THUMB_SIZE)
        except (TypeError, ValueError) as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "El tamaño no es un número.") from exc
        jobs: dict[str, Any] = {}
        for index, variant in enumerate(variants):
            if not isinstance(variant, dict):
                raise ApiError(HTTPStatus.BAD_REQUEST, "Cada variante debe ser un objeto.")
            ident = str(variant.get("id", index))
            root = variant["values"] if "values" in variant else base
            jobs[ident] = values.to_grade("editor", "", values.apply_set(root, variant.get("set")))
        with ThreadPoolExecutor(THUMB_WORKERS) as pool:
            done = {ident: pool.submit(self.workspace.thumb, grade, size)
                    for ident, grade in jobs.items()}
            data = {ident: future.result()[0] for ident, future in done.items()}
        used = max(THUMB_MIN, min(size, THUMB_MAX))
        return {"size": used, "thumbs": {
            ident: "data:image/jpeg;base64," + base64.b64encode(jpeg).decode()
            for ident, jpeg in data.items()}}

    @staticmethod
    def _grade(name: str, payload: dict[str, Any]) -> Any:
        return values.to_grade(name, str(payload.get("description") or ""),
                               payload.get("values") or {}, payload.get("familia") or "",
                               payload.get("orden", 50))

    def yaml(self, payload: dict[str, Any]) -> str:
        name = payload.get("name") or "sin-titulo"
        return dump(self._grade(name, payload))

    def save(self, payload: dict[str, Any]) -> dict[str, Any]:
        name = check_name(payload.get("name"))
        grade = self._grade(name, payload)
        target = self.filters_dir / f"{name}.yaml"
        if target.exists() and not payload.get("overwrite"):
            raise ApiError(HTTPStatus.CONFLICT, f"Ya existe el filtro '{name}'.", exists=True)
        self.filters_dir.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix(".yaml.tmp")
        temporary.write_text(dump(grade), encoding="utf-8")
        temporary.replace(target)
        return {"name": name, "path": str(target), "overwritten": bool(payload.get("overwrite"))}


class Handler(BaseHTTPRequestHandler):
    server: EditorServer
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        return

    # ------------------------------------------------------------ plumbing

    def _send(self, status: HTTPStatus, body: bytes, content_type: str,
              extra: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, data: Any, status: HTTPStatus = HTTPStatus.OK) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode(),
                   "application/json; charset=utf-8")

    def _payload(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length") or 0)
        if length > MAX_JSON_BYTES:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "La petición es demasiado grande.")
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError as exc:
            raise ApiError(HTTPStatus.BAD_REQUEST, "La petición no es JSON válido.") from exc
        if not isinstance(data, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "La petición debe ser un objeto JSON.")
        return data

    def _guard(self, action: Any) -> None:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        try:
            if host not in LOCAL_HOSTS:
                raise ApiError(HTTPStatus.FORBIDDEN, "Host no permitido.")
            action()
        except ApiError as exc:
            self._json({"error": exc.message, **exc.extra}, exc.status)
        except values.ValuesError as exc:
            self._json({"error": str(exc)}, HTTPStatus.UNPROCESSABLE_ENTITY)
        except RenderCancelled:
            self._json({"error": "cancelado"}, HTTPStatus.CONFLICT)
        except (ProbeError, tools.ToolFailed, tools.ToolMissing, ValueError) as exc:
            self._json({"error": str(exc).splitlines()[0]}, HTTPStatus.BAD_REQUEST)
        except (BrokenPipeError, ConnectionResetError):
            return

    # ------------------------------------------------------------ routes

    def do_GET(self) -> None:  # noqa: N802
        self._guard(self._get)

    def do_POST(self) -> None:  # noqa: N802
        self._guard(self._post)

    def _get(self) -> None:
        app, path = self.server.app, urlparse(self.path).path
        if path == "/api/schema":
            self._json({"schema": schema_description(), "luts": app.luts})
        elif path == "/api/filters":
            self._json(app.filters())
        elif path == "/api/state":
            self._json(app.state())
        elif path == "/api/frame":
            frame = app.workspace.frame
            if frame is None:
                raise ApiError(HTTPStatus.NOT_FOUND, "No hay un cuadro cargado.")
            self._send(HTTPStatus.OK, frame.read_bytes(), "image/png")
        else:
            self._static(path)

    def _post(self) -> None:
        app, parsed = self.server.app, urlparse(self.path)
        if parsed.path == "/api/source":
            length = int(self.headers.get("Content-Length") or 0)
            filename = unquote(self.headers.get("X-Filename", ""))
            info = app.load_source(parse_qs(parsed.query), self.rfile, length, filename)
            self._json({"source": dataclasses.asdict(info)})
        elif parsed.path == "/api/render":
            data, seconds = app.render(self._payload())
            self._send(HTTPStatus.OK, data, "image/jpeg",
                       {"X-Render-Ms": str(round(seconds * 1000))})
        elif parsed.path == "/api/thumbs":
            self._json(app.thumbs(self._payload()))
        elif parsed.path == "/api/clip":
            clip = app.clip(self._payload())
            self._send(HTTPStatus.OK, clip.path.read_bytes(), "video/mp4",
                       {"X-Clip-Start": f"{clip.start:.3f}",
                        "X-Clip-Duration": f"{clip.duration:.3f}",
                        "X-Clip-Cached": "1" if clip.cached else "0"})
        elif parsed.path == "/api/yaml":
            self._send(HTTPStatus.OK, app.yaml(self._payload()).encode(),
                       "text/plain; charset=utf-8")
        elif parsed.path == "/api/save":
            self._json(app.save(self._payload()))
        else:
            raise ApiError(HTTPStatus.NOT_FOUND, "Ruta desconocida.")

    def _static(self, path: str) -> None:
        root = self.server.app.html_dir.resolve()
        target = (root / ("index.html" if path in ("", "/") else path.lstrip("/"))).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            raise ApiError(HTTPStatus.NOT_FOUND, "No encontrado.")
        kind = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
        textual = kind.startswith("text/") or kind.endswith("javascript")
        charset = "; charset=utf-8" if textual else ""
        self._send(HTTPStatus.OK, target.read_bytes(), kind + charset)


class EditorServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, port: int, app: EditorApp) -> None:
        super().__init__((HOST, port), Handler)
        self.app = app

    @property
    def url(self) -> str:
        return f"http://{HOST}:{self.server_address[1]}/"


def make_server(initial: Path | None = None, *, filters_dir: Path = FILTERS_DIR,
                html_dir: Path = HTML_DIR, port: int = 0,
                workdir: Path | None = None) -> EditorServer:
    """Create the server (not started); `initial` is loaded as the first image or video."""
    workdir = workdir or Path(tempfile.mkdtemp(prefix="enhance-editor-"))
    workdir.mkdir(parents=True, exist_ok=True)
    app = EditorApp(filters_dir, html_dir, workdir)
    if initial is not None:
        app.workspace.load(initial)
    return EditorServer(port, app)


def serve(initial: Path | None, *, open_browser: bool = True, console: Console | None = None,
          port: int = 0) -> int:
    """Run the editor until Ctrl+C; returns the exit code."""
    console = console or Console()
    try:
        server = make_server(initial, port=port)
    except (ProbeError, tools.ToolFailed, tools.ToolMissing) as exc:
        console.print(f"[red]Error:[/red] {exc}")
        return 1
    console.print(f"Editor de filtros en [link={server.url}]{server.url}[/link]  "
                  "(Ctrl+C para cerrar)")
    if open_browser:
        threading.Timer(0.3, webbrowser.open, args=(server.url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        console.print("\nEditor cerrado.")
    finally:
        server.server_close()
        shutil.rmtree(server.app.workdir, ignore_errors=True)
    return 0
