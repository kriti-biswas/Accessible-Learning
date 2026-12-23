#!/usr/bin/env python3
"""Write icons/icon-192.png and icons/icon-512.png (same open-book design as icon.svg).

Pure standard library, no Pillow needed. The book sits inside the central 80% so the
512 icon also works as a maskable icon.
"""
import struct
import zlib
from pathlib import Path

ICONS = Path(__file__).resolve().parent.parent / "icons"
BLUE, WHITE = (0x1A, 0x5F, 0xB4), (0xFF, 0xFF, 0xFF)

# Rectangles in a 100x100 design space, drawn in order: (x, y, w, h, colour)
SHAPES = [(20, 30, 28, 42, WHITE), (52, 30, 28, 42, WHITE)] + [
    (x, y, w, 3, BLUE) for x in (24, 56) for (y, w) in ((38, 20), (46, 20), (54, 14))
]


def pixel(x: float, y: float):
    colour = BLUE
    for sx, sy, sw, sh, c in SHAPES:
        if sx <= x < sx + sw and sy <= y < sy + sh:
            colour = c
    return colour


def write_png(size: int, path: Path) -> None:
    raw = bytearray()
    for py in range(size):
        raw.append(0)  # filter type: none
        for px in range(size):
            raw.extend(pixel(px * 100 / size, py * 100 / size))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
                     + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))
    print(f"wrote {path.relative_to(ICONS.parent)} ({path.stat().st_size} bytes)")


if __name__ == "__main__":
    ICONS.mkdir(exist_ok=True)
    for s in (192, 512):
        write_png(s, ICONS / f"icon-{s}.png")
