"""Fixture PNGs for Asset tests, drawn as text so the expected C64 bytes can be read off.

Each row is a string, one character per pixel: "." is transparent and a
letter is a colour from COLOURS (VICE's default Colodore palette, written
out by hand from the palette's published values).
"""
import struct
import zlib

COLOURS = {
    "k": (0x00, 0x00, 0x00),  # black
    "w": (0xFF, 0xFF, 0xFF),  # white
    "r": (0x81, 0x33, 0x38),  # red
    "c": (0x75, 0xCE, 0xC8),  # cyan
    "b": (0x2E, 0x2C, 0x9B),  # blue
    "y": (0xED, 0xF1, 0x71),  # yellow
    "g": (0x4A, 0x4A, 0x4A),  # dark grey
}


def write_png(path, rows, colours=COLOURS):
    """An 8-bit RGBA PNG of `rows`; other colours may be given as {char: (r, g, b)}."""
    colours = {**COLOURS, **colours}
    height, width = len(rows), len(rows[0])
    raw = b""
    for row in rows:
        assert len(row) == width, "every row needs the same width"
        raw += b"\x00" + b"".join(
            bytes((0, 0, 0, 0)) if px == "." else bytes((*colours[px], 255)) for px in row
        )

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data))

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0))
        + chunk(b"IDAT", zlib.compress(raw))
        + chunk(b"IEND", b"")
    )
    return path
