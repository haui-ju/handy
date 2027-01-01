import threading
from pathlib import Path

import pytest

from enhance_shared import tools
from enhancer import encode
from enhancer.options import Options
from enhancer.stages.base import NullTrace, StageContext


class Recorder:
    def __init__(self) -> None:
        self.rows: list[tuple] = []

    def command(self, cmd, seconds, code, tail) -> None:
        self.rows.append((list(cmd), seconds, code, tail))


def make(trace, cancel=None) -> StageContext:
    return StageContext(Options(), Path("."), cancel or threading.Event(), lambda _: None, trace)


def test_successful_command_is_traced_with_duration_and_code_zero():
    trace = Recorder()
    make(trace).run(["python3", "-c", "pass"])
    cmd, seconds, code, tail = trace.rows[0]
    assert cmd == ["python3", "-c", "pass"] and code == 0 and seconds >= 0 and tail == ""


def test_failed_command_is_traced_with_code_and_stderr_tail():
    trace = Recorder()
    script = "import sys; print('boom detail'); sys.exit(3)"
    with pytest.raises(tools.ToolFailed):
        make(trace).run(["python3", "-c", script])
    _, _, code, tail = trace.rows[0]
    assert code == 3 and "boom detail" in tail


def test_cancellation_propagates_and_is_traced():
    trace, cancel = Recorder(), threading.Event()
    cancel.set()
    with pytest.raises(tools.Cancelled):
        make(trace, cancel).run(["python3", "-c", "import time; time.sleep(30)"])
    assert trace.rows[0][2] is None


def test_default_trace_is_null_and_on_line_is_forwarded():
    ctx = StageContext(Options(), Path("."), threading.Event(), lambda _: None)
    assert isinstance(ctx.trace, NullTrace)
    lines: list[str] = []
    ctx.run(["python3", "-c", "print('hola')"], on_line=lines.append)
    assert lines == ["hola"]


def test_run_encode_falls_back_to_cpu_with_a_note(monkeypatch):
    encode._availability["hw"] = True
    notes, seen = [], []

    def fake_run(cmd, *, cancel, on_line=None, cwd=None):
        seen.append(list(cmd))
        if "hevc_vaapi" in cmd:
            raise tools.ToolFailed("Falló el comando (código 1): x\nboom")

    monkeypatch.setattr(tools, "run", fake_run)
    ctx = StageContext(Options(), Path("."), threading.Event(), notes.append)
    ctx.run_encode(lambda o: ["ffmpeg", *encode.video_args(encode.effective(o))])
    assert [c[2] for c in seen] == ["hevc_vaapi", "libx265"]
    assert notes and "CPU" in notes[0].note
    assert encode.backend(Options()) == "cpu"            # the rest of the run stays on the CPU


def test_run_encode_does_not_retry_cpu_failures_or_cancellations(monkeypatch):
    calls = []

    def failing(cmd, *, cancel, on_line=None, cwd=None):
        calls.append(cmd)
        raise tools.ToolFailed("Falló el comando (código 1): x")

    monkeypatch.setattr(tools, "run", failing)
    ctx = StageContext(Options(), Path("."), threading.Event(), lambda _: None)
    with pytest.raises(tools.ToolFailed):
        ctx.run_encode(lambda o: ["ffmpeg", *encode.video_args(encode.effective(o))])
    assert len(calls) == 1

    encode._availability["hw"] = True

    def cancelled(cmd, *, cancel, on_line=None, cwd=None):
        calls.append(cmd)
        raise tools.Cancelled()

    monkeypatch.setattr(tools, "run", cancelled)
    calls.clear()
    with pytest.raises(tools.Cancelled):
        ctx.run_encode(lambda o: ["ffmpeg", *encode.video_args(encode.effective(o))])
    assert len(calls) == 1
