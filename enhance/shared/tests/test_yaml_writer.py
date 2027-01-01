"""Schema metadata and the commented YAML writer."""
from __future__ import annotations

from pathlib import Path

from enhance_shared.grading import (
    DEFAULT_LUT_DIRS,
    FILTERS_DIR,
    Grade,
    fingerprint,
    load_filters,
)
from enhance_shared.grading.schema import SECTIONS, schema_description
from enhance_shared.grading.yaml_writer import dump, to_values


def _walk(fields: list[dict]):
    for info in fields:
        yield info
        yield from _walk(info.get("fields", []))


def test_every_field_has_label_and_help() -> None:
    description = schema_description()
    assert [s["key"] for s in description["sections"]] == list(SECTIONS)
    for section in description["sections"]:
        for info in _walk(section["fields"]):
            assert info["label"] and info["label"] != info["key"], info
            if info["kind"] != "node":
                assert info["help"], info
    import json
    json.dumps(description)


def test_description_has_ranges_and_options() -> None:
    sections = {s["key"]: s for s in schema_description()["sections"]}
    claridad = next(f for f in sections["basico"]["fields"] if f["key"] == "claridad")
    assert (claridad["lo"], claridad["hi"], claridad["range"]) == (-100, 100, "-100..100")
    blocks = next(f for f in sections["correccion"]["fields"] if f["key"] == "quitar_bloques")
    assert blocks["options"] == ["no", "suave", "fuerte"] and blocks["default"] == "no"


def test_roundtrip_of_every_included_filter(tmp_path: Path) -> None:
    filters = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS)
    assert filters.filters
    for name, grade in filters.filters.items():
        (tmp_path / f"{name}.yaml").write_text(dump(grade), encoding="utf-8")
    again = load_filters(tmp_path, (FILTERS_DIR, *DEFAULT_LUT_DIRS))
    assert not again.errors
    for name, grade in filters.filters.items():
        assert fingerprint(again.filters[name]) == fingerprint(grade)
        assert again.filters[name].description == grade.description


def test_dump_is_commented_and_numbered() -> None:
    text = dump(Grade(name="mio", description="hola"))
    assert "# 1. CORRECCION" in text and "# 8. EFECTOS" in text
    assert "exposicion: 0" in text and "-3..3 EV" in text
    assert '[aproximado] detalle fino' in text
    assert "quitar_bloques: false" in text


def test_to_values_is_plain_data() -> None:
    values = to_values(Grade(name="mio"))
    assert values["correccion"]["quitar_bloques"] == "no"
    assert values["curva"]["maestra"] == ""
    assert "path" not in values["lut"]


def test_family_and_order_are_written_with_comments() -> None:
    text = dump(Grade(name="mio", familia="fria", orden=20))
    assert 'familia: "fria"' in text and "original | natural | luminosa" in text
    assert "orden: 20" in text and "0..99" in text
    assert to_values(Grade(name="mio")).keys() >= {"basico"}
