import numpy as np
import pytest
from PIL import Image

from enhance_shared.testing import needs_ffmpeg
from imager import detail, detect, photo, pipeline, plan
from tests.conftest import gradient, write_photo


def test_blocky_image_is_detected_and_clean_is_not():
    rng = np.random.default_rng(1)
    clean = (gradient(128, 96) + rng.normal(0, 0.02, (96, 128, 3))).astype(np.float32)
    steps = rng.uniform(-0.08, 0.08, (12, 16, 1)).astype(np.float32)
    blocky = clean + steps.repeat(8, axis=0).repeat(8, axis=1)
    assert detect.blockiness(clean) < detect.GRID_RANGE[0]
    assert detect.blockiness(blocky) > detect.GRID_RANGE[1]
    assert detect.blockiness(blocky[3:, 5:]) > detect.GRID_RANGE[1]       # cropped grid
    assert detect.blockiness(np.full((64, 64, 3), 0.5, np.float32)) == 1.0


@pytest.mark.parametrize("orientation", [1, 2, 3, 4, 5, 6, 7, 8])
def test_exif_orientation_is_applied(tmp_path, orientation):
    exif = Image.Exif()
    exif[photo.ORIENTATION] = orientation
    path = write_photo(tmp_path / "a.png", 40, 24, exif=exif)
    loaded = photo.load(path)
    expected = photo.orient((gradient(40, 24) * 255 + 0.5).astype(np.uint8), orientation)
    assert np.array_equal(photo.to_uint(loaded.rgb, 8), expected)
    assert photo.info(path) == photo.Info(expected.shape[1], expected.shape[0], 8)
    if loaded.exif:
        again = Image.Exif()
        again.load(loaded.exif)
        assert photo.ORIENTATION not in again


def test_alpha_is_composed_over_white(tmp_path):
    Image.new("RGBA", (8, 8), (0, 0, 0, 0)).save(tmp_path / "t.png")
    assert photo.load(tmp_path / "t.png").rgb.min() == 1.0


def test_broken_file(tmp_path):
    (tmp_path / "x.jpg").write_bytes(b"nope")
    with pytest.raises(photo.PhotoError):
        photo.load(tmp_path / "x.jpg")


@needs_ffmpeg
def test_16_bit_png_round_trip(tmp_path):
    rgb = gradient(50, 30)
    photo.save(tmp_path / "deep.png", photo.Photo(rgb, 16))
    loaded = photo.load(tmp_path / "deep.png")
    assert loaded.bits == 16
    assert np.abs(loaded.rgb - rgb).max() < 1 / 60000


def textured(width: int = 128, height: int = 96) -> np.ndarray:
    noise = np.random.default_rng(3).normal(0, 0.03, (height, width, 1))
    return np.clip(gradient(width, height) + noise, 0, 1).astype(np.float32)


@pytest.mark.parametrize(("quality", "weight"), [(95, 0.0), (80, 0.0), (60, 0.6), (40, 1.0)])
def test_jpeg_quality_sets_the_deblock_strength(tmp_path, quality, weight):
    path = tmp_path / "a.jpg"
    Image.fromarray(photo.to_uint(textured(), 8)).save(path, quality=quality)
    loaded = photo.load(path)
    assert loaded.jpeg_quality == quality
    assert detect.deblock_weight(1.0, loaded.jpeg_quality) == weight


def test_deblock_weight_from_the_grid():
    assert detect.deblock_weight(1.32, 87) == 0.0          # slight grid, good header
    assert 0 < detect.deblock_weight(1.36, 87) < 1
    assert detect.deblock_weight(1.45, 87) == 1.0          # recompressed damage
    assert detect.deblock_weight(1.45, None) == 1.0
    assert detect.jpeg_quality(None) is None


def _fine(rgb: np.ndarray) -> float:
    return float(np.abs(detail.residual(rgb, sigma=1.0, limit=1.0)).mean())


def test_detail_transfer_restores_texture_without_halos():
    source = textured(64, 48)
    flat = np.full((192, 256, 3), 0.5, np.float32)          # what a "painting" network returns
    result = detail.transfer(flat.copy(), source)
    assert _fine(result) > 5 * _fine(flat) + 0.001
    step = np.zeros((48, 64, 3), np.float32) + 0.1
    step[:, 32:] = 0.9
    big = step.repeat(4, 0).repeat(4, 1)
    assert np.abs(detail.transfer(big.copy(), step) - big).max() < 1.4 * detail.LIMIT


def test_detail_transfer_takes_the_deblocked_source_so_blocks_stay_out():
    steps = np.random.default_rng(1).uniform(-0.05, 0.05, (12, 16, 1)).astype(np.float32)
    blocky = (0.5 + steps.repeat(8, 0).repeat(8, 1)).repeat(3, axis=2).astype(np.float32)

    class Perfect:                                  # a de-JPEG that removes the whole grid
        def network(self, model):
            if model.key == "fbcnn":
                return lambda tile: np.full_like(tile, 0.5)
            return lambda tile: tile.repeat(4, axis=0).repeat(4, axis=1)

    todo = plan.make(128, 96)
    cleaned = pipeline.enhance(blocky, todo, Perfect(), deblock=1.0)
    assert np.abs(cleaned - 0.5).max() < 1e-3
    assert np.abs(pipeline.enhance(blocky, todo, Perfect(), deblock=0.0) - 0.5).mean() > 0.02
    assert pipeline.used(todo, 0.4).startswith("FBCNN q20 al 40 % →")
