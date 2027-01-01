"""Getting out of a hung GPU inference: restart in a fresh process, and always end the process.

A hung request cannot be cancelled and its destructor may wait for it forever, so a normal
interpreter shutdown can block. Every way out here skips it.
"""
from __future__ import annotations

import faulthandler
import os
import sys
from collections.abc import Sequence
from pathlib import Path

WATCHDOG_SECONDS = 120.0     # from a detected hang (or the end of the work) to a forced exit


class DeviceHang(Exception):
    """An inference did not come back: this process cannot keep using the GPU."""


def restart_args(argv: Sequence[str], filter_name: str | None) -> list[str]:
    """The same command with the filter already chosen, so nothing is asked again."""
    args = list(argv)
    if filter_name is None:
        return args
    for i, arg in enumerate(args):
        if arg == "--filtro" and (i + 1 == len(args) or args[i + 1].startswith("-")):
            args[i] = f"--filtro={filter_name}"
    return args


def arm_watchdog(seconds: float = WATCHDOG_SECONDS) -> None:
    """Kill the process after `seconds`, even if a native call holds the GIL."""
    faulthandler.dump_traceback_later(seconds, exit=True, file=sys.__stderr__)


def restart_process(entry: Path, args: Sequence[str]) -> None:
    """Replace this process with a fresh one: threads and GPU context of this one disappear."""
    sys.stdout.flush()
    sys.stderr.flush()
    os.execv(sys.executable, [sys.executable, str(entry), *args])


def leave(code: int, seconds: float = WATCHDOG_SECONDS) -> None:
    """Flush and end the process now: no waiting for threads, destructors or `atexit`."""
    arm_watchdog(seconds)                   # a flush into a stuck pipe cannot block forever
    try:
        sys.stdout.flush()
        sys.stderr.flush()
    finally:
        os._exit(code)
