"""Filters are ordered by tonal family (normal first, bn last, no family just before bn)."""
from __future__ import annotations

from pathlib import Path

from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, fingerprint, load_filters
from enhance_shared.grading.schema import Grade
from tests.shipped import SHIPPED


def test_included_filters_order() -> None:
    result = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS)
    names = list(result.filters)
    assert [n for n in names if n in SHIPPED] == [n for n in SHIPPED if n in result.filters]
    assert names[0] == "normal"
    bn = [n for n in SHIPPED if n.startswith("bn-")]
    first_bn = names.index(bn[0])
    assert all(names.index(n) < first_bn for n in names if n not in SHIPPED
               and result.filters[n].familia != "bn")


def test_order_rules(tmp_path: Path) -> None:
    files = {"zeta": "familia: fria\norden: 5", "alfa": "familia: fria\norden: 5",
             "mio": "basico: {}", "negro": "familia: bn", "normal": "familia: cine",
             "calido": "familia: calida"}
    for name, text in files.items():
        (tmp_path / f"{name}.yaml").write_text(text + "\n", encoding="utf-8")
    result = load_filters(tmp_path)
    assert not result.errors
    assert list(result.filters) == ["normal", "alfa", "zeta", "calido", "mio", "negro"]


def test_invalid_family_and_order(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("familia: rara\n", encoding="utf-8")
    (tmp_path / "b.yaml").write_text("orden: 100\n", encoding="utf-8")
    errors = load_filters(tmp_path).errors
    assert "familia" in errors["a.yaml"] and "orden" in errors["b.yaml"]


def test_family_and_order_do_not_change_the_fingerprint() -> None:
    assert fingerprint(Grade(name="x")) == fingerprint(Grade(name="x", familia="cine", orden=3))
