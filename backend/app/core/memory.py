"""Keeping memory low enough for small free servers (Render's free plan has 512 MB).

pandas frees what it no longer needs, but the C library keeps that memory for later
instead of handing it back. After each heavy request we hand it back, so one big file
does not keep the server near its limit for the rest of its life.
"""

import ctypes
import gc
import logging

logger = logging.getLogger(__name__)

try:  # glibc on Linux (Docker, Render); elsewhere this simply does nothing
    _libc = ctypes.CDLL("libc.so.6")
    _trim = _libc.malloc_trim
except (OSError, AttributeError):
    _trim = None

LIGHT_PATHS = ("/api/health",)


def release_memory() -> None:
    """Free what is no longer used and hand it back to the system now."""
    gc.collect()
    if _trim is not None:
        _trim(0)


def give_back(path: str) -> None:
    if path.startswith(LIGHT_PATHS):
        return
    release_memory()
