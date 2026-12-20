"""Draw the application icon into the Tauri icon set."""

from __future__ import annotations

import struct
import zlib
from pathlib import Path

ICONS = Path(__file__).resolve().parents[1] / "src-tauri" / "icons"
PUBLIC = Path(__file__).resolve().parents[1] / "public"


def inside_round_rect(x: float, y: float, size: float, radius: float, margin: float = 0) -> bool:
    left = margin
    right = size - margin - 1
    top = margin
    bottom = size - margin - 1
    if x < left or x > right or y < top or y > bottom:
        return False
    radius = min(radius, (right - left) / 2, (bottom - top) / 2)
    centers = (
        (left + radius, top + radius),
        (right - radius, top + radius),
        (left + radius, bottom - radius),
        (right - radius, bottom - radius),
    )
    for cx, cy in centers:
        if (x < cx) == (cx == left + radius) and (y < cy) == (cy == top + radius):
            if (x - cx) ** 2 + (y - cy) ** 2 > radius**2:
                return False
    return True


def pixel(x: int, y: int, size: int) -> bytes:
    if not inside_round_rect(x, y, size, size * 0.22, size * 0.04):
        return bytes((0, 0, 0, 0))
    card_margin_x = size * 0.24
    card_top = size * 0.20
    card_bottom = size * 0.78
    if inside_round_rect(x, y, size, size * 0.08, 0) and card_margin_x <= x <= size - card_margin_x and card_top <= y <= card_bottom:
        line = size * 0.045
        gaps = (0.34, 0.46, 0.58)
        for gap in gaps:
            if abs(y - size * gap) <= line and card_margin_x + size * 0.08 <= x <= size - card_margin_x - size * 0.08:
                return bytes((196, 92, 26, 255))
        return bytes((255, 250, 245, 255))
    return bytes((198, 92, 26, 255))


def png(size: int) -> bytes:
    raw = b"".join(b"\x00" + b"".join(pixel(x, y, size) for x in range(size)) for y in range(size))
    def chunk(tag: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b"")


def write_png(path: Path, size: int) -> None:
    path.write_bytes(png(size))


def png_size(path: Path) -> int | None:
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    width, height = struct.unpack(">II", data[16:24])
    return width if width == height else width


def write_ico(path: Path, sizes: list[int]) -> None:
    images = [(size, png(size)) for size in sizes]
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries = b""
    blob = b""
    for size, image in images:
        stored = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", stored, stored, 0, 0, 1, 32, len(image), offset)
        offset += len(image)
        blob += image
    path.write_bytes(header + entries + blob)


def main() -> None:
    for path in ICONS.glob("*.png"):
        size = png_size(path)
        if size:
            write_png(path, size)
    write_ico(ICONS / "icon.ico", [32, 128, 256])
    PUBLIC.mkdir(exist_ok=True)
    write_png(PUBLIC / "favicon.png", 32)


if __name__ == "__main__":
    main()
