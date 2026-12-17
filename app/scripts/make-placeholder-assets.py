"""Writes placeholder app icons into app/assets (pure Python, no packages needed).

Run from the app folder:  python3 scripts/make-placeholder-assets.py
Replace the files with real artwork any time; keep the same names and sizes.
"""
import math
import os
import struct
import zlib

GREEN = (0x22, 0xC5, 0x5E)
BLACK = (0, 0, 0)


def png(path, size, pixel, alpha):
    """pixel(x, y) -> (r, g, b, a). Writes RGBA when alpha is True, otherwise opaque RGB."""
    raw = bytearray()
    for y in range(size):
        raw.append(0)
        for x in range(size):
            r, g, b, a = pixel(x, y)
            raw += bytes((r, g, b, a)) if alpha else bytes((r, g, b))

    def chunk(tag, data):
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    header = struct.pack(">IIBBBBB", size, size, 8, 6 if alpha else 2, 0, 0, 0)
    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header) + chunk(b"IDAT", zlib.compress(bytes(raw), 9)) + chunk(b"IEND", b""))


def disc(size, radius_ratio, background):
    c, r = size / 2, size * radius_ratio
    def pixel(x, y):
        d = math.hypot(x + 0.5 - c, y + 0.5 - c)
        cover = max(0.0, min(1.0, r - d + 0.5))          # soft edge
        if background is None:
            return (*GREEN, int(255 * cover))
        return tuple(int(background[i] * (1 - cover) + GREEN[i] * cover) for i in range(3)) + (255,)
    return pixel


os.makedirs("assets", exist_ok=True)
png("assets/icon.png", 1024, disc(1024, 0.34, BLACK), alpha=False)        # App Store icons must have no transparency
png("assets/splash-icon.png", 512, disc(512, 0.46, None), alpha=True)
png("assets/adaptive-icon.png", 1024, disc(1024, 0.22, None), alpha=True)  # Android keeps the logo inside a safe zone
print("Wrote assets/icon.png, assets/splash-icon.png, assets/adaptive-icon.png")
