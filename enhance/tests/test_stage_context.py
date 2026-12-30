import threading
from pathlib import Path

import pytest

from enhancer import tools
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
