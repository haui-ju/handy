"""The single list of input formats the enhance tools accept (lowercase extension -> note)."""
from __future__ import annotations

from types import MappingProxyType

VIDEO_FORMATS = MappingProxyType({
    ".mp4": "MPEG-4, el más común",
    ".mov": "QuickTime, cámaras y iPhone",
    ".m4v": "MPEG-4 de Apple",
    ".mkv": "Matroska, admite casi cualquier códec",
    ".avi": "AVI, formato antiguo de Windows",
    ".mts": "AVCHD, cámaras de video",
    ".m2ts": "AVCHD / Blu-ray",
    ".3gp": "teléfonos antiguos",
    ".webm": "video web (VP8, VP9, AV1)",
    ".mpg": "MPEG-1/2",
    ".mpeg": "MPEG-1/2",
    ".wmv": "Windows Media",
})
IMAGE_FORMATS = MappingProxyType({
    ".jpg": "JPEG, fotos de cámara y teléfono",
    ".jpeg": "JPEG",
    ".png": "sin pérdida, capturas",
    ".webp": "imágenes web",
    ".bmp": "mapa de bits sin comprimir",
    ".tiff": "sin pérdida, edición y escaneo",
    ".heic": "fotos de iPhone (HEIF)",
})
