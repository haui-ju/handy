"""Tests for enhancer.doctor with a fake `tools` module (no binaries or GPU needed)."""
from __future__ import annotations

import io
import sys
import types
from pathlib import Path

import pytest
from rich.console import Console

from enhancer import doctor

VULKAN_GPU = [
    "GPU0:", "\tdeviceType = PHYSICAL_DEVICE_TYPE_INTEGRATED_GPU",
    "\tdeviceName = Intel(R) Graphics (ARL)",
]
VULKAN_CPU_ONLY = ["GPU0:", "\tdeviceType = PHYSICAL_DEVICE_TYPE_CPU", "\tdeviceName = llvmpipe"]


class FakeMissing(Exception):
    pass


class FakeFailed(Exception):
    pass


def make_tools(
    binaries: set[str], outputs: dict[str, list[str]], models: set[str], tmp_path: Path
) -> types.SimpleNamespace:
    """Build a fake `tools` module. `outputs` maps 'binary arg' keys to output lines."""

    def find(name: str) -> Path:
        if name not in binaries:
            raise FakeMissing(name)
        return Path("/fake/bin") / name

    def models_dir(tool: str) -> Path:
        if tool not in models:
            raise FakeMissing(tool)
        return tmp_path / tool

    def run(cmd, *, cancel, on_line=None, cwd=None) -> None:
        key = f"{Path(str(cmd[0])).name} {cmd[1] if len(cmd) > 1 else ''}".strip()
        result = outputs.get(key, [])
        if isinstance(result, Exception):
            raise result
        for line in result:
            if on_line:
                on_line(line)

    return types.SimpleNamespace(
        find=find, models_dir=models_dir, run=run, ToolMissing=FakeMissing, ToolFailed=FakeFailed
    )


@pytest.fixture
def full_env(tmp_path, monkeypatch):
    """Everything installed, GPU present."""
    (tmp_path / "rife" / "rife-v4.6").mkdir(parents=True)
    (tmp_path / "realesrgan").mkdir()
    luts = tmp_path / "luts"
    (luts / "Color" / "Fuji").mkdir(parents=True)
    (luts / "Color" / "Fuji" / "Fuji Velvia 50.png").touch()
    (luts / "Negative.png").touch()  # top-level file: not a HaldCLUT of a brand folder
    monkeypatch.setattr(doctor, "LUTS_DIR", luts)
    outputs = {
        "ffmpeg -hide_banner": [" V..... libx265  x265", " ... vidstabdetect  V->V  detect"],
        "vulkaninfo --summary": VULKAN_GPU,
    }
    binaries = {"ffmpeg", "ffprobe", "vulkaninfo", "realesrgan-ncnn-vulkan", "rife-ncnn-vulkan",
                "uv"}

    def install(**changes):
        fake = make_tools(
            changes.get("binaries", binaries),
            changes.get("outputs", outputs),
            changes.get("models", {"realesrgan", "rife"}),
            tmp_path,
        )
        monkeypatch.setattr(doctor, "tools", fake)
        return fake

    install()
    install.binaries, install.outputs = binaries, outputs
    return install


def by_key(results):
    return {r.key: r for r in results}


def test_everything_ok(full_env):
    results = by_key(doctor.run_checks())
    assert results["hw_encode"].status == "warn"        # tests run with hardware encoding off
    assert all(r.status == "ok" for key, r in results.items()
               if key not in ("calibration", "hw_encode"))
    assert results["calibration"].status == "warn"      # informative; never blocks a mode
    assert doctor.available_modes(list(results.values())) == ["clean", "ai", "fps"]


def test_broken_check_does_not_hide_others(full_env, monkeypatch):
    def boom():
        raise RuntimeError("kaput")

    checks = (("a", "A", boom), ("python", "Python", doctor.check_python))
    monkeypatch.setattr(doctor, "CHECKS", checks)
    results = by_key(doctor.run_checks())
    assert results["a"].status == "fail" and "kaput" in results["a"].detail
    assert results["python"].status == "ok"


def test_old_python_fails_with_required_version(monkeypatch):
    monkeypatch.setattr(sys, "version_info", (3, 10, 4, "final", 0))
    result = doctor.check_python()
    assert result.status == "fail" and "3.11" in result.detail


def test_rich_import_error(monkeypatch):
    def fail(name):
        raise ImportError(name)

    monkeypatch.setattr(doctor.importlib, "import_module", fail)
    assert doctor.check_rich().status == "fail"


def test_rich_failure_suggests_uv_sync(monkeypatch):
    def fail(name):
        raise ImportError(name)

    monkeypatch.setattr(doctor.importlib, "import_module", fail)
    assert doctor.check_rich().fix == "uv sync"


def test_uv_present(full_env):
    assert by_key(doctor.run_checks())["uv"].status == "ok"


def test_uv_missing_is_warning_and_does_not_block(full_env):
    full_env(binaries={"ffmpeg", "ffprobe", "vulkaninfo"})
    results = by_key(doctor.run_checks())
    assert results["uv"].status == "warn"
    assert results["uv"].fix == "sudo pacman -S --needed uv"
    assert results["ffmpeg"].status == "ok"
    assert "clean" in doctor.available_modes(list(results.values()))


def test_ffmpeg_missing(full_env):
    full_env(binaries={"vulkaninfo"})
    results = by_key(doctor.run_checks())
    assert results["ffmpeg"].status == "fail"
    assert results["ffmpeg"].fix == "sudo pacman -S --needed ffmpeg"
    assert results["libx265"].status == "fail"
    assert doctor.available_modes(list(results.values())) == []


def test_without_libx265(full_env):
    full_env(outputs={"ffmpeg -hide_banner": [" V..... libx264  x264"],
                      "vulkaninfo --summary": VULKAN_GPU})
    result = by_key(doctor.run_checks())["libx265"]
    assert result.status == "fail" and "ffmpeg completo" in result.fix


def test_without_vidstab_is_warning(full_env):
    full_env(outputs={"ffmpeg -hide_banner": [" V..... libx265  x265"],
                      "vulkaninfo --summary": VULKAN_GPU})
    results = by_key(doctor.run_checks())
    assert results["vidstab"].status == "warn"
    assert "clean" in doctor.available_modes(list(results.values()))


def test_missing_realesrgan_binary_is_warning(full_env):
    full_env(binaries={"ffmpeg", "ffprobe", "vulkaninfo"})
    result = by_key(doctor.run_checks())["realesrgan"]
    assert result.status == "warn" and result.fix == "../install.sh"


def test_missing_models_is_warning(full_env):
    full_env(models=set())
    results = by_key(doctor.run_checks())
    assert results["realesrgan"].status == "warn"
    assert results["rife"].status == "warn"


def test_missing_rife_model_is_warning(full_env, tmp_path):
    (tmp_path / "rife" / "rife-v4.6").rmdir()
    result = by_key(doctor.run_checks())["rife"]
    assert result.status == "warn" and "rife-v4.6" in result.detail


def test_luts_present_counts_hald_cluts(full_env):
    result = by_key(doctor.run_checks())["luts"]
    assert result.status == "ok" and result.label == "LUTs de película"
    assert result.detail.startswith("1 HaldCLUT")


def test_luts_absent_is_informational(full_env, tmp_path, monkeypatch):
    monkeypatch.setattr(doctor, "LUTS_DIR", tmp_path / "no-existe")
    results = doctor.run_checks()
    luts = by_key(results)["luts"]
    assert luts.status == "warn" and luts.fix == "opcional: ../install.sh --luts"
    assert doctor.available_modes(results) == ["clean", "ai", "fps"]
    buffer, console = capture()
    assert doctor.main(console) == 0
    assert "opcional: ../install.sh --luts" in buffer.getvalue()


def test_luts_empty_folder_counts_as_absent(full_env, tmp_path, monkeypatch):
    (tmp_path / "vacio").mkdir()
    monkeypatch.setattr(doctor, "LUTS_DIR", tmp_path / "vacio")
    assert by_key(doctor.run_checks())["luts"].status == "warn"


def test_gpu_present(full_env):
    assert by_key(doctor.run_checks())["gpu"].detail == "Intel(R) Graphics (ARL)"


def test_gpu_absent_or_cpu_only(full_env):
    full_env(outputs={"ffmpeg -hide_banner": [" libx265 vidstabdetect"],
                      "vulkaninfo --summary": VULKAN_CPU_ONLY})
    result = by_key(doctor.run_checks())["gpu"]
    assert result.status == "warn" and "vulkan-intel" in result.fix


def test_gpu_without_vulkaninfo_uses_real_probe(full_env, tmp_path, monkeypatch):
    fake = full_env(binaries={"ffmpeg", "ffprobe", "realesrgan-ncnn-vulkan"})
    original_run = fake.run

    def run(cmd, **kwargs):
        original_run(cmd, **kwargs)
        if Path(str(cmd[0])).name == "realesrgan-ncnn-vulkan":
            Path(str(cmd[cmd.index("-o") + 1])).write_bytes(b"png")

    fake.run = run
    assert by_key(doctor.run_checks())["gpu"].status == "ok"


def test_gpu_probe_failure(full_env):
    fake = full_env(binaries={"ffmpeg", "ffprobe", "realesrgan-ncnn-vulkan"})
    original_run = fake.run

    def run(cmd, **kwargs):
        if Path(str(cmd[0])).name == "realesrgan-ncnn-vulkan":
            raise FakeFailed("no device")
        original_run(cmd, **kwargs)

    fake.run = run
    assert by_key(doctor.run_checks())["gpu"].status == "warn"


def test_tool_error_is_a_row_not_a_crash(full_env):
    full_env(outputs={"ffmpeg -hide_banner": FakeFailed("segfault")})
    results = by_key(doctor.run_checks())
    assert results["libx265"].status == "fail"
    assert results["python"].status == "ok"


def row(key, status):
    return doctor.CheckResult(key, key, status)


@pytest.mark.parametrize(
    ("good", "expected"),
    [
        ({"python", "rich", "ffmpeg", "ffprobe", "libx265"}, ["clean"]),
        ({"python", "rich", "ffmpeg", "ffprobe", "libx265", "realesrgan", "gpu"}, ["clean", "ai"]),
        ({"python", "rich", "ffmpeg", "ffprobe", "libx265", "rife", "gpu", "realesrgan"},
         ["clean", "ai", "fps"]),
        ({"realesrgan", "rife", "gpu"}, []),
    ],
)
def test_available_modes(good, expected):
    keys = good | {"python", "rich", "ffmpeg", "ffprobe", "libx265", "realesrgan", "rife", "gpu",
                   "vidstab"}
    results = [row(k, "ok" if k in good else "warn") for k in keys]
    assert doctor.available_modes(results) == expected


def capture(monkeypatch=None):
    buffer = io.StringIO()
    return buffer, Console(file=buffer, width=120, force_terminal=False)


def test_main_exit_code_zero_and_output(full_env):
    full_env(binaries={"ffmpeg", "ffprobe"})
    buffer, console = capture()
    assert doctor.main(console) == 0
    text = buffer.getvalue()
    assert "✓" in text and "!" in text
    assert "../install.sh" in text
    assert "Modos disponibles: clean" in text and "ai" not in text.splitlines()[-1]


def test_main_exit_code_nonzero_when_clean_cannot_run(full_env):
    full_env(binaries=set())
    buffer, console = capture()
    assert doctor.main(console) == 1
    text = buffer.getvalue()
    assert "✗" in text and "sudo pacman -S --needed ffmpeg" in text
    assert "ninguno" in text.splitlines()[-1]


def test_main_full_environment(full_env):
    buffer, console = capture()
    assert doctor.main(console) == 0
    assert "Modos disponibles: clean, ai, fps" in buffer.getvalue()


def test_hw_encode_row_is_ok_when_available_and_never_blocks(full_env):
    from enhancer import encode
    encode._availability["hw"] = True
    row = doctor.check_hw_encode()
    assert row.status == "ok" and "hevc_vaapi" in row.detail
    encode._availability["hw"] = False
    row = doctor.check_hw_encode()
    assert row.status == "warn" and row.fix
