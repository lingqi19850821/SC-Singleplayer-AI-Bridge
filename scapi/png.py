"""Encode packed RGB observations without optional image dependencies."""

import struct
import zlib


def encode_rgb_png(width: int, height: int, rgb: bytes) -> bytes:
    """Encode packed 24-bit RGB bytes into a standard lossless PNG using stdlib only."""
    if width <= 0 or height <= 0 or len(rgb) != width * height * 3:
        raise ValueError("RGB buffer size does not match width*height*3")
    stride = width * 3
    raw = bytearray((stride + 1) * height)
    for row in range(height):
        dst = row * (stride + 1)
        raw[dst] = 0  # PNG filter type None
        src = row * stride
        raw[dst + 1:dst + 1 + stride] = rgb[src:src + stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    idat = zlib.compress(bytes(raw), level=6)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")
