import sys
import types

import pytest

from enhancer import stages
from enhancer.options import Options


def fake_modules(monkeypatch, *names):
    """Pretend enhancer.stages.<name> exist, each with a `<Name>Stage` class."""
    for name in names:
        cls = type(f"{name.capitalize()}Stage", (), {"name": name})
        module = types.ModuleType(f"enhancer.stages.{name}")
        setattr(module, cls.__name__, cls)
        monkeypatch.setitem(sys.modules, f"enhancer.stages.{name}", module)


@pytest.mark.parametrize("options, expected", [
    (Options(), ["clean"]),
    (Options(fps=60), ["clean", "interpolate"]),
    (Options(mode="ai"), ["upscale"]),
    (Options(mode="ai", fps=60), ["upscale", "interpolate"]),
])
def test_chain_order(monkeypatch, options, expected):
    fake_modules(monkeypatch, "clean", "upscale", "interpolate")
    assert [s.name for s in stages.build_chain(options)] == expected


def test_filter_goes_between_clean_or_upscale_and_interpolate(monkeypatch):
    from enhance_shared.grading import Grade
    from enhance_shared.grading.schema import Basic
    fake_modules(monkeypatch, "clean", "upscale", "filter", "interpolate")
    grade = Grade(name="x", basico=Basic(sombras=20))
    for mode, first in (("clean", "clean"), ("ai", "upscale")):
        options = Options(mode=mode, fps=60, filter_name="x", filter_grade=grade)
        assert [s.name for s in stages.build_chain(options)] == [first, "filter", "interpolate"]
    normal = Options(filter_name="normal", filter_grade=Grade(name="normal"))
    assert [s.name for s in stages.build_chain(normal)] == ["clean"]


def test_missing_stage_raises_clear_spanish_error(monkeypatch):
    monkeypatch.setitem(sys.modules, "enhancer.stages.clean", None)  # import -> ModuleNotFoundError
    with pytest.raises(NotImplementedError, match="'clean' aún no está implementada"):
        stages.build_chain(Options())


def test_internal_import_error_of_a_stage_is_not_masked(monkeypatch, tmp_path):
    (tmp_path / "clean.py").write_text("import dependencia_inexistente_xyz\n")
    monkeypatch.setattr(stages, "__path__", [str(tmp_path)])
    monkeypatch.delitem(sys.modules, "enhancer.stages.clean", raising=False)
    with pytest.raises(ModuleNotFoundError, match="dependencia_inexistente_xyz"):
        stages.build_chain(Options())
