"""Keeping the backend inside a small memory limit (Render Free: 512 MB for the whole container).

The steady-state process (FastAPI, SQLAlchemy, the OCR model once it has been used) is far below the limit; what can
push it over is several memory-heavy operations running at the same time, each with its own temporary image buffers.
Every such operation (OCR of a visiting card, processing a profile photograph, checking a brochure) therefore runs
under HEAVY_WORK, one at a time, so their peaks never add up. They are all short administrator actions; public pages,
QR scans and file downloads never take this lock.

release() hands memory freed by such an operation back to the operating system. CPython frees the objects, but glibc
keeps the freed heap pages mapped (and threads each get their own heap arena), so the container's usage would
otherwise stay at the high-water mark of the last OCR run.
"""
from __future__ import annotations

import ctypes
import gc
import sys
import threading

HEAVY_WORK = threading.RLock()

_libc = None
if sys.platform.startswith("linux"):
    try:
        _libc = ctypes.CDLL("libc.so.6")
        _libc.malloc_trim.argtypes = [ctypes.c_size_t]
        _libc.malloc_trim.restype = ctypes.c_int
    except (OSError, AttributeError):  # musl or another libc without malloc_trim
        _libc = None


def release() -> None:
    """Collect garbage and return free heap pages to the OS (glibc only; a no-op elsewhere)."""
    gc.collect()
    if _libc is not None:
        _libc.malloc_trim(0)
