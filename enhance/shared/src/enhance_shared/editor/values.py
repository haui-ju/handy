"""Editor values (plain JSON-able dicts) <-> validated `Grade`, through the real YAML loader."""
from __future__ import annotations

import dataclasses
import json
import tempfile
from pathlib import Path
from typing import Any

from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, Grade, load_filters
from enhance_shared.grading.schema import SECTIONS


class ValuesError(ValueError):
    """The values are not a valid filter (Spanish message)."""


def _denormalize(cls: type, data: Any) -> Any:
    """Turn the editor's 'no' of an off/choice field back into YAML's `false`."""
    if not isinstance(data, dict):
        return data
    out = dict(data)
    for spec in dataclasses.fields(cls):
        meta = spec.metadata
        if spec.name not in out:
            continue
        if meta.get("kind") == "node":
            out[spec.name] = _denormalize(meta["cls"], out[spec.name])
        elif meta.get("kind") == "choice" and meta.get("allow_false") and out[spec.name] == "no":
            out[spec.name] = False
    return out


def to_grade(name: str, description: str, values: dict[str, Any], familia: Any = "",
             orden: Any = 50) -> Grade:
    """Validate `values` with the same loader as the CLI and return the `Grade`."""
    if not isinstance(values, dict):
        raise ValuesError("los valores del filtro deben ser un bloque con secciones.")
    data = _denormalize(Grade, {key: val for key, val in values.items() if key in SECTIONS})
    extra = sorted(set(values) - set(SECTIONS))
    if extra:
        raise ValuesError(f"sección desconocida: {', '.join(extra)}.")
    document = {"nombre": name, "descripcion": description, "familia": familia, "orden": orden,
                **data}
    with tempfile.TemporaryDirectory(prefix="enhance-editor-") as tmp:
        (Path(tmp) / f"{name}.yaml").write_text(json.dumps(document), encoding="utf-8")
        loaded = load_filters(Path(tmp), (FILTERS_DIR, *DEFAULT_LUT_DIRS))
    if loaded.errors:
        message = next(iter(loaded.errors.values()))
        raise ValuesError(message.split(": ", 1)[-1])
    return loaded.filters[name]


def apply_set(base: Any, changes: Any) -> dict[str, Any]:
    """Copy of the `base` values with `{"seccion.campo": valor}` applied (a variant of them)."""
    if not isinstance(base, dict):
        raise ValuesError("los valores del filtro deben ser un bloque con secciones.")
    if changes is None:
        changes = {}
    if not isinstance(changes, dict):
        raise ValuesError("'set' debe ser un objeto con rutas 'seccion.campo'.")
    out = json.loads(json.dumps(base))
    for path, value in changes.items():
        keys = str(path).split(".")
        if len(keys) < 2 or not all(keys):
            raise ValuesError(f"la ruta '{path}' debe ser 'seccion.campo'.")
        node = out
        for key in keys[:-1]:
            if not isinstance(node.setdefault(key, {}), dict):
                raise ValuesError(f"la ruta '{path}' no es válida.")
            node = node[key]
        node[keys[-1]] = value
    return out
