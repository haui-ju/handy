"""YAML filters: frozen dataclasses, declarative validation, loading and fingerprint.

Every dataclass field carries its validation rule in `metadata` (kind, range, choices), so the
loader is generic and the YAML keys (Spanish, Lightroom names) are the dataclass field names.
"""
from __future__ import annotations

import dataclasses
import difflib
import hashlib
import json
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from enhancer import tools

FILTERS_DIR = Path(__file__).resolve().parent.parent.parent / "filtros"
DEFAULT_LUT_DIRS = (tools.VENDOR / "luts",)
NORMAL = "normal"

Points = tuple[tuple[float, float], ...]


def _num(default: float, lo: float, hi: float) -> Any:
    return field(default=float(default), metadata={"kind": "num", "lo": lo, "hi": hi})


def _flag() -> Any:
    return field(default=False, metadata={"kind": "bool"})


def _choice(default: str, options: tuple[str, ...], allow_false: bool = False) -> Any:
    return field(default=default, metadata={"kind": "choice", "options": options,
                                            "allow_false": allow_false})


def _curve() -> Any:
    return field(default=(), metadata={"kind": "curve"})


def _node(cls: type) -> Any:
    return field(default_factory=cls, metadata={"kind": "node", "cls": cls})


@dataclass(frozen=True)
class Correction:
    balance_blancos_auto: bool = _flag()
    niveles_auto: bool = _flag()
    antiparpadeo: bool = _flag()
    quitar_bloques: str = _choice("no", ("suave", "fuerte"), allow_false=True)
    tinte_sombras: float = _num(0, -100, 100)     # negative = cooler (blue), positive = warmer
    tinte_luces: float = _num(0, -100, 100)


@dataclass(frozen=True)
class Basic:
    exposicion: float = _num(0, -3, 3)           # EV
    contraste: float = _num(0, -100, 100)
    iluminaciones: float = _num(0, -100, 100)
    sombras: float = _num(0, -100, 100)
    blancos: float = _num(0, -100, 100)
    negros: float = _num(0, -100, 100)
    temperatura: float = _num(0, -100, 100)      # negative = cooler
    matiz: float = _num(0, -100, 100)            # positive = magenta
    textura: float = _num(0, -100, 100)
    claridad: float = _num(0, -100, 100)
    neblina: float = _num(0, -100, 100)
    intensidad: float = _num(0, -100, 100)
    saturacion: float = _num(0, -100, 100)


@dataclass(frozen=True)
class Curve:
    maestra: Points = _curve()
    rojo: Points = _curve()
    verde: Points = _curve()
    azul: Points = _curve()


@dataclass(frozen=True)
class ColorAdjust:
    tono: float = _num(0, -100, 100)
    saturacion: float = _num(0, -100, 100)
    luminancia: float = _num(0, -100, 100)


@dataclass(frozen=True)
class ColorMix:
    rojo: ColorAdjust = _node(ColorAdjust)
    naranja: ColorAdjust = _node(ColorAdjust)
    amarillo: ColorAdjust = _node(ColorAdjust)
    verde: ColorAdjust = _node(ColorAdjust)
    aguamarina: ColorAdjust = _node(ColorAdjust)
    azul: ColorAdjust = _node(ColorAdjust)
    morado: ColorAdjust = _node(ColorAdjust)
    magenta: ColorAdjust = _node(ColorAdjust)


@dataclass(frozen=True)
class Zone:
    tono: float = _num(0, 0, 360)
    saturacion: float = _num(0, 0, 100)


@dataclass(frozen=True)
class ColorGrade:
    sombras: Zone = _node(Zone)
    medios: Zone = _node(Zone)
    luces: Zone = _node(Zone)


@dataclass(frozen=True)
class Lut:
    archivo: str = field(default="", metadata={"kind": "text"})
    intensidad: float = _num(100, 0, 100)
    path: Path | None = field(default=None, metadata={"kind": "internal"})  # resolved file


@dataclass(frozen=True)
class NoiseReduction:
    luminancia: float = _num(0, 0, 100)
    color: float = _num(0, 0, 100)
    calidad: str = _choice("rapida", ("rapida", "alta"))


@dataclass(frozen=True)
class Sharpen:
    cantidad: float = _num(0, 0, 150)


@dataclass(frozen=True)
class Detail:
    reduccion_ruido: NoiseReduction = _node(NoiseReduction)
    enfoque: Sharpen = _node(Sharpen)
    quitar_bandas: float = _num(0, 0, 100)


@dataclass(frozen=True)
class Effects:
    vineta: float = _num(0, -100, 0)             # only darkening corners is supported
    granulado: float = _num(0, 0, 100)
    blanco_negro: bool = _flag()


@dataclass(frozen=True)
class Grade:
    name: str
    description: str = ""
    correccion: Correction = _node(Correction)
    basico: Basic = _node(Basic)
    curva: Curve = _node(Curve)
    mezcla_colores: ColorMix = _node(ColorMix)
    gradacion_color: ColorGrade = _node(ColorGrade)
    lut: Lut = _node(Lut)
    detalle: Detail = _node(Detail)
    efectos: Effects = _node(Effects)


@dataclass(frozen=True)
class FilterSet:
    filters: dict[str, Grade]     # ordered: normal first, then alphabetical
    errors: dict[str, str]        # file name -> Spanish message


# ---------------------------------------------------------------- validation

def _fmt(number: float) -> str:
    return f"{number:g}"


def _is_number(value: Any) -> bool:
    return isinstance(value, int | float) and not isinstance(value, bool)


def _parse_points(value: Any) -> Points | str:
    """Parse 'x/y x/y' (or a list of them) into points; a str result is an error message."""
    tokens = value.split() if isinstance(value, str) else value
    if not isinstance(tokens, list | tuple) or not tokens:
        return "debe ser una lista de puntos 'x/y' entre 0 y 1"
    points: list[tuple[float, float]] = []
    for token in tokens:
        try:
            x, y = (float(part) for part in str(token).split("/"))
        except ValueError:
            return f"el punto '{token}' no tiene la forma x/y"
        if not (0 <= x <= 1 and 0 <= y <= 1):
            return f"el punto '{token}' debe estar entre 0 y 1"
        if points and x <= points[-1][0]:
            return f"las x de los puntos deben ir en orden creciente ('{token}')"
        points.append((x, y))
    return tuple(points)


def _check_value(meta: Any, value: Any, path: str) -> tuple[Any, str | None]:
    """Return (normalized value, None) or (None, Spanish problem without the file name)."""
    kind = meta["kind"]
    if kind == "num":
        if not _is_number(value):
            return None, f"'{path}' debe ser un número"
        if not meta["lo"] <= value <= meta["hi"]:
            return None, (f"'{path}' admite de {_fmt(meta['lo'])} a {_fmt(meta['hi'])} "
                          f"(recibido {_fmt(value)})")
        return float(value), None
    if kind == "bool":
        ok = isinstance(value, bool)
        return (value, None) if ok else (None, f"'{path}' debe ser true o false")
    if kind == "text":
        return (value, None) if isinstance(value, str) else (None, f"'{path}' debe ser texto")
    if kind == "choice":
        if value is False and meta["allow_false"]:
            return "no", None
        if value in meta["options"]:
            return value, None
        options = [*(["false"] if meta["allow_false"] else []), *meta["options"]]
        return None, f"'{path}' admite: {', '.join(options)}"
    if value in (None, "", []):
        return (), None
    points = _parse_points(value)
    return (None, f"'{path}' {points}") if isinstance(points, str) else (points, None)


def _unknown_key(key: Any, known: list[str], path: str) -> str:
    where = f"{path}.{key}" if path else str(key)
    close = difflib.get_close_matches(str(key), known, n=1)
    hint = f" ¿Quisiste decir '{close[0]}'?" if close else f" Campos válidos: {', '.join(known)}."
    return f"'{where}' no existe.{hint}"


def _build(cls: type, data: Any, path: str, problems: list[str], **fixed: Any) -> Any:
    """Build dataclass `cls` from a YAML mapping, appending Spanish problems."""
    if data is None:
        data = {}
    if not isinstance(data, dict):
        problems.append(f"'{path}' debe ser un bloque con campos")
        return cls(**fixed)
    fields = [f for f in dataclasses.fields(cls)
              if f.name not in fixed and f.metadata.get("kind") != "internal"]
    known = [f.name for f in fields]
    for key in data:
        if key not in known:
            problems.append(_unknown_key(key, known, path))
    values: dict[str, Any] = dict(fixed)
    for spec in fields:
        if spec.name not in data:
            continue
        sub = f"{path}.{spec.name}" if path else spec.name
        if spec.metadata["kind"] == "node":
            values[spec.name] = _build(spec.metadata["cls"], data[spec.name], sub, problems)
            continue
        value, problem = _check_value(spec.metadata, data[spec.name], sub)
        if problem:
            problems.append(problem)
        else:
            values[spec.name] = value
    return cls(**values)


def _resolve_lut(lut: Lut, directory: Path, lut_dirs: Sequence[Path]) -> Lut | str:
    """Find the LUT file: absolute, relative to the filters folder, then the pack folders."""
    if not lut.archivo:
        return lut
    given = Path(lut.archivo).expanduser()
    candidates = [given] if given.is_absolute() else [
        directory / given, *(base / given for base in lut_dirs)]
    for candidate in candidates:
        if candidate.is_file():
            return dataclasses.replace(lut, path=candidate)
    return f"'lut.archivo' apunta a '{lut.archivo}', que no existe"


def _load_file(file: Path, lut_dirs: Sequence[Path]) -> Grade:
    """Parse one YAML file; raise ValueError with the Spanish message (without file name)."""
    try:
        data = yaml.safe_load(file.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        mark = getattr(exc, "problem_mark", None)
        line = f" en la línea {mark.line + 1}" if mark else ""
        raise ValueError(f"error de sintaxis YAML{line}: "
                         f"{getattr(exc, 'problem', None) or exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("el archivo debe ser un bloque con campos (nombre, descripcion, ...)")
    name = file.stem
    problems: list[str] = []
    title = data.pop("nombre", name)
    if title != name:
        problems.append(f"'nombre' es '{title}' pero el archivo se llama '{name}'; deben coincidir")
    description = data.pop("descripcion", "")
    if not isinstance(description, str):
        problems.append("'descripcion' debe ser texto")
        description = ""
    grade = _build(Grade, data, "", problems, name=name, description=description.strip())
    lut = _resolve_lut(grade.lut, file.parent, lut_dirs)
    if isinstance(lut, str):
        problems.append(lut)
    else:
        grade = dataclasses.replace(grade, lut=lut)
    if problems:
        raise ValueError("\n  ".join(problems))
    return grade


def load_filters(directory: Path, lut_dirs: Sequence[Path] = ()) -> FilterSet:
    """Load every `*.yaml` in `directory`; a broken file only adds an entry to `errors`."""
    grades: dict[str, Grade] = {}
    errors: dict[str, str] = {}
    for file in sorted(directory.glob("*.yaml")):
        try:
            grades[file.stem] = _load_file(file, lut_dirs)
        except ValueError as exc:
            errors[file.name] = f"{file.name}: {exc}"
        except OSError as exc:
            errors[file.name] = f"{file.name}: no se pudo leer ({exc.strerror or exc})"
    ordered = dict(sorted(grades.items(), key=lambda item: (item[0] != NORMAL, item[0])))
    return FilterSet(ordered, errors)


def _normalized(grade: Grade) -> dict[str, Any]:
    data = dataclasses.asdict(grade)
    del data["description"]
    return data


def fingerprint(grade: Grade) -> str:
    """Hash of the normalized values: comments and the description do not matter."""
    text = json.dumps(_normalized(grade), sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def is_identity(grade: Grade) -> bool:
    """True when the grade changes nothing (only name and description set)."""
    return _normalized(grade) == _normalized(Grade(name=grade.name))
