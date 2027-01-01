import pytest

from enhancer.options import Options, OptionsError


def test_defaults():
    o = Options()
    assert (o.mode, o.preset, o.stabilize) == ("clean", "medium", None)
    assert (o.scale, o.model, o.mix) == (2, "rapido", 50)
    assert o.input_percent == 60
    assert (o.fps, o.crf, o.dry_run) == (None, 18, False)


@pytest.mark.parametrize("kwargs, flag", [
    ({"crf": 60}, "--crf"), ({"crf": -1}, "--crf"), ({"scale": 5}, "--scale"),
    ({"fps": 0}, "--fps"), ({"mode": "x"}, "--mode"), ({"preset": "x"}, "--preset"),
    ({"model": "x"}, "--model"),
])
def test_invalid_values_raise_spanish_error(kwargs, flag):
    with pytest.raises(OptionsError, match=flag):
        Options(**kwargs)


def test_options_are_immutable():
    with pytest.raises(AttributeError):
        Options().crf = 20  # type: ignore[misc]


def test_fingerprint_ignores_dry_run():
    assert Options().fingerprint() == Options(dry_run=True).fingerprint()


def test_fingerprint_changes_with_crf_and_fps():
    base = Options().fingerprint()
    assert Options(crf=22).fingerprint() != base
    assert Options(fps=60).fingerprint() != base


def test_fingerprint_ignores_options_of_the_other_mode():
    assert Options(scale=4, model="quality").fingerprint() == Options().fingerprint()
    assert Options(mode="ai", preset="strong").fingerprint() == \
        Options(mode="ai").fingerprint()
    assert Options(mode="ai", scale=4).fingerprint() != Options(mode="ai").fingerprint()


def test_fingerprint_ignores_log():
    assert Options().fingerprint() == Options(log=True).fingerprint()
    assert Options(mode="ai").fingerprint() == Options(mode="ai", log=True).fingerprint()


def _grade(**basico):
    from enhance_shared.grading import Grade
    from enhance_shared.grading.schema import Basic
    return Grade(name="x", basico=Basic(**basico))


def test_normal_filter_is_no_filter():
    from enhance_shared.grading import Grade
    normal = Options(filter_name="normal", filter_grade=Grade(name="normal"))
    assert not normal.has_filter
    assert normal.fingerprint() == Options().fingerprint()
    assert not Options().has_filter


def test_filter_edit_changes_the_fingerprint_but_description_does_not():
    import dataclasses
    a = Options(filter_name="x", filter_grade=_grade(sombras=20))
    b = Options(filter_name="x", filter_grade=_grade(sombras=30))
    commented = Options(filter_name="x", filter_grade=dataclasses.replace(
        _grade(sombras=20), description="otro texto"))
    assert a.has_filter
    assert a.fingerprint() != Options().fingerprint()
    assert a.fingerprint() != b.fingerprint()
    assert a.fingerprint() == commented.fingerprint()


def test_stabilize_strength_validated_and_legacy_bool_migrated():
    assert Options(stabilize=True).stabilize == "normal"
    assert Options(stabilize=False).stabilize is None
    assert Options(stabilize="fuerte").stabilize == "fuerte"
    with pytest.raises(OptionsError, match="suave, normal, fuerte, tripode"):
        Options(stabilize="enorme")


def test_fingerprint_includes_stabilization_strength_in_every_mode():
    for mode in ("clean", "ai"):
        base = Options(mode=mode).fingerprint()
        normal = Options(mode=mode, stabilize="normal").fingerprint()
        assert normal != base
        assert Options(mode=mode, stabilize="fuerte").fingerprint() != normal
        assert Options(mode=mode, stabilize=True).fingerprint() == normal
    assert Options().fingerprint() == Options(stabilize=False).fingerprint()


def test_ia_input_validated():
    with pytest.raises(OptionsError, match="--ia-entrada"):
        Options(mode="ai", ia_input=30)


def test_ia_mix_validated():
    with pytest.raises(OptionsError, match="--ia-mezcla"):
        Options(mode="ai", ia_mix=150)


def test_fingerprint_counts_model_and_mix_only_when_they_apply():
    base = Options(mode="ai")
    assert base.fingerprint() != Options(mode="ai", model="fast").fingerprint()
    assert base.fingerprint() != Options(mode="ai", ia_mix=70).fingerprint()
    assert (Options(mode="ai", model="fast").fingerprint()
            == Options(mode="ai", model="fast", ia_mix=70).fingerprint())
    assert Options(ia_mix=70).fingerprint() == Options().fingerprint()     # clean mode


def test_zoom_cap_range_default_and_fingerprint() -> None:
    assert Options().stabilize_zoom_max == 8
    for bad in (-1, 31):
        with pytest.raises(OptionsError, match="estabilizar-zoom-max"):
            Options(stabilize_zoom_max=bad)
    on = Options(stabilize="normal")
    assert on.fingerprint() != Options(stabilize="normal", stabilize_zoom_max=30).fingerprint()
    assert Options().fingerprint() == Options(stabilize_zoom_max=30).fingerprint()


def test_sin_proteccion_changes_the_fingerprint_only_with_a_filter() -> None:
    from enhance_shared.grading import Grade
    from enhance_shared.grading.schema import Basic

    assert Options(protect=False).fingerprint() == Options().fingerprint()
    grade = Grade(name="x", basico=Basic(exposicion=1))
    on = Options(filter_name="x", filter_grade=grade)
    off = Options(filter_name="x", filter_grade=grade, protect=False)
    assert on.fingerprint() != off.fingerprint()


def test_sin_proteccion_flag() -> None:
    from rich.console import Console

    from enhancer import cli

    parser = cli.build_parser()
    for extra, expected in (([], True), (["--sin-proteccion"], False)):
        parsed = parser.parse_args(["in.mp4", "out", *extra])
        assert cli._options_from(parsed, Console()).protect is expected
