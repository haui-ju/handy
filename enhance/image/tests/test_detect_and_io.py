import numpy as np
import pytest
from PIL import Image

from enhance_shared.testing import needs_ffmpeg
from imager import detect, photo
from tests.conftest import gradient, write_photo


def test_blocky_image_is_detected_and_clean_is_not():
    rng = np.random.default_rng(1)
    clean = (gradient(128, 96) + rng.normal(0, 0.02, (96, 128, 3))).astype(np.float32)
    steps = rng.uniform(-0.08, 0.08, (12, 16, 1)).astype(np.float32)
    blocky = clean + steps.repeat(8, axis=0).repeat(8, axis=1)
    assert detect.blockiness(clean) < detect.THRESHOLD
    assert detect.blockiness(blocky) > detect.THRESHOLD
    assert detect.blockiness(blocky[3:, 5:]) > detect.THRESHOLD       # cropped grid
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
