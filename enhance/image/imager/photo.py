"""Reading and writing photos: upright RGB float32, EXIF orientation, 8 or 16 bit."""
from __future__ import annotations

import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError

from enhance_shared import tools
from imager import detect

try:
    from pillow_heif import register_heif_opener
except ImportError:                                     # pragma: no cover - optional at runtime
    register_heif_opener = None
if register_heif_opener:
    register_heif_opener()

ORIENTATION = 274               # EXIF tag
JPEG_QUALITY = 95


class PhotoError(Exception):
    """The image could not be read or written (Spanish message)."""


@dataclass(frozen=True)
class Info:
    width: int                  # as displayed (orientation applied)
    height: int
    bits: int                   # 8 or 16


@dataclass(frozen=True)
class Photo:
    rgb: np.ndarray             # float32 H x W x 3 in 0..1, upright
    bits: int
    icc: bytes | None = None
    exif: bytes | None = None   # without the orientation tag
    jpeg_quality: int | None = None     # estimated from the quantization tables


def _open(path: Path) -> Image.Image:
    try:
        return Image.open(path)
    except (OSError, UnidentifiedImageError, Image.DecompressionBombError) as exc:
        raise PhotoError(f"no se pudo leer '{path.name}': {exc}") from exc


def _bits(path: Path, image: Image.Image) -> int:
    """16 for 16-bit PNG/TIFF (Pillow would silently reduce their colour to 8 bit)."""
    if image.format == "PNG":
        with path.open("rb") as handle:
            header = handle.read(25)
        return 16 if header[24] == 16 else 8
    if image.format == "TIFF":
        depth = image.tag_v2.get(258, (8,))
        return 16 if 16 in (depth if isinstance(depth, tuple) else (depth,)) else 8
    return 8


def info(path: Path) -> Info:
    """Displayed size and depth, reading only the header."""
    with _open(path) as image:
        width, height = image.size
        if image.getexif().get(ORIENTATION, 1) in (5, 6, 7, 8):
            width, height = height, width
        return Info(width, height, _bits(path, image))


def orient(pixels: np.ndarray, orientation: int) -> np.ndarray:
    """Apply an EXIF orientation (1..8) to an H x W x C array."""
    if orientation in (5, 6, 7, 8):
        pixels = pixels.transpose(1, 0, 2)
    if orientation in (2, 3, 6, 7):
        pixels = pixels[:, ::-1]
    if orientation in (3, 4, 7, 8):
        pixels = pixels[::-1]
    return np.ascontiguousarray(pixels)


def _decode16(path: Path, width: int, height: int) -> np.ndarray:
    """Stored (not yet oriented) pixels as rgb48le through ffmpeg."""
    with tempfile.TemporaryDirectory(prefix="enhance-decode-") as tmp:
        out = Path(tmp) / "frame.raw"
        try:
            tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-noautorotate", "-i", path,
                       "-frames:v", "1", "-pix_fmt", "rgb48le", "-f", "rawvideo", out],
                      cancel=threading.Event())
        except tools.ToolFailed as exc:
            raise PhotoError(f"no se pudo leer '{path.name}' (16 bits)") from exc
        raw = np.fromfile(out, dtype="<u2")
    return raw.reshape(height, width, 3).astype(np.float32) / 65535.0


def _flatten(image: Image.Image) -> Image.Image:
    """RGB, with transparency composed over white."""
    if image.mode in ("RGBA", "LA", "PA") or "transparency" in image.info:
        rgba = image.convert("RGBA")
        back = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(back, rgba).convert("RGB")
    return image.convert("RGB")


def load(path: Path) -> Photo:
    """The first frame of `path`, upright, as RGB float32."""
    with _open(path) as image:
        bits = _bits(path, image)
        quality = detect.jpeg_quality(getattr(image, "quantization", None))
        exif = image.getexif()
        orientation = exif.get(ORIENTATION, 1)
        icc = image.info.get("icc_profile") if image.mode in ("RGB", "RGBA") else None
        try:
            if bits == 16:
                rgb = orient(_decode16(path, *image.size), orientation)
            else:
                upright = ImageOps.exif_transpose(image)
                rgb = np.asarray(_flatten(upright), dtype=np.float32) / 255.0
        except (OSError, ValueError, SyntaxError) as exc:
            raise PhotoError(f"no se pudo leer '{path.name}': {exc}") from exc
        if ORIENTATION in exif:
            del exif[ORIENTATION]
        return Photo(rgb, bits, icc, exif.tobytes() if len(exif) else None, quality)


def to_uint(rgb: np.ndarray, bits: int) -> np.ndarray:
    top = 65535.0 if bits == 16 else 255.0
    return (np.clip(rgb, 0, 1) * top + 0.5).astype(np.uint16 if bits == 16 else np.uint8)


def save(path: Path, photo: Photo) -> None:
    """PNG (8 or 16 bit, as `photo.bits`) or high-quality 8-bit JPEG, chosen by the suffix."""
    if path.suffix.lower() == ".png" and photo.bits == 16:
        _save16(path, photo.rgb)
        return
    extra = {key: value for key, value in (("icc_profile", photo.icc), ("exif", photo.exif))
             if value}
    if path.suffix.lower() == ".png":
        extra["compress_level"] = 4
    else:
        extra |= {"quality": JPEG_QUALITY, "subsampling": 0}
    try:
        Image.fromarray(to_uint(photo.rgb, 8)).save(path, **extra)
    except (OSError, ValueError) as exc:
        raise PhotoError(f"no se pudo escribir '{path.name}': {exc}") from exc


def _save16(path: Path, rgb: np.ndarray) -> None:
    height, width = rgb.shape[:2]
    with tempfile.TemporaryDirectory(prefix="enhance-encode-") as tmp:
        raw = Path(tmp) / "frame.raw"
        to_uint(rgb, 16).astype("<u2").tofile(raw)
        try:
            tools.run([tools.find("ffmpeg"), "-v", "error", "-y", "-f", "rawvideo",
                       "-pixel_format", "rgb48le", "-video_size", f"{width}x{height}", "-i", raw,
                       "-frames:v", "1", "-pix_fmt", "rgb48be", path], cancel=threading.Event())
        except tools.ToolFailed as exc:
            raise PhotoError(f"no se pudo escribir '{path.name}' (16 bits)") from exc
