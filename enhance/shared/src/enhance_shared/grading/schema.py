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

from enhance_shared import tools

FILTERS_DIR = Path(__file__).resolve().parents[3] / "filtros"   # enhance/shared/filtros
DEFAULT_LUT_DIRS = (tools.VENDOR / "luts",)
NORMAL = "normal"
# Tonal families in display order; a filter without family goes right before "bn".
FAMILIES = ("original", "natural", "luminosa", "fria", "neutra", "intensa", "calida", "cine",
            "suave", "estilizada", "bn")

Points = tuple[tuple[float, float], ...]


def _num(default: float, lo: float, hi: float, label: str, help: str, *, unit: str = "",
         step: float = 1, approx: bool = False) -> Any:
    return field(default=float(default), metadata={
        "kind": "num", "lo": lo, "hi": hi, "label": label, "help": help, "unit": unit,
        "step": step, "approx": approx})


def _flag(label: str, help: str) -> Any:
    return field(default=False, metadata={"kind": "bool", "label": label, "help": help})


def _choice(default: str, options: tuple[str, ...], label: str, help: str,
            allow_false: bool = False, allow_empty: bool = False) -> Any:
    return field(default=default, metadata={"kind": "choice", "options": options,
                                            "allow_false": allow_false,
                                            "allow_empty": allow_empty, "label": label,
                                            "help": help})


def _curve(label: str, help: str) -> Any:
    return field(default=(), metadata={"kind": "curve", "label": label, "help": help})


def _node(cls: type, label: str = "", help: str = "", approx: bool = False) -> Any:
    return field(default_factory=cls, metadata={"kind": "node", "cls": cls, "label": label,
                                                "help": help, "approx": approx})


_TONE = "desplaza el color hacia el vecino"


@dataclass(frozen=True)
class Correction:
    balance_blancos_auto: bool = _flag(
        "Balance de blancos auto",
        "quita el tinte de las luces de interior (corrección fija, máx. ±10 %)")
    niveles_auto: bool = _flag(
        "Niveles auto", "negros y blancos limpios, mide una vez (no parpadea)")
    antiparpadeo: bool = _flag(
        "Antiparpadeo", "estabiliza el parpadeo de luces fluorescentes (solo video)")
    quitar_bloques: str = _choice(
        "no", ("suave", "fuerte"), "Quitar bloques",
        "suaviza los cuadritos de WhatsApp/Telegram", allow_false=True)
    tinte_sombras: float = _num(0, -100, 100, "Tinte de sombras",
                                "frío (-) o cálido (+) solo en las sombras")
    tinte_luces: float = _num(0, -100, 100, "Tinte de luces",
                              "frío (-) o cálido (+) solo en las luces")


@dataclass(frozen=True)
class Basic:
    exposicion: float = _num(0, -3, 3, "Exposición", "luz global: + más claro, - más oscuro",
                             unit="EV", step=0.05)
    contraste: float = _num(0, -100, 100, "Contraste", "+ separa claros y oscuros, - aplana")
    iluminaciones: float = _num(0, -100, 100, "Iluminaciones",
                                "- recupera zonas quemadas, + las aviva")
    sombras: float = _num(0, -100, 100, "Sombras", "+ abre las zonas oscuras, - las cierra")
    blancos: float = _num(0, -100, 100, "Blancos", "+ blancos más brillantes, - más suaves")
    negros: float = _num(0, -100, 100, "Negros",
                         "+ levanta el negro (mate), - negros más profundos")
    temperatura: float = _num(0, -100, 100, "Temperatura",
                              "- más frío (azul), + más cálido (amarillo)")
    matiz: float = _num(0, -100, 100, "Matiz", "- verdoso, + magenta/morado")
    textura: float = _num(0, -100, 100, "Textura",
                          "detalle fino (poros, tela): + realza, - suaviza", approx=True)
    claridad: float = _num(0, -100, 100, "Claridad",
                           'contraste de medios tonos: + más "cuerpo", - más suave')
    neblina: float = _num(0, -100, 100, "Neblina", "+ quita la bruma, - agrega bruma",
                          approx=True)
    intensidad: float = _num(0, -100, 100, "Intensidad",
                             "satura solo los colores apagados (protege la piel)")
    saturacion: float = _num(0, -100, 100, "Saturación",
                             "satura todo por igual (-100 = blanco y negro)")


@dataclass(frozen=True)
class Curve:
    maestra: Points = _curve("Maestra", "luminosidad de toda la imagen")
    rojo: Points = _curve("Rojo", "solo el canal rojo")
    verde: Points = _curve("Verde", "solo el canal verde")
    azul: Points = _curve("Azul", "solo el canal azul")


@dataclass(frozen=True)
class ColorAdjust:
    tono: float = _num(0, -100, 100, "Tono", _TONE)
    saturacion: float = _num(0, -100, 100, "Saturación", "más o menos intenso")
    luminancia: float = _num(0, -100, 100, "Luminancia", "más claro (+) u oscuro (-)")


@dataclass(frozen=True)
class ColorMix:
    rojo: ColorAdjust = _node(
        ColorAdjust, "Rojos",
        "rojos (piel y labios: sin subir la saturación más de +10 ni bajar la luminancia)")
    naranja: ColorAdjust = _node(
        ColorAdjust, "Naranjas", "naranjas, ESTA ES LA PIEL [aproximado: rojo+amarillo al 50 %]",
        approx=True)
    amarillo: ColorAdjust = _node(ColorAdjust, "Amarillos", "amarillos")
    verde: ColorAdjust = _node(ColorAdjust, "Verdes", "verdes (follaje)")
    aguamarina: ColorAdjust = _node(ColorAdjust, "Aguamarinas", "aguamarinas (cian)")
    azul: ColorAdjust = _node(ColorAdjust, "Azules", "azules (cielo)")
    morado: ColorAdjust = _node(
        ColorAdjust, "Morados", "morados [aproximado: azul+magenta al 50 %]", approx=True)
    magenta: ColorAdjust = _node(ColorAdjust, "Magentas", "magentas")


@dataclass(frozen=True)
class Zone:
    tono: float = _num(0, 0, 360, "Tono", "color del tinte en grados", unit="°")
    saturacion: float = _num(0, 0, 100, "Saturación", "fuerza del tinte (0 = sin tinte)")


@dataclass(frozen=True)
class ColorGrade:
    sombras: Zone = _node(Zone, "Sombras", "zonas oscuras")
    medios: Zone = _node(Zone, "Medios", "tonos medios (incluye la piel: poco)")
    luces: Zone = _node(Zone, "Luces", "zonas claras")


@dataclass(frozen=True)
class Lut:
    archivo: str = field(default="", metadata={
        "kind": "text", "label": "Archivo", "widget": "lut",
        "help": "ruta absoluta, relativa a filtros/ o a vendor/luts/ "
                "(ej. rawtherapee/...); vacío = sin LUT"})
    intensidad: float = _num(100, 0, 100, "Intensidad",
                             "mezcla con el original (50 = a medio camino)")
    path: Path | None = field(default=None, metadata={"kind": "internal"})  # resolved file


@dataclass(frozen=True)
class NoiseReduction:
    luminancia: float = _num(0, 0, 100, "Luminancia", "limpia el grano de brillo")
    color: float = _num(0, 0, 100, "Color", "limpia las manchas de color")
    calidad: str = _choice(
        "rapida", ("rapida", "alta"), "Calidad",
        "rapida = hqdn3d en CPU; alta = nlmeans (GPU Vulkan si hay; el motor rápido lo hace "
        "en CPU para no pelear con la IA)")


@dataclass(frozen=True)
class Sharpen:
    cantidad: float = _num(0, 0, 150, "Cantidad",
                           "nitidez adaptativa que evita halos (150 = máximo)")


@dataclass(frozen=True)
class Detail:
    reduccion_ruido: NoiseReduction = _node(NoiseReduction, "Reducción de ruido")
    enfoque: Sharpen = _node(Sharpen, "Enfoque")
    quitar_bandas: float = _num(0, 0, 100, "Quitar bandas",
                                "suaviza escalones de color en cielos y paredes lisas")


@dataclass(frozen=True)
class Effects:
    vineta: float = _num(0, -100, 0, "Viñeta",
                         "oscurece las esquinas (solo se admite oscurecer)")
    granulado: float = _num(0, 0, 100, "Granulado", "grano de película solo en la luminancia")
    blanco_negro: bool = _flag(
        "Blanco y negro",
        "convierte a blanco y negro (al final; el color previo sirve para el tono gris)")


@dataclass(frozen=True)
class Grade:
    name: str
    description: str = ""
    # Organization only (order of the lists): they never change the image nor the fingerprint.
    familia: str = _choice(
        "", FAMILIES, "Familia",
        "agrupa filtros parecidos para compararlos (vacío = sin familia, va antes de bn)",
        allow_empty=True)
    orden: float = _num(50, 0, 99, "Orden",
                        "posición dentro de la familia, de más suave (0) a más fuerte (99)")
    correccion: Correction = _node(Correction)
    basico: Basic = _node(Basic)
    curva: Curve = _node(Curve)
    mezcla_colores: ColorMix = _node(ColorMix)
    gradacion_color: ColorGrade = _node(ColorGrade)
    lut: Lut = _node(Lut)
    detalle: Detail = _node(Detail)
    efectos: Effects = _node(Effects)


# Section titles and the extra comment lines under each title (used by the YAML writer and the
# editor); the order of the sections is the order of the `Grade` fields.
SECTIONS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "correccion": (
        "Corrección",
        "arreglos técnicos antes de dar estilo (se miden una vez por archivo)", ()),
    "basico": ("Básico", "panel Básico de Lightroom, de -100 a 100 (exposición en EV)", ()),
    "curva": (
        "Curva",
        'curva de tonos por puntos "entrada/salida" entre 0 y 1, separados por espacios',
        ('Ejemplo: "0/0.03 0.25/0.22 0.75/0.78 1/0.97" = curva fílmica suave. '
         "Vacío = sin curva.",)),
    "mezcla_colores": (
        "Mezcla de colores", "HSL por color (tono, saturacion, luminancia: -100..100)",
        ("Regla de piel: en naranja y rojo, saturacion ≤ +10 y luminancia ≥ 0.",)),
    "gradacion_color": (
        "Gradación de color",
        "tiñe sombras, medios y luces (tono 0-360°: 0 rojo, 40 naranja, 120 verde, "
        "215 azul, 255 azul-morado, 300 magenta)",
        ("Regla de piel: saturacion de las sombras ≤ 20.",)),
    "lut": ("LUT", "tabla de color profesional (.cube o HaldCLUT .png)", ()),
    "detalle": ("Detalle", "ruido, enfoque y bandas", ()),
    "efectos": ("Efectos", "acabado final", ()),
}


@dataclass(frozen=True)
class FilterSet:
    filters: dict[str, Grade]     # ordered by family, see `sort_key`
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
        if value in (None, "") and meta.get("allow_empty"):
            return "", None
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
    ordered = dict(sorted(grades.items(), key=lambda item: sort_key(item[1])))
    return FilterSet(ordered, errors)


def sort_key(grade: Grade) -> tuple[bool, float, float, str]:
    """normal first; then family order (no family just before bn), `orden`, then name."""
    rank = FAMILIES.index(grade.familia) if grade.familia in FAMILIES else len(FAMILIES) - 1.5
    return (grade.name != NORMAL, rank, grade.orden, grade.name)


def _normalized(grade: Grade) -> dict[str, Any]:
    data = dataclasses.asdict(grade)
    for key in ("description", "familia", "orden"):  # organization only, not the image
        del data[key]
    return data


def fingerprint(grade: Grade) -> str:
    """Hash of the normalized values: comments and the description do not matter."""
    text = json.dumps(_normalized(grade), sort_keys=True, default=str)
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def is_identity(grade: Grade) -> bool:
    """True when the grade changes nothing (only name and description set)."""
    return _normalized(grade) == _normalized(Grade(name=grade.name))


# ------------------------------------------------------------ editor metadata

def range_text(meta: Any) -> str:
    """Human range of a field as written in the YAML comments: '-3..3 EV', 'true/false', ..."""
    kind = meta["kind"]
    if kind == "num":
        unit = f" {meta['unit']}" if meta.get("unit") and meta["unit"] != "°" else ""
        return f"{_fmt(meta['lo'])}..{_fmt(meta['hi'])}{unit}"
    if kind == "bool":
        return "true/false"
    if kind == "choice":
        options = [*(["false"] if meta["allow_false"] else []),
                   *(f'"{option}"' for option in meta["options"])]
        return " | ".join(options)
    return ""


def _describe_field(spec: dataclasses.Field) -> dict[str, Any]:
    meta = spec.metadata
    kind = meta["kind"]
    info: dict[str, Any] = {"key": spec.name, "kind": kind, "label": meta.get("label", spec.name),
                            "help": meta.get("help", ""), "approx": bool(meta.get("approx")),
                            "range": range_text(meta) if kind != "node" else ""}
    if kind == "node":
        info["fields"] = _describe_fields(meta["cls"])
        return info
    default = spec.default if spec.default is not dataclasses.MISSING else None
    if kind == "curve":
        default = ""
    elif kind == "choice" and meta["allow_false"]:
        default = "no"
    info["default"] = default
    if kind == "num":
        info.update(lo=meta["lo"], hi=meta["hi"], step=meta["step"], unit=meta["unit"])
    elif kind == "choice":
        info["options"] = (["no"] if meta["allow_false"] else []) + list(meta["options"])
    if meta.get("widget"):
        info["widget"] = meta["widget"]
    return info


def _describe_fields(cls: type) -> list[dict[str, Any]]:
    return [_describe_field(spec) for spec in dataclasses.fields(cls)
            if spec.metadata.get("kind") != "internal"]


def schema_description() -> dict[str, Any]:
    """JSON-serializable description of every section and field (the editor's single source)."""
    sections = []
    for spec in dataclasses.fields(Grade):
        if spec.metadata.get("kind") != "node":
            continue
        title, intro, notes = SECTIONS[spec.name]
        sections.append({"key": spec.name, "title": title, "intro": intro, "notes": list(notes),
                         "fields": _describe_fields(spec.metadata["cls"])})
    meta = [_describe_field(spec) for spec in dataclasses.fields(Grade)
            if spec.name in ("familia", "orden")]
    return {"sections": sections, "meta": meta}
