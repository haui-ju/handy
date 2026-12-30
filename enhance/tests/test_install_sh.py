"""Tests for install.sh: syntax, help and option parsing (no downloads)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"


def sh(*args: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": "/usr/bin:/bin", "ENHANCE_SKIP_PACMAN": "1"}
    return subprocess.run(
        [str(SCRIPT), *args], capture_output=True, text=True, env=env, check=False
    )


def test_syntax_is_valid():
    result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck no instalado")
def test_shellcheck_passes():
    result = subprocess.run(["shellcheck", str(SCRIPT)], capture_output=True, text=True)
    assert result.returncode == 0, result.stdout


def test_help_lists_options():
    result = sh("--help")
    assert result.returncode == 0
    assert "--no-ai" in result.stdout and "--no-rife" in result.stdout


def test_unknown_option_fails():
    result = sh("--nope")
    assert result.returncode != 0
    assert "--nope" in result.stderr and "Uso" in result.stderr


def test_script_is_executable():
    assert SCRIPT.stat().st_mode & 0o111
