import numpy as np
import pytest

from enhance_shared.debug import NullDebug
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters
from enhance_shared.testing import needs_ffmpeg
from imager import look
from tests.conftest import gradient

FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters


def test_chain_is_moved_to_rgb():
    chain = "format=gbrp16le,eq=saturation=1.1,format=yuv420p10le,noise=c0s=4:c0f=t+u"
    out = look.rgb_chain(chain)
    assert "yuv420" not in out
    assert out.endswith("format=gbrp16le,format=yuv444p,noise=c0s=4:c0f=t+u")


@pytest.mark.parametrize("name", sorted(FILTERS))
def test_no_shipped_filter_goes_through_420(name):
    chain, _ = look.chain_for(FILTERS[name], gradient(64, 48), protect=False, debug=NullDebug())
    assert "yuv420" not in chain


@needs_ffmpeg
@pytest.mark.parametrize("name", ["invierno", "cine", "bn-clasico"])
def test_filter_runs_on_a_photo(name):
    rgb = gradient(96, 64)
    chain, _ = look.chain_for(FILTERS[name], rgb, protect=True, debug=NullDebug())
    out = look.apply(rgb, chain)
    assert out.shape == rgb.shape and not np.allclose(out, rgb)


@needs_ffmpeg
def test_normal_filter_changes_nothing():
    rgb = gradient(32, 32)
    chain, warning = look.chain_for(FILTERS["normal"], rgb, protect=True, debug=NullDebug())
    assert chain == "" and warning == "" and look.apply(rgb, chain) is rgb
