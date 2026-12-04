"""Bitmaps: a full-screen PNG becomes bitmap, screen and colour data.

    [layout]
    title = "$2000"                 # the bitmap: $0000 or $2000 in the VIC bank

    [assets.title]
    kind = "bitmap"
    mode = "multicolour"            # or "hires"
    file = "assets/title.png"
    screen = "$0c00"                # the screen data: a 1K boundary in the VIC bank
    colours = "$4000"               # multicolour only: the colour RAM data, which code
                                    # copies to $d800 (default: right after the bitmap)
    background = "black"            # multicolour: $d021 (default: the colour that fits)

A hires PNG is 320x200.  A multicolour PNG is 160x200, or 320x200 with every
pixel doubled across.  Every pixel must be an opaque C64 palette colour.  Each
8x8 cell (4x8 multicolour pixels) may use 2 colours in hires, or the
background and 3 more in multicolour.

The bitmap, the screen data and the colour data are each a Layout region.
For a group `title` the include defines:
    title, title_bitmap   the bitmap (8000 bytes)
    title_screen          the screen data (1000 bytes)
    title_colours         multicolour only: the colour RAM data (1000 bytes)
    title_background      the background colour, for $d021
    title_multicolour     1 for multicolour, 0 for hires ($d016 bit 4)
    title_d018            $d018's value: screen and bitmap within the VIC bank
"""
from collections import Counter

from c64.assets import layout, palette, png
from c64.assets.converter import Converted, Part
from c64.errors import C64Error

MODES = {"hires": False, "multicolour": True, "multicolor": True}
COLUMNS, ROWS = 40, 25
SIZE = 1000


def convert(group):
    mode = group.option("mode", "multicolour")
    if mode not in MODES:
        raise C64Error(f"{group.where}: mode must be \"multicolour\" or \"hires\", not {mode!r}")
    multicolour = MODES[mode]
    if group.address % 0x2000:
        raise C64Error(f"Layout: bitmap {group.name} at ${group.address:04x} must start on an "
                       "8K boundary ($0000 or $2000 in its VIC bank)")
    if group.option("screen") is None:
        raise C64Error(f"{group.where}: a bitmap needs screen = \"$xxxx\", "
                       "where its screen data goes (a 1K boundary in the VIC bank)")
    screen_at = layout.parse_address(group.option("screen"), f"{group.where} screen")
    if screen_at % 0x400:
        raise C64Error(f"Layout: bitmap {group.name}'s screen at ${screen_at:04x} must start "
                       "on a 1K boundary")
    background = group.option("background")
    if background is not None:
        background = palette.parse(background, f"{group.where} background")
    file = group.option("file")
    if not isinstance(file, str):
        raise C64Error(f"{group.where}: file must name the bitmap's PNG")

    cells, counts = _cells(group.source(file), file, multicolour)
    if background is None:
        background = _background(cells, counts, multicolour)
    bitmap, screen, colours = bytearray(), bytearray(), bytearray()
    for (cx, cy), cell in sorted(cells.items(), key=lambda item: (item[0][1], item[0][0])):
        b, s, c = _encode(cell, multicolour, background, file, cx, cy)
        bitmap += b
        screen.append(s)
        colours.append(c)

    out = Converted(data=bytes(bitmap), labels={f"{group.name}_bitmap": 0}, graphics=True)
    out.parts.append(Part(f"{group.name}_screen", screen_at, bytes(screen), graphics=True))
    if multicolour:
        colours_at = layout.parse_address(group.option("colours", group.address + len(bitmap)),
                                          f"{group.where} colours")
        out.parts.append(Part(f"{group.name}_colours", colours_at, bytes(colours)))
    out.constants[f"{group.name}_background"] = background
    out.constants[f"{group.name}_multicolour"] = int(multicolour)
    out.constants[f"{group.name}_d018"] = ((screen_at & 0x3FFF) // 0x400) << 4 \
        | ((group.address & 0x3FFF) // 0x2000) << 3
    out.comments.append(f"{mode} bitmap from {file}, screen data at ${screen_at:04x}")
    return out


def _cells(path, file, multicolour):
    """({(cx, cy): 8 rows of C64 colours}, Counter of colours) of the PNG at `path`."""
    width, height, rows = png.read(path)
    cell_width = 4 if multicolour else 8
    wide = width == 2 * COLUMNS * cell_width and multicolour  # 320 wide, pixels doubled
    if height != ROWS * 8 or width != COLUMNS * cell_width and not wide:
        sizes = "160x200 (or 320x200 with doubled pixels)" if multicolour else "320x200"
        raise C64Error(f"{file}: {width}x{height} pixels; a {'multicolour' if multicolour else 'hires'} "
                       f"bitmap is {sizes}")
    step = 2 if wide else 1
    cells, counts = {}, Counter()
    for y in range(height):
        for x in range(0, width, step):
            pixel = rows[y][x]
            if wide and rows[y][x + 1] != pixel:
                raise C64Error(f"{file}: pixels ({x}, {y}) and ({x + 1}, {y}) differ; a 320-wide "
                               "multicolour bitmap has every pixel doubled (Hardware Limit)")
            r, g, b, a = pixel
            c = palette.index_of((r, g, b))
            if a != 255 or c is None:
                what = f"not opaque (alpha {a})" if a != 255 else "not in the C64 palette"
                raise C64Error(f"{file}: pixel ({x}, {y}): colour {palette.hex_of((r, g, b))} "
                               f"is {what} (Hardware Limit)")
            counts[c] += 1
            cx, cy = x // step // cell_width, y // 8
            cells.setdefault((cx, cy), [[] for _ in range(8)])[y % 8].append(c)
    return cells, counts


def _background(cells, counts, multicolour):
    """The most used colour among those every full multicolour cell shares."""
    candidates = set(counts)
    if multicolour:
        for cell in cells.values():
            used = {c for row in cell for c in row}
            if len(used) == 4:
                candidates &= used
    pool = candidates or set(counts)
    return max(pool, key=lambda c: (counts[c], -c))


def _encode(cell, multicolour, background, file, cx, cy):
    """(8 bitmap bytes, screen byte, colour RAM byte) of one cell."""
    order = []
    for row in cell:
        for c in row:
            if c not in order:
                order.append(c)
    own = [c for c in order if c != background] if multicolour else order
    limit = 3 if multicolour else 2
    if len(own) > limit:
        width = 4 if multicolour else 8
        allowed = (f"the background ({palette.name(background)}) and 3 more" if multicolour
                   else "2 colours")
        raise C64Error(
            f"{file}: cell ({cx}, {cy}) at pixels ({cx * width}, {cy * 8})-({cx * width + width - 1}, "
            f"{cy * 8 + 7}) uses too many colours ({', '.join(palette.name(c) for c in order)}); "
            f"a {'multicolour' if multicolour else 'hires'} cell has {allowed} (Hardware Limit)")
    if multicolour:
        bits = {background: 0, **{c: i + 1 for i, c in enumerate(own)}}
        data = bytes(_pack(row, bits, 2) for row in cell)
        own += [0] * (3 - len(own))
        return data, own[0] << 4 | own[1], own[2]
    # hires: the first colour is the 0 bits (low nibble), the second the 1 bits (high nibble)
    zero, one = order[0], order[-1]
    data = bytes(_pack(row, {zero: 0, one: 1} if zero != one else {zero: 0}, 1) for row in cell)
    return data, one << 4 | zero, 0


def _pack(row, bits, width):
    value = 0
    for c in row:
        value = value << width | bits[c]
    return value
