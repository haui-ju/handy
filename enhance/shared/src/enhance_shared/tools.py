"""The only door to external processes: locating binaries, cancellable execution, progress."""
from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import threading
from collections import deque
from collections.abc import Callable, Sequence
from pathlib import Path

# enhance/vendor/ (this file is enhance/shared/src/enhance_shared/tools.py): video/ holds the
# video tool's binaries and models, luts/ is shared by every enhance tool.
VENDOR = Path(__file__).resolve().parents[3] / "vendor"
KILL_GRACE_SECONDS = 5.0
STDERR_TAIL_LINES = 20
NICE_LEVEL = 10
POLL_SECONDS = 0.2


class ToolMissing(Exception):
    """A required binary or model folder is not installed (Spanish message)."""


class ToolFailed(Exception):
    """A process exited with a non-zero code; includes command, code and output tail."""


class Cancelled(Exception):
    """The cancel event was set while a process was running."""


def find(name: str) -> Path:
    """Locate a binary in vendor/video/bin first, then in PATH."""
    candidate = VENDOR / "video" / "bin" / name
    if candidate.is_file() and os.access(candidate, os.X_OK):
        return candidate
    found = shutil.which(name)
    if found:
        return Path(found)
    raise ToolMissing(
        f"No se encontró '{name}'. Ejecuta ../install.sh para instalarlo "
        "(o instálalo con tu gestor de paquetes)."
    )


def models_dir(tool: str) -> Path:
    """Return vendor/video/models/<tool>/ or raise ToolMissing."""
    path = VENDOR / "video" / "models" / tool
    if not path.is_dir():
        raise ToolMissing(
            f"Faltan los modelos de '{tool}' en {path}. Ejecuta ../install.sh para descargarlos."
        )
    return path


def run(
    cmd: Sequence[str | Path],
    *,
    cancel: threading.Event,
    on_line: Callable[[str], None] | None = None,
    cwd: Path | None = None,
    low_priority: bool = False,
) -> None:
    """Run a command without a shell in its own process group.

    Raises Cancelled if `cancel` is set (SIGTERM, then SIGKILL after 5 s) and
    ToolFailed on a non-zero exit code. `low_priority` runs it under `nice`.
    """
    args = [str(c) for c in cmd]
    nice = shutil.which("nice") if low_priority else None
    if nice:
        args = [nice, "-n", str(NICE_LEVEL), *args]
    tail: deque[str] = deque(maxlen=STDERR_TAIL_LINES)
    proc = subprocess.Popen(
        args, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL,
        text=True, errors="replace", start_new_session=True,
    )
    reader = threading.Thread(target=_pump, args=(proc, tail, on_line), daemon=True)
    reader.start()
    try:
        cancelled = _wait(proc, cancel)
    finally:
        _kill_group(proc, signal.SIGKILL)  # no orphans, even after an unexpected error
        reader.join()
    if cancelled:
        raise Cancelled()
    if proc.returncode != 0:
        raise ToolFailed(
            f"Falló el comando (código {proc.returncode}): {' '.join(args)}\n" + "\n".join(tail)
        )


def _pump(proc: subprocess.Popen, tail: deque[str], on_line: Callable[[str], None] | None) -> None:
    assert proc.stdout is not None
    for raw in proc.stdout:
        line = raw.rstrip("\r\n")
        tail.append(line)
        if on_line is not None:
            on_line(line)


def _wait(proc: subprocess.Popen, cancel: threading.Event) -> bool:
    """Wait for exit; return True if it was cancelled (and the process is dead)."""
    while True:
        try:
            proc.wait(timeout=POLL_SECONDS)
            return False
        except subprocess.TimeoutExpired:
            if cancel.is_set():
                _terminate(proc)
                return True


def _terminate(proc: subprocess.Popen) -> None:
    _kill_group(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=KILL_GRACE_SECONDS)
    except subprocess.TimeoutExpired:
        _kill_group(proc, signal.SIGKILL)
        proc.wait()


def _kill_group(proc: subprocess.Popen, sig: signal.Signals) -> None:
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass


_PROGRESS = re.compile(r"^out_time_(?:us|ms)=(\d+)$")


def ffmpeg_progress(
    total_seconds: float, report: Callable[[float], None]
) -> Callable[[str], None]:
    """Build an on_line callback that turns `-progress pipe:1` output into a 0..1 fraction."""

    def on_line(line: str) -> None:
        match = _PROGRESS.match(line.strip())
        if match and total_seconds > 0:
            seconds = int(match.group(1)) / 1_000_000
            report(min(1.0, seconds / total_seconds))

    return on_line


def spawn(cmd: Sequence[str | Path], *, stdin: int | None = None, stdout: int | None = None,
          pass_fds: Sequence[int] = (), cwd: Path | None = None) -> subprocess.Popen:
    """Start a long-lived process for a pipeline (own process group, stderr captured as bytes).

    The caller owns its pipes; use `terminate` to stop it. Unlike `run`, nothing is read here.
    """
    return subprocess.Popen(
        [str(c) for c in cmd], stdin=stdin, stdout=stdout, stderr=subprocess.PIPE, cwd=cwd,
        bufsize=0, pass_fds=tuple(pass_fds), start_new_session=True)


def terminate(proc: subprocess.Popen, grace: float = KILL_GRACE_SECONDS) -> None:
    """Stop a process and its group: SIGTERM, then SIGKILL after `grace` seconds. Idempotent."""
    if proc.poll() is not None:
        _kill_group(proc, signal.SIGKILL)       # stray children of the group, if any
        return
    _kill_group(proc, signal.SIGTERM)
    try:
        proc.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        _kill_group(proc, signal.SIGKILL)
        proc.wait()
