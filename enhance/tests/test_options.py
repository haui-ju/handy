import pytest

from enhancer.options import Options, OptionsError


def test_defaults():
    o = Options()
    assert (o.mode, o.preset, o.stabilize) == ("clean", "medium", False)
    assert (o.scale, o.model) == (2, "fast")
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
    assert Options(mode="ai", preset="strong", stabilize=True).fingerprint() == \
        Options(mode="ai").fingerprint()
    assert Options(mode="ai", scale=4).fingerprint() != Options(mode="ai").fingerprint()


def test_fingerprint_ignores_log():
    assert Options().fingerprint() == Options(log=True).fingerprint()
    assert Options(mode="ai").fingerprint() == Options(mode="ai", log=True).fingerprint()
