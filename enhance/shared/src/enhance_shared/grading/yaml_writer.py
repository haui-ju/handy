"""Write a `Grade` as a commented YAML filter, generated from the schema metadata.

The comment of every field (range and effect) comes from the same metadata the validation and the
editor use, so the template files, the editor and the README cannot drift apart.
"""
from __future__ import annotations

import dataclasses
import json
import unicodedata
from typing import Any

from enhance_shared.grading.schema import SECTIONS, Grade, Points, range_text

COMMENT_COLUMN = 34
RULE = "# " + "=" * 74
HEADER = (
    "#  Filtro: {name}",
    "#  Plantilla comentada: cada campo muestra su rango y lo que hace.",
    "#  Todo es opcional: borra una línea (o déjala en 0 / false) y no cambia nada.",
    "#  Los controles y escalas son los de Lightroom (en español), de -100 a 100.",
    "#  Guía completa: filtros/README.md   ·   [aproximado] = ffmpeg lo imita sin ser exacto",
)


def _number(value: float) -> str:
    text = f"{round(value, 4):f}".rstrip("0").rstrip(".")
    return "0" if text in ("", "-0") else text


def _quoted(text: str) -> str:
    return json.dumps(text, ensure_ascii=False)


def _points(points: Points) -> str:
    return _quoted(" ".join(f"{_number(x)}/{_number(y)}" for x, y in points))


def _scalar(meta: Any, value: Any) -> str:
    kind = meta["kind"]
    if kind == "num":
        return _number(value)
    if kind == "bool":
        return "true" if value else "false"
    if kind == "choice":
        return "false" if value == "no" else _quoted(value)
    if kind == "curve":
        return _points(value)
    return _quoted(value)


def _comment(meta: Any) -> str:
    approx = "[aproximado] " if meta.get("approx") else ""
    rng = range_text(meta)
    if not rng:
        return f"# {approx}{meta['help']}"
    sep = ": " if meta["kind"] in ("bool", "choice") else "  "
    return f"# {rng}{sep}{approx}{meta.get('help', '')}"


def _line(code: str, comment: str, column: int = COMMENT_COLUMN) -> str:
    return f"{code.ljust(column - 2)}  {comment}" if comment else code


def _fields(node: Any, depth: int) -> list[str]:
    lines: list[str] = []
    indent = "  " * depth
    for spec in dataclasses.fields(node):
        kind = spec.metadata.get("kind")
        if kind == "internal":
            continue
        value = getattr(node, spec.name)
        if kind == "node":
            help_text = spec.metadata.get("help", "")
            head = f"{indent}{spec.name}:" + (f"  # {help_text}" if help_text else "")
            lines += [head, *_fields(value, depth + 1)]
        else:
            code = f"{indent}{spec.name}: {_scalar(spec.metadata, value)}"
            lines.append(_line(code, _comment(spec.metadata)))
    return lines


def _ascii_upper(text: str) -> str:
    return unicodedata.normalize("NFD", text).encode("ascii", "ignore").decode().upper()


def _organization(grade: Grade) -> list[str]:
    """`familia` and `orden` lines, commented like every other field."""
    fields = {spec.name: spec for spec in dataclasses.fields(Grade)}
    familia, orden = fields["familia"].metadata, fields["orden"].metadata
    options = " | ".join(familia["options"])
    return [
        _line(f"familia: {_quoted(grade.familia)}", f"# {options} · {familia['help']}", 39),
        _line(f"orden: {_number(grade.orden)}", _comment(orden), 39)]


def dump(grade: Grade) -> str:
    """Complete commented YAML of `grade`: header, name, description, 8 numbered sections."""
    lines = [RULE, *(line.format(name=grade.name) for line in HEADER), RULE,
             _line(f"nombre: {grade.name}", "# debe coincidir con el nombre del archivo", 39),
             f"descripcion: {_quoted(grade.description)}",
             *_organization(grade)]
    for spec in dataclasses.fields(Grade):
        if spec.name not in SECTIONS:
            continue
        _, intro, notes = SECTIONS[spec.name]
        index = list(SECTIONS).index(spec.name) + 1
        lines += ["", f"# {index}. {_ascii_upper(spec.name)}: {intro}",
                  *(f"#    {note}" for note in notes), f"{spec.name}:",
                  *_fields(getattr(grade, spec.name), 1)]
    return "\n".join(lines) + "\n"


def to_values(grade: Grade) -> dict[str, Any]:
    """The editable values of a grade as plain JSON-able data (the shape the editor works with)."""
    data: dict[str, Any] = {}
    for spec in dataclasses.fields(Grade):
        if spec.name in SECTIONS:
            data[spec.name] = _node_values(getattr(grade, spec.name))
    return data


def _node_values(node: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for spec in dataclasses.fields(node):
        kind = spec.metadata.get("kind")
        value = getattr(node, spec.name)
        if kind == "internal":
            continue
        if kind == "node":
            out[spec.name] = _node_values(value)
        elif kind == "curve":
            out[spec.name] = " ".join(f"{_number(x)}/{_number(y)}" for x, y in value)
        else:
            out[spec.name] = value
    return out
