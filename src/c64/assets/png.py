"""Read PNG files into RGBA pixels, and compare them (standard library only).

Used both for graphics Assets and for VICE's screenshots and Goldens:
decoding pixels, not comparing file bytes, keeps Golden checks independent
of how a PNG was compressed.  Handles what image editors, scripts and VICE
write: non-interlaced
greyscale, RGB, indexed and their alpha variants, 8 bits per channel, and
1, 2, 4 or 8 bits per pixel for indexed and greyscale images, with tRNS
transparency.
"""
import struct
import zlib
from pathlib import Path

from c64.errors import C64Error

SIGNATURE = b"\x89PNG\r\n\x1a\n"
CHANNELS = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}


def read(path):
    """(width, height, rows), each row a list of (r, g, b, a) tuples."""
    data = Path(path).read_bytes()
    if not data.startswith(SIGNATURE):
        raise C64Error(f"{path}: not a PNG file")
    at, idat, palette, trns, header = len(SIGNATURE), b"", None, None, None
    while at + 8 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, at)
        body = data[at + 8:at + 8 + length]
        if kind == b"IHDR":
            header = struct.unpack(">IIBBBBB", body)
        elif kind == b"PLTE":
            palette = [tuple(body[i:i + 3]) for i in range(0, len(body), 3)]
        elif kind == b"tRNS":
            trns = body
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
        at += 12 + length
    if header is None:
        raise C64Error(f"{path}: PNG has no IHDR chunk")
    width, height, depth, colour, _, _, interlace = header
    if colour not in CHANNELS or interlace:
        raise C64Error(f"{path}: interlaced PNGs are not supported; save it without interlacing")
    if depth != 8 and not (colour in (0, 3) and depth in (1, 2, 4)):
        raise C64Error(f"{path}: {depth}-bit PNGs are not supported; save it with 8 bits per channel")
    if colour == 3 and palette is None:
        raise C64Error(f"{path}: indexed PNG has no palette")
    bits = depth * CHANNELS[colour]
    stride = (width * bits + 7) // 8
    bpp = max(1, bits // 8)
    try:
        raw = zlib.decompress(idat)
    except zlib.error as e:
        raise C64Error(f"{path}: damaged PNG data ({e})") from e
    if len(raw) < height * (stride + 1):
        raise C64Error(f"{path}: damaged PNG data (too short)")
    rows, prev = [], bytearray(stride)
    for y in range(height):
        start = y * (stride + 1)
        line = _unfilter(raw[start], bytearray(raw[start + 1:start + 1 + stride]), prev, bpp)
        rows.append(_pixels(line, width, depth, colour, palette, trns))
        prev = line
    return width, height, rows


def diff(a, b):
    """How PNGs `a` and `b` differ, in words, or "" if every pixel matches.

    Pixels are compared as RGBA colours, so the PNGs' colour types and
    compression don't matter.
    """
    wa, ha, rows_a = read(a)
    wb, hb, rows_b = read(b)
    if (wa, ha) != (wb, hb):
        return f"size {wa}x{ha} is not {wb}x{hb}"
    count, first = 0, None
    for y, (ra, rb) in enumerate(zip(rows_a, rows_b)):
        if ra == rb:
            continue
        for x, (pa, pb) in enumerate(zip(ra, rb)):
            if pa != pb:
                count += 1
                first = first or (x, y, bytes(pa).hex(), bytes(pb).hex())
    if not count:
        return ""
    x, y, ca, cb = first
    counted = "1 pixel differs" if count == 1 else f"{count} pixels differ"
    return f"{counted}, the first at ({x}, {y}): #{ca} vs #{cb}"


def _unfilter(kind, line, prev, bpp):
    for x in range(len(line)):
        a = line[x - bpp] if x >= bpp else 0
        b = prev[x]
        c = prev[x - bpp] if x >= bpp else 0
        if kind == 1:
            line[x] = (line[x] + a) & 0xFF
        elif kind == 2:
            line[x] = (line[x] + b) & 0xFF
        elif kind == 3:
            line[x] = (line[x] + (a + b) // 2) & 0xFF
        elif kind == 4:
            p = a + b - c
            pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
            line[x] = (line[x] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 0xFF
    return line


def _pixels(line, width, depth, colour, palette, trns):
    if colour in (0, 3) and depth < 8:
        per_byte, mask = 8 // depth, (1 << depth) - 1
        values = [(line[x // per_byte] >> (8 - depth * (x % per_byte + 1))) & mask for x in range(width)]
    else:
        values = None
    if colour == 3:
        alphas = trns or b""
        return [(*palette[i], alphas[i] if i < len(alphas) else 255) for i in values or line[:width]]
    if colour == 0:
        key = struct.unpack(">H", trns)[0] if trns else None
        scale = 255 // ((1 << depth) - 1)
        return [(v * scale,) * 3 + (0 if v == key else 255,) for v in values or line[:width]]
    if colour == 4:
        return [(line[i], line[i], line[i], line[i + 1]) for i in range(0, width * 2, 2)]
    if colour == 2:
        key = struct.unpack(">HHH", trns) if trns else None
        out = []
        for i in range(0, width * 3, 3):
            rgb = tuple(line[i:i + 3])
            out.append((*rgb, 0 if rgb == key else 255))
        return out
    return [tuple(line[i:i + 4]) for i in range(0, width * 4, 4)]
