"""`enhance.py doctor`: is everything needed to enhance photos installed?"""
from __future__ import annotations

from rich.console import Console

from enhance_shared import tools
from imager import engine, models, photo


def checks() -> list[tuple[str, bool, str]]:
    """(label, ok, detail or how to fix it)."""
    rows: list[tuple[str, bool, str]] = []
    try:
        rows.append(("ffmpeg", True, str(tools.find("ffmpeg"))))
    except tools.ToolMissing as exc:
        rows.append(("ffmpeg", False, str(exc)))
    heif = photo.register_heif_opener is not None
    rows.append(("Fotos HEIC", heif, "pillow-heif" if heif else "falta pillow-heif"))
    for model in models.ALL:
        ok = model.installed()
        rows.append((f"Modelo {model.label}", ok,
                     model.xml.name if ok else "falta: ejecuta ../install.sh image"))
    reason = engine.unavailable()
    rows.append(("GPU Intel (OpenVINO)", reason is None, reason or "lista"))
    return rows


def main(console: Console | None = None) -> int:
    console = console or Console()
    rows = checks()
    for label, ok, detail in rows:
        console.print(f"{'✓' if ok else '✗'} {label}: {detail}", highlight=False, markup=False,
                      soft_wrap=True)
    return 0 if all(ok for _label, ok, _detail in rows) else 3
