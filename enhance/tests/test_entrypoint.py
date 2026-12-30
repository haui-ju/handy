"""Tests for the enhance.py startup guard and its uv invocation."""
from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ENTRY = Path(__file__).resolve().parent.parent / "enhance.py"


def test_without_dependencies_shows_friendly_message():
    # -I isolates from user site, -S drops site-packages, so `rich` cannot be imported.
    result = subprocess.run(
        [sys.executable, "-I", "-S", str(ENTRY), "in.mp4", "out.mp4"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 3
    assert "uv run enhance.py in.mp4 out.mp4" in result.stderr
    assert "Traceback" not in result.stderr + result.stdout


@pytest.mark.skipif(shutil.which("uv") is None, reason="uv no instalado")
def test_uv_run_help_works():
    result = subprocess.run(
        ["uv", "run", "--frozen", str(ENTRY), "--help"],
        capture_output=True, text=True, check=False, cwd=ENTRY.parent,
    )
    assert result.returncode == 0, result.stderr
    assert "usage" in result.stdout.lower() or "uso" in result.stdout.lower()
