import os
import stat
import sys
import threading
import time

import pytest

from enhance_shared import tools


def make_exe(path, body="#!/bin/sh\nexit 0\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body)
    path.chmod(path.stat().st_mode | stat.S_IEXEC)


def test_find_prefers_vendor_over_path(tmp_path, monkeypatch):
    vendor = tmp_path / "vendor"
    make_exe(vendor / "video" / "bin" / "faketool")
    make_exe(tmp_path / "pathdir" / "faketool")
    monkeypatch.setattr(tools, "VENDOR", vendor)
    monkeypatch.setenv("PATH", str(tmp_path / "pathdir"))
    assert tools.find("faketool") == vendor / "video" / "bin" / "faketool"


def test_find_falls_back_to_path(tmp_path, monkeypatch):
    make_exe(tmp_path / "pathdir" / "faketool")
    monkeypatch.setattr(tools, "VENDOR", tmp_path / "vendor")
    monkeypatch.setenv("PATH", str(tmp_path / "pathdir"))
    assert tools.find("faketool") == tmp_path / "pathdir" / "faketool"


def test_find_missing_explains_how_to_install(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "VENDOR", tmp_path)
    monkeypatch.setenv("PATH", str(tmp_path))
    with pytest.raises(tools.ToolMissing, match=r"install\.sh"):
        tools.find("nope")


def test_models_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(tools, "VENDOR", tmp_path)
    with pytest.raises(tools.ToolMissing, match="modelos"):
        tools.models_dir("rife")
    (tmp_path / "video" / "models" / "rife").mkdir(parents=True)
    assert tools.models_dir("rife") == tmp_path / "video" / "models" / "rife"


def sh(script: str) -> list[str]:
    return ["sh", "-c", script]


def test_run_delivers_lines_without_newline():
    lines: list[str] = []
    tools.run(sh("echo a; echo b; echo c >&2"), cancel=threading.Event(), on_line=lines.append)
    assert sorted(lines) == ["a", "b", "c"]


def test_run_failure_reports_command_code_and_stderr():
    with pytest.raises(tools.ToolFailed) as info:
        tools.run(sh("echo boom >&2; exit 3"), cancel=threading.Event())
    text = str(info.value)
    assert "3" in text and "boom" in text and "exit 3" in text


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:  # zombies count as dead
        return "Z" not in open(f"/proc/{pid}/stat").read().split(")")[-1].split()[0]
    except OSError:
        return False


def run_and_cancel(script: str, tmp_path, monkeypatch, grace: float | None = None):
    if grace is not None:
        monkeypatch.setattr(tools, "KILL_GRACE_SECONDS", grace)
    cancel = threading.Event()
    pidfile = tmp_path / "child.pid"
    threading.Timer(0.6, cancel.set).start()
    start = time.monotonic()
    with pytest.raises(tools.Cancelled):
        tools.run(sh(script.format(pidfile=pidfile)), cancel=cancel)
    return time.monotonic() - start, int(pidfile.read_text())


def test_cancel_kills_process_and_children(tmp_path, monkeypatch):
    elapsed, child = run_and_cancel("sleep 60 & echo $! > {pidfile}; wait", tmp_path, monkeypatch)
    assert elapsed < 4
    time.sleep(0.2)
    assert not alive(child)


def test_cancel_escalates_to_sigkill_when_sigterm_is_ignored(tmp_path, monkeypatch):
    script = "trap '' TERM; sleep 60 & echo $! > {pidfile}; while true; do sleep 1; done"
    elapsed, child = run_and_cancel(script, tmp_path, monkeypatch, grace=1.0)
    assert 1.0 <= elapsed < 5
    time.sleep(0.2)
    assert not alive(child)


@pytest.mark.parametrize("line, expected", [
    ("out_time_us=1000000", [0.5]),
    ("out_time_ms=1000000", [0.5]),
    ("out_time_us=9000000", [1.0]),
    ("frame=10", []),
    ("out_time_us=N/A", []),
    ("progress=continue", []),
])
def test_ffmpeg_progress(line, expected):
    got: list[float] = []
    tools.ffmpeg_progress(2.0, got.append)(line)
    assert got == expected


def test_run_uses_python_for_real_output(tmp_path):
    lines: list[str] = []
    tools.run([sys.executable, "-c", "print('hola')"], cancel=threading.Event(),
              on_line=lines.append)
    assert lines == ["hola"]
