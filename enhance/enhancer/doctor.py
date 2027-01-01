"""Environment diagnosis: what is installed, how to fix what is not, and which modes can run.

Every check is an independent function returning a CheckResult; a broken check never hides
the others. External processes are launched only through `enhancer.tools`.
"""
from __future__ import annotations

import importlib
import sys
import tempfile
import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from rich.console import Console
from rich.table import Table

from enhancer import calibration, encode, tools

Status = Literal["ok", "warn", "fail"]

SYMBOLS: dict[str, str] = {"ok": "✓", "warn": "!", "fail": "✗"}
STYLES: dict[str, str] = {"ok": "green", "warn": "yellow", "fail": "red"}
MIN_PYTHON = (3, 11)
RIFE_MODEL = "rife-v4.6"
ESRGAN_PROBE_MODEL = "realesr-animevideov3"
PACMAN_FFMPEG = "sudo pacman -S --needed ffmpeg"
INSTALL_FIX = "./install.sh"
UV_SYNC_FIX = "uv sync"
PACMAN_UV = "sudo pacman -S --needed uv"
LUTS_DIR = Path(__file__).resolve().parent.parent / "vendor" / "luts" / "rawtherapee"
LUTS_FIX = "opcional: ./install.sh --luts"
VULKAN_FIX = "sudo pacman -S --needed vulkan-intel vulkan-icd-loader vulkan-tools"


@dataclass(frozen=True)
class CheckResult:
    """Outcome of one check."""

    key: str
    label: str
    status: Status
    detail: str = ""
    fix: str = ""


Check = Callable[[], CheckResult]


def _ok(key: str, label: str, detail: str = "") -> CheckResult:
    return CheckResult(key, label, "ok", detail)


def _warn(key: str, label: str, detail: str, fix: str) -> CheckResult:
    return CheckResult(key, label, "warn", detail, fix)


def _fail(key: str, label: str, detail: str, fix: str) -> CheckResult:
    return CheckResult(key, label, "fail", detail, fix)


def _capture(cmd: list[str | Path]) -> list[str]:
    """Run a command through tools.run and return its output lines."""
    lines: list[str] = []
    tools.run(cmd, cancel=threading.Event(), on_line=lines.append)
    return lines


def guarded(key: str, label: str, check: Check) -> CheckResult:
    """Run `check`, turning any exception into a failing row instead of propagating it."""
    try:
        return check()
    except tools.ToolMissing as exc:
        return _fail(key, label, str(exc), INSTALL_FIX)
    except tools.ToolFailed as exc:
        return _fail(key, label, f"{label} devolvió un error: {_first_line(exc)}", "")
    except Exception as exc:  # noqa: BLE001 - a check must never break the report
        return _fail(key, label, f"Error inesperado: {exc}", "")


def _first_line(exc: Exception) -> str:
    return str(exc).splitlines()[0] if str(exc) else exc.__class__.__name__


# --- Python checks ----------------------------------------------------------
def check_python() -> CheckResult:
    version = tuple(sys.version_info[:3])
    text = ".".join(str(part) for part in version)
    if version >= MIN_PYTHON:
        return _ok("python", "Python", text)
    need = ".".join(str(part) for part in MIN_PYTHON)
    return _fail("python", "Python", f"Versión {text}; se requiere {need} o superior",
                 UV_SYNC_FIX)


def check_uv() -> CheckResult:
    try:
        path = tools.find("uv")
    except tools.ToolMissing:
        return _warn("uv", "uv", "No se encontró 'uv' (gestiona el entorno de Python)", PACMAN_UV)
    return _ok("uv", "uv", str(path))


def check_rich() -> CheckResult:
    try:
        importlib.import_module("rich")
    except ImportError:
        return _fail("rich", "rich", "No se puede importar 'rich'", UV_SYNC_FIX)
    return _ok("rich", "rich", "importable")


# --- ffmpeg checks ----------------------------------------------------------
def _check_binary(name: str) -> CheckResult:
    try:
        path = tools.find(name)
    except tools.ToolMissing:
        return _fail(name, name, "No se encontró en el sistema", PACMAN_FFMPEG)
    return _ok(name, name, str(path))


def check_ffmpeg() -> CheckResult:
    return _check_binary("ffmpeg")


def check_ffprobe() -> CheckResult:
    return _check_binary("ffprobe")


def _ffmpeg_listing(option: str) -> list[str]:
    return _capture([tools.find("ffmpeg"), "-hide_banner", option])


def _lists_name(lines: list[str], name: str) -> bool:
    return any(name in line.split() for line in lines)


def check_libx265() -> CheckResult:
    try:
        found = _lists_name(_ffmpeg_listing("-encoders"), "libx265")
    except tools.ToolMissing:
        return _fail("libx265", "libx265", "ffmpeg no está disponible", PACMAN_FFMPEG)
    if found:
        return _ok("libx265", "libx265", "codificador disponible")
    return _fail("libx265", "libx265", "Este ffmpeg no incluye libx265",
                 "Instala un ffmpeg completo: " + PACMAN_FFMPEG)


def check_hw_encode() -> CheckResult:
    label = "Codificación por hardware"
    if encode.hw_available():
        return _ok("hw_encode", label, f"hevc_vaapi en {encode.VAAPI_DEVICE}")
    return _warn("hw_encode", label, "hevc_vaapi no disponible: se codifica con libx265 (CPU, "
                 "mucho más lento)", "sudo pacman -S --needed intel-media-driver libva-utils")


def check_vidstab() -> CheckResult:
    try:
        found = _lists_name(_ffmpeg_listing("-filters"), "vidstabdetect")
    except tools.ToolMissing:
        return _warn("vidstab", "vidstab", "ffmpeg no está disponible", PACMAN_FFMPEG)
    if found:
        return _ok("vidstab", "vidstab", "filtro disponible")
    return _warn("vidstab", "vidstab", "Sin vidstab: --estabilizar no funcionará",
                 "Instala un ffmpeg completo: " + PACMAN_FFMPEG)


# --- AI tool checks ---------------------------------------------------------
def _check_ai_tool(
    key: str, label: str, binary: str, models: str, model: str | None
) -> CheckResult:
    try:
        tools.find(binary)
        folder = tools.models_dir(models)
    except tools.ToolMissing as exc:
        return _warn(key, label, _first_line(exc), INSTALL_FIX)
    if model is not None and not (folder / model).is_dir():
        return _warn(key, label, f"Falta el modelo {model}", INSTALL_FIX + " (sin --no-rife)")
    return _ok(key, label, "binario y modelos presentes")


def check_realesrgan() -> CheckResult:
    return _check_ai_tool("realesrgan", "Real-ESRGAN", "realesrgan-ncnn-vulkan", "realesrgan", None)


def check_rife() -> CheckResult:
    return _check_ai_tool("rife", "RIFE", "rife-ncnn-vulkan", "rife", RIFE_MODEL)


def check_openvino() -> CheckResult:
    """The `rapido` engine: OpenVINO + official weights + an Intel GPU it can see."""
    from enhancer import ai_openvino
    label = "Motor rápido (OpenVINO)"
    reason = ai_openvino.unavailable()
    if reason:
        return _warn("openvino", label, f"{reason}; --model rapido usará fast (ncnn), mucho más "
                     "lento", INSTALL_FIX)
    import openvino
    int8 = "con INT8 (NNCF)" if ai_openvino.has_module("nncf") else "solo FP16 (falta nncf)"
    extra = (" · sin pesos de --model calidad (./install.sh)"
             if ai_openvino.missing_weights("calidad") else "")
    return _ok("openvino", label, f"openvino {openvino.__version__} · "
               f"{ai_openvino.device_name()} · {int8}{extra}")


# --- Film LUTs (optional pack; never affects the modes) ---------------------
def check_luts() -> CheckResult:
    count = len(list(LUTS_DIR.glob("*/*/*.png"))) if LUTS_DIR.is_dir() else 0
    if count:
        return _ok("luts", "LUTs de película", f"{count} HaldCLUT en {LUTS_DIR}")
    return _warn("luts", "LUTs de película", "Pack de LUT de película no instalado", LUTS_FIX)


# --- GPU --------------------------------------------------------------------
def _gpu_devices(lines: list[str]) -> list[str]:
    """Names of non-CPU Vulkan devices found in `vulkaninfo --summary` output."""
    names: list[str] = []
    is_cpu = False
    for line in lines:
        key, _, value = (part.strip() for part in line.partition("="))
        if key == "deviceType":
            is_cpu = "CPU" in value
        elif key == "deviceName" and not is_cpu:
            names.append(value)
    return names


def _gpu_from_vulkaninfo() -> CheckResult:
    names = _gpu_devices(_capture([tools.find("vulkaninfo"), "--summary"]))
    if names:
        return _ok("gpu", "GPU Vulkan", ", ".join(names))
    return _warn("gpu", "GPU Vulkan", "No hay ningún dispositivo Vulkan visible", VULKAN_FIX)


def _gpu_from_probe() -> CheckResult:
    """Fallback when vulkaninfo is missing: upscale a tiny generated PNG with Real-ESRGAN."""
    binary = tools.find("realesrgan-ncnn-vulkan")
    models = tools.models_dir("realesrgan")
    ffmpeg = tools.find("ffmpeg")
    with tempfile.TemporaryDirectory(prefix="enhance-doctor-") as tmp:
        src, dst = Path(tmp, "in.png"), Path(tmp, "out.png")
        _capture([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "testsrc=size=64x64:rate=1",
                  "-frames:v", "1", src])
        _capture([binary, "-i", src, "-o", dst, "-m", models, "-n", ESRGAN_PROBE_MODEL, "-s", "2"])
        if not dst.is_file():
            raise tools.ToolFailed("Real-ESRGAN no generó la imagen de prueba")
    return _ok("gpu", "GPU Vulkan", "prueba con Real-ESRGAN correcta")


def check_gpu() -> CheckResult:
    try:
        return _gpu_from_vulkaninfo()
    except tools.ToolMissing:
        pass
    except tools.ToolFailed:
        return _warn("gpu", "GPU Vulkan", "vulkaninfo falló: sin GPU utilizable", VULKAN_FIX)
    try:
        return _gpu_from_probe()
    except tools.ToolMissing:
        return _warn("gpu", "GPU Vulkan", "No se pudo comprobar (falta vulkaninfo)",
                     "sudo pacman -S --needed vulkan-tools")
    except tools.ToolFailed:
        return _warn("gpu", "GPU Vulkan", "La prueba con Real-ESRGAN falló", VULKAN_FIX)


def check_calibration() -> CheckResult:
    """Informative: whether `enhance.py benchmark` has tuned this machine (never blocks a mode)."""
    summary = calibration.benchmark_summary()
    if summary is None:
        return _warn("calibration", "Calibración de GPU", "Sin calibración: se usan valores "
                     "por defecto", "uv run enhance.py benchmark")
    date, settings = summary
    return _ok("calibration", "Calibración de GPU", f"{date} · {settings}")


def ffmpeg_version() -> str:
    """First line of `ffmpeg -version`, e.g. "ffmpeg version 7.1 ..."; reused by the run log."""
    return _capture([tools.find("ffmpeg"), "-version"])[0]


def gpu_names() -> str:
    """Vulkan device names (or the probe result); reused by the run log."""
    return check_gpu().detail


CHECKS: tuple[tuple[str, str, Check], ...] = (
    ("uv", "uv", check_uv),
    ("python", "Python", check_python),
    ("rich", "rich", check_rich),
    ("ffmpeg", "ffmpeg", check_ffmpeg),
    ("ffprobe", "ffprobe", check_ffprobe),
    ("libx265", "libx265", check_libx265),
    ("hw_encode", "Codificación por hardware", check_hw_encode),
    ("vidstab", "vidstab", check_vidstab),
    ("realesrgan", "Real-ESRGAN", check_realesrgan),
    ("rife", "RIFE", check_rife),
    ("openvino", "Motor rápido (OpenVINO)", check_openvino),
    ("gpu", "GPU Vulkan", check_gpu),
    ("luts", "LUTs de película", check_luts),
    ("calibration", "Calibración de GPU", check_calibration),
)


def run_checks() -> list[CheckResult]:
    return [guarded(key, label, check) for key, label, check in CHECKS]


# --- Modes ------------------------------------------------------------------
def available_modes(results: list[CheckResult]) -> list[str]:
    """Derive the usable modes (clean / ai / fps) from check results."""
    good = {r.key for r in results if r.status == "ok"}
    clean = {"python", "rich", "ffmpeg", "ffprobe", "libx265"} <= good
    modes = ["clean"] if clean else []
    if clean and {"realesrgan", "gpu"} <= good:
        modes.append("ai")
    if clean and {"rife", "gpu"} <= good:
        modes.append("fps")
    return modes


# --- Output -----------------------------------------------------------------
def render(results: list[CheckResult], console: Console) -> None:
    table = Table(title="Diagnóstico de enhance")
    table.add_column("Estado", justify="center")
    table.add_column("Chequeo")
    table.add_column("Detalle", overflow="fold")
    for r in results:
        mark = f"[{STYLES[r.status]}]{SYMBOLS[r.status]}[/]"
        table.add_row(mark, r.label, r.detail)
    console.print(table)
    for r in (r for r in results if r.status != "ok" and r.fix):
        console.print(f"{SYMBOLS[r.status]} {r.label}: {r.fix}", markup=False)


def summary_line(modes: list[str]) -> str:
    if not modes:
        return "Modos disponibles: ninguno (corrige los errores ✗ de arriba)."
    return "Modos disponibles: " + ", ".join(modes)


def main(console: Console | None = None) -> int:
    """Print the diagnosis; return 0 if the clean mode can run, 1 otherwise."""
    out = console or Console()
    results = run_checks()
    modes = available_modes(results)
    render(results, out)
    out.print(summary_line(modes), markup=False)
    return 0 if "clean" in modes else 1
