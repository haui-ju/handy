"""Filter recommendation from synthetic frames, one case per rule."""
from __future__ import annotations

import numpy as np
import pytest

from enhance_shared import tools
from enhance_shared.grading import DEFAULT_LUT_DIRS, FILTERS_DIR, load_filters, recommend
from tests.conftest import needs_ffmpeg

FILTERS = load_filters(FILTERS_DIR, DEFAULT_LUT_DIRS).filters


def pixels(dark, light):
    """Half of the pixels in each of two colours: mean, contrast and tint are exact."""
    return np.array([dark, light] * 500, dtype=float)


def suggest(colour, grays=()):
    return recommend.recommend(recommend.measure_pixels(colour, list(grays)), FILTERS)


@pytest.mark.parametrize("colour, reason, first", [
    (pixels((.08, .08, .08), (.3, .28, .27)), "video oscuro y apagado", "luminoso"),
    (pixels((.05, .01, .15), (.4, .05, .5)), "escena nocturna con luces de colores",
     "neon-noche"),
    (pixels((.14, .09, .09), (.34, .21, .21)), "video oscuro", "luminoso"),
    (pixels((.3, .2, .1), (.9, .75, .55)), "tinte cálido de luz interior", "invierno"),
    (pixels((.1, .2, .3), (.55, .75, .9)), "tinte frío azulado", "hora-dorada"),
    (pixels((.45, .45, .45), (.98, .98, .98)), "imagen muy clara", "sobrio"),
    (pixels((.4, .3, .35), (.65, .5, .62)), "imagen plana, poco contraste", "comercial"),
    (pixels((.1, .1, .1), (.85, .82, .83)), "colores apagados", "vivido"),
    (pixels((.1, .15, .13), (.85, .6, .75)), "buen color: realce suave", "natural"),
])
def test_rules(colour, reason, first):
    result = suggest(colour)
    assert len(result) == 3 and "normal" not in result
    assert next(iter(result.items())) == (first, reason)


def test_noise_is_detected_and_edges_are_not():
    edges = np.full((256, 256), .2)
    edges[:, 100:] = .8
    noisy = np.clip(edges + np.random.default_rng(1).normal(0, .03, edges.shape), 0, 1)
    colour = pixels((.1, .15, .13), (.85, .6, .75))
    assert "imagen con ruido: limpia el grano" not in suggest(colour, [edges]).values()
    assert suggest(colour, [noisy])["invierno"] == "imagen con ruido: limpia el grano"


def test_two_problems_get_different_suggestions():
    result = suggest(pixels((.4, .3, .2), (.6, .5, .4)))  # warm and flat
    assert list(result)[:2] == ["invierno", "comercial"]


def test_only_loaded_filters_are_returned():
    metrics = recommend.measure_pixels(pixels((.08, .08, .08), (.3, .28, .27)), [])
    assert list(recommend.recommend(metrics, ["normal", "natural"])) == ["natural"]
    assert recommend.recommend(metrics, ["normal"]) == {}


@needs_ffmpeg
def test_analyze_reads_images(tmp_path):
    frames = []
    for name, size in (("big", "640x360"), ("small", "64x48")):
        frame = tmp_path / f"{name}.png"
        tools.run([tools.find("ffmpeg"), "-v", "error", "-f", "lavfi", "-i",
                   f"color=c=0x202020:s={size}", "-frames:v", "1", frame],
                  cancel=__import__("threading").Event())
        frames.append(frame)
    metrics = recommend.analyze(frames)
    assert metrics.mean < .2 and metrics.saturation < .05 and metrics.noise < recommend.NOISY
