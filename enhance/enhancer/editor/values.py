"""Editor values (plain JSON-able dicts) <-> validated `Grade`, through the real YAML loader."""
from __future__ import annotations

import dataclasses
import json
import tempfile
from pathlib import Path
from typing import Any

from enhancer.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, Grade, load_filters
from enhancer.grading.schema import SECTIONS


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
