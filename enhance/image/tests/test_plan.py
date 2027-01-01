import pytest

from imager import models, plan


def test_small_photo_uses_both_networks_x4():
    p = plan.make(720, 1280)
    assert (p.factor, p.out_width, p.out_height, p.reduce) == (4, 2880, 5120, 1)
    assert p.networks == (models.X4PLUS, models.PLKSR) and not p.note


def test_medium_photo_is_still_small():
    assert plan.make(1500, 1500).factor == 4          # 2.25 MP


def test_above_2_5_mp_only_x4plus_at_x2():
    p = plan.make(2000, 1500)
    assert (p.factor, p.out_width, p.out_height, p.reduce) == (2, 4000, 3000, 2)
    assert p.networks == (models.X4PLUS,) and p.note


def test_large_photo_is_capped():
    p = plan.make(6000, 4000)
    assert (p.out_width, p.out_height) == (7680, 5120)
    assert p.capped and p.networks == (models.X4PLUS,) and p.reduce == 2
    assert "tope" in p.note


def test_beyond_the_cap_no_ai():
    p = plan.make(9000, 3000)
    assert p.networks == () and p.out_width == 7680 and p.out_height == 2560
    assert "sin ampliación" in p.note


def test_small_panorama_over_the_cap():
    p = plan.make(4000, 600)                         # 2.4 MP: both networks, factor 1.92
    assert p.networks == (models.X4PLUS, models.PLKSR)
    assert (p.out_width, p.out_height, p.reduce) == (7680, 1152, 2)


@pytest.mark.parametrize("size", [(720, 1280), (1280, 720), (800, 800), (1280, 591)])
def test_orientations_keep_exact_aspect(size):
    p = plan.make(*size)
    assert p.out_width * size[1] == p.out_height * size[0]
