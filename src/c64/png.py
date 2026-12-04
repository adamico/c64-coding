"""Decode 8-bit PNGs, such as VICE's screenshots (standard library only).

Harvested from Ghostbusters Enhanced (tools/vice/png.py).  VICE writes its
screenshots as 8-bit RGB PNGs; decoding pixels, not comparing file bytes,
keeps checks independent of how a PNG was compressed.
"""
import struct
import zlib

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def decode(path):
    """(width, height, rows) where rows is a list of bytes, one per row.

    Rows of palette PNGs are expanded to RGB; other colour types keep their
    own channels.
    """
    with open(path, "rb") as f:
        data = f.read()
    if not data.startswith(SIGNATURE):
        raise ValueError(f"{path}: not a PNG")
    at, idat, palette = len(SIGNATURE), b"", None
    while at < len(data):
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(">IIBBBBB", body)
            if depth != 8 or interlace:
                raise ValueError(f"{path}: only 8-bit, non-interlaced PNGs")
        elif kind == b"PLTE":
            palette = body
        elif kind == b"IDAT":
            idat += body
        at += 12 + length
    bpp = CHANNELS[colour]
    raw = zlib.decompress(idat)
    stride = width * bpp
    rows, prev = [], bytearray(stride)
    for y in range(height):
        f = raw[y * (stride + 1)]
        line = bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for x in range(stride):
            a = line[x - bpp] if x >= bpp else 0
            b = prev[x]
            c = prev[x - bpp] if x >= bpp else 0
            if f == 1:
                line[x] = (line[x] + a) & 0xFF
            elif f == 2:
                line[x] = (line[x] + b) & 0xFF
            elif f == 3:
                line[x] = (line[x] + (a + b) // 2) & 0xFF
            elif f == 4:
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pred = a if pa <= pb and pa <= pc else b if pb <= pc else c
                line[x] = (line[x] + pred) & 0xFF
        rows.append(bytes(line))
        prev = line
    if colour == 3:
        rows = [b"".join(palette[i * 3:i * 3 + 3] for i in row) for row in rows]
    return width, height, rows



def diff(a, b):
    """How PNGs `a` and `b` differ, in words, or "" if every pixel matches.

    Pixels are compared as RGBA colours, so the PNGs' colour types and
    compression don't matter.
    """
    wa, ha, rows_a = decode(a)
    wb, hb, rows_b = decode(b)
    if (wa, ha) != (wb, hb):
        return f"size {wa}x{ha} is not {wb}x{hb}"
    count, first = 0, None
    for y, (ra, rb) in enumerate(zip(rows_a, rows_b)):
        if ra == rb:
            continue
        pa, pb = _rgba(ra, wa), _rgba(rb, wb)
        for x in range(wa):
            if pa[x] != pb[x]:
                count += 1
                first = first or (x, y, pa[x].hex(), pb[x].hex())
    if not count:
        return ""
    x, y, ca, cb = first
    counted = "1 pixel differs" if count == 1 else f"{count} pixels differ"
    return f"{counted}, the first at ({x}, {y}): #{ca} vs #{cb}"


def _rgba(row, width):
    """A decoded row as a list of 4-byte RGBA pixels."""
    channels = len(row) // width
    pixels = [row[x * channels:(x + 1) * channels] for x in range(width)]
    if channels == 1:
        return [bytes((g, g, g, 255)) for (g,) in pixels]
    if channels == 2:
        return [bytes((g, g, g, alpha)) for g, alpha in pixels]
    if channels == 3:
        return [p + b"\xff" for p in pixels]
    return pixels
