"""Tests for install.sh: syntax, help and option parsing (no downloads)."""
from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "install.sh"


def sh(*args: str, path: str = "/usr/bin:/bin", **extra: str) -> subprocess.CompletedProcess[str]:
    env = {"PATH": path, "ENHANCE_SKIP_PACMAN": "1", **extra}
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
    assert "--luts" in result.stdout and "HaldCLUT" in result.stdout
    assert "uv" in result.stdout and "ENHANCE_SKIP_UV=1" in result.stdout


def test_image_target_touches_only_image_vendor(tmp_path):
    copy = tmp_path / "install.sh"
    shutil.copy(SCRIPT, copy)
    result = subprocess.run(
        [str(copy), "image", "--no-ai"], capture_output=True, text=True, check=False,
        env={"PATH": "/usr/bin:/bin", "ENHANCE_SKIP_PACMAN": "1", "ENHANCE_SKIP_UV": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert (tmp_path / "vendor" / "image").is_dir()
    assert not (tmp_path / "vendor" / "video").exists()
    assert "Descargando" not in result.stdout + result.stderr


def test_image_downloads_pinned_weights(tmp_path):
    # A fake curl proves which file is fetched first, without touching the network.
    copy = tmp_path / "install.sh"
    shutil.copy(SCRIPT, copy)
    curl = tmp_path / "bin" / "curl"
    curl.parent.mkdir()
    curl.write_text("#!/bin/sh\nexit 1\n")
    curl.chmod(0o755)
    result = subprocess.run(
        [str(copy), "image"], capture_output=True, text=True, check=False,
        env={"PATH": f"{curl.parent}:/usr/bin:/bin", "ENHANCE_SKIP_PACMAN": "1",
             "ENHANCE_SKIP_UV": "1"},
    )
    assert result.returncode != 0
    assert "RealESRGAN_x4plus.pth" in result.stderr
    assert not (tmp_path / "vendor" / "video").exists()


def test_unknown_option_fails():
    result = sh("--nope")
    assert result.returncode != 0
    assert "--nope" in result.stderr and "Uso" in result.stderr


def test_script_is_executable():
    assert SCRIPT.stat().st_mode & 0o111


def test_skip_uv_creates_no_venv(tmp_path):
    copy = tmp_path / "install.sh"
    shutil.copy(SCRIPT, copy)
    result = subprocess.run(
        [str(copy), "--no-ai"], capture_output=True, text=True, check=False,
        env={"PATH": "/usr/bin:/bin", "ENHANCE_SKIP_PACMAN": "1", "ENHANCE_SKIP_UV": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / ".venv").exists()


def test_without_luts_flag_creates_no_luts_dir(tmp_path):
    copy = tmp_path / "install.sh"
    shutil.copy(SCRIPT, copy)
    result = subprocess.run(
        [str(copy), "--no-ai"], capture_output=True, text=True, check=False,
        env={"PATH": "/usr/bin:/bin", "ENHANCE_SKIP_PACMAN": "1", "ENHANCE_SKIP_UV": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert not (tmp_path / "vendor" / "luts").exists()


def test_luts_already_installed_downloads_nothing(tmp_path):
    copy = tmp_path / "install.sh"
    shutil.copy(SCRIPT, copy)
    luts = tmp_path / "vendor" / "luts" / "rawtherapee"
    (luts / "Color" / "Fuji").mkdir(parents=True)
    (luts / "Color" / "Fuji" / "x.png").touch()
    (luts / "ATRIBUCION.md").write_text("ok")
    result = subprocess.run(
        [str(copy), "--no-ai", "--luts"], capture_output=True, text=True, check=False,
        env={"PATH": "/usr/bin:/bin", "ENHANCE_SKIP_PACMAN": "1", "ENHANCE_SKIP_UV": "1"},
    )
    assert result.returncode == 0, result.stderr
    assert "ya están instalados" in result.stdout
    assert "Descargando" not in result.stdout + result.stderr


def test_stale_lock_suggests_uv_lock(tmp_path):
    fake = tmp_path / "bin" / "uv"
    fake.parent.mkdir()
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    result = sh("--no-ai", path=f"{fake.parent}:/usr/bin:/bin")
    assert result.returncode != 0
    assert "uv lock" in result.stderr


def test_missing_uv_explains_how_to_install(tmp_path):
    # /usr/bin may hold a uv on some machines; use a PATH with only the basics we need.
    bindir = tmp_path / "bin"
    bindir.mkdir()
    for tool in ("bash", "dirname", "env", "mktemp", "rm", "cat"):
        found = shutil.which(tool)
        if found:
            (bindir / tool).symlink_to(found)
    result = sh("--no-ai", path=str(bindir))
    assert result.returncode != 0
    assert "uv" in result.stderr and "pacman" in result.stderr
