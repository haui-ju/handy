import numpy as np
import pytest

from imager import tiles
from imager.resample import area_downscale, block_mean
from tests.conftest import gradient


def nearest(k):
    return lambda t: t.repeat(k, axis=0).repeat(k, axis=1)


@pytest.mark.parametrize("width,height", [(300, 520), (520, 300), (400, 400), (64, 48),
                                          (640, 296)])
@pytest.mark.parametrize("reduce", [1, 2])
def test_constant_image_stays_constant(width, height, reduce):
    rgb = np.full((height, width, 3), 0.37, np.float32)
    out = tiles.run(rgb, nearest(4), 4, tile=256, reduce=reduce)
    assert out.shape == (height * 4 // reduce, width * 4 // reduce, 3)
    assert np.abs(out - 0.37).max() < 1e-5


def test_gradient_has_no_seams():
    rgb = gradient(600, 500)
    calls = []

    def biased(tile):                       # every tile comes out slightly different
        calls.append(1)
        return nearest(4)(tile) + 0.01 * (len(calls) % 2)

    out = tiles.run(rgb, biased, 4, tile=256)
    clean = nearest(4)(rgb)
    assert len(calls) == tiles.count(500, 600, 256) > 4
    difference = out - clean                # the bias must fade in and out, never step
    for axis in (0, 1):
        assert np.abs(np.diff(difference, axis=axis)).max() < 0.002


def test_exact_when_network_is_exact():
    rgb = gradient(300, 280)
    assert np.abs(tiles.run(rgb, nearest(4), 4, tile=256) - nearest(4)(rgb)).max() < 1e-5


def test_bad_tile_is_retried_then_fails():
    rgb = gradient(64, 48)
    answers = [np.full((1024, 1024, 3), np.nan, np.float32)]
    notes = []

    def flaky(tile):
        return answers.pop() if answers else nearest(4)(tile)

    assert np.isfinite(tiles.run(rgb, flaky, 4, tile=256, on_retry=notes.append)).all()
    assert len(notes) == 1
    with pytest.raises(tiles.BadTile):
        tiles.run(rgb, lambda t: np.ones((1024, 1024, 3), np.float32), 4, tile=256)


def test_area_downscale_preserves_constants_and_mean():
    rgb = gradient(101, 67)
    out = area_downscale(rgb, 40, 30)
    assert out.shape == (30, 40, 3)
    assert abs(out.mean() - rgb.mean()) < 1e-4
    assert np.abs(area_downscale(np.full((9, 9, 3), 0.5, np.float32), 4, 7) - 0.5).max() < 1e-6


def test_area_downscale_by_two_is_the_block_mean():
    rgb = gradient(40, 20)
    assert np.allclose(area_downscale(rgb, 20, 10), block_mean(rgb, 2), atol=1e-6)
