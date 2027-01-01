"""One cheap check of whether this ffmpeg can open a Vulkan device (GPU filters)."""
from __future__ import annotations

import threading
from functools import lru_cache

from enhance_shared import tools

PROBE_ARGS = ["-v", "error", "-init_hw_device", "vulkan=vk:0", "-f", "lavfi",
              "-i", "color=s=16x16:d=0.1", "-frames:v", "1", "-f", "null", "-"]


@lru_cache(maxsize=1)
def available() -> bool:
    """True when ffmpeg can initialise a Vulkan device; decided once per process."""
    try:
        tools.run([tools.find("ffmpeg"), *PROBE_ARGS], cancel=threading.Event())
    except (tools.ToolMissing, tools.ToolFailed):
        return False
    return True
