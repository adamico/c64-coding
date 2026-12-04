"""Charsets: a PNG screen or tile sheet becomes a charset, a map and its colours.

    [assets.level]
    kind = "charset"
    mode = "hires"                      # or "multicolour"
    background = "blue"                 # $d021 (default black)
    colours = ["dark grey", "white"]    # multicolour only: $d022 and $d023
    file = "assets/level.png"

The PNG is cut into 8x8-pixel character cells, read left to right, top to
bottom; in multicolour mode a cell is 4x8 PNG pixels, each one double-wide
C64 pixel.  Cells of the same shape share one character, so the map fits in
256 characters whenever it can; more than 256 stops the build.  Transparent
pixels (alpha 0) are the background.  Every other pixel must be a C64
palette colour: a hires cell has the background plus one colour of its own;
a multicolour cell the background, the two shared colours and one of its
own, which must be one of the first eight (black to yellow).

The group's bytes are the charset, then the map (one character per cell,
row by row), then the colours (one colour RAM value per cell, the same way).
The group must start on a 2K boundary, where the VIC-II can read a charset.
For a group `level` the include defines:
    level, level_charset    the charset
    level_map               the map: level_width x level_height characters
    level_colours           the colours, for colour RAM ($d800)
    level_width, level_height, level_characters (how many the charset holds)
    level_d018              the charset's bits of $d018 (OR in the screen's)
    level_mode_bits         the multicolour bit of $d016 ($10, or 0 for hires)
    level_background        $d021
and in multicolour mode `level_multicolour1` and `level_multicolour2`
($d022 and $d023).

`file` may instead name a CharPad file (`file = "assets/level.ctm"`, see
c64.assets.charpad).  Its tile map is expanded to one character per cell
and then treated like a PNG's cells: the same labels and constants, and
the same merging of identical characters (so CharPad's own character
numbering is not kept).  Mode, background and shared colours come from the
file, so the group must not set them; colour RAM values are the file's.
"""
from c64.assets import charpad, palette, png
from c64.assets.converter import Converted
from c64.errors import C64Error

MODES = {"hires": False, "multicolour": True, "multicolor": True}
LIMIT = 256


def convert(group):
    if group.address % 0x800:
        raise C64Error(f"Layout: charset group {group.name} at ${group.address:04x} "
                       "must start on a 2K boundary ($0000, $0800, $1000, ...)")
    rel = group.option("file")
    if not isinstance(rel, str):
        raise C64Error(f"{group.where}: file must name the PNG or CharPad (.ctm) file")
    if rel.lower().endswith(".ctm"):
        for key in ("mode", "background", "colours"):
            if group.option(key) is not None:
                raise C64Error(f"{group.where}: {key} comes from the CharPad file {rel}; "
                               "remove it from c64.toml")
        cells, width, height, multicolour, background, shared = charpad.read(group.source(rel), rel)
        if not multicolour:
            shared = []
        mode = "multicolour" if multicolour else "hires"
    else:
        mode, multicolour, background, shared = _settings(group)
        cells, width, height = _cells(group, rel, multicolour, background, shared)
    return _converted(group, rel, mode, multicolour, background, shared, cells, width, height)


def _settings(group):
    """(mode, multicolour, background, shared colours) from a PNG group's settings."""
    mode = group.option("mode", "hires")
    if mode not in MODES:
        raise C64Error(f"{group.where}: mode must be \"hires\" or \"multicolour\", not {mode!r}")
    multicolour = MODES[mode]
    background = palette.parse(group.option("background", "black"), f"{group.where} background")
    shared = []
    if multicolour:
        colours = group.option("colours")
        if not isinstance(colours, list) or len(colours) != 2:
            raise C64Error(f"{group.where}: a multicolour charset needs "
                           "colours = [<$d022 colour>, <$d023 colour>]")
        shared = [palette.parse(c, f"{group.where} colours") for c in colours]
    return mode, multicolour, background, shared


def _converted(group, rel, mode, multicolour, background, shared, cells, width, height):
    """The group's bytes, labels and constants from its cells, whatever file they came from."""
    characters, screen, colours = {}, bytearray(), bytearray()
    for pattern, colour in cells:
        screen.append(characters.setdefault(pattern, len(characters)) & 0xFF)
        colours.append(colour)
    if len(characters) > LIMIT:
        raise C64Error(f"{rel}: needs {len(characters)} distinct characters, more than the "
                       f"{LIMIT} a charset holds (Hardware Limit)")

    charset = b"".join(characters)
    name = group.name
    return Converted(
        data=charset + bytes(screen) + bytes(colours),
        labels={f"{name}_charset": 0, f"{name}_map": len(charset),
                f"{name}_colours": len(charset) + len(screen)},
        constants={
            f"{name}_width": width,
            f"{name}_height": height,
            f"{name}_characters": len(characters),
            f"{name}_d018": (group.address & 0x3FFF) >> 10,
            f"{name}_mode_bits": 0x10 if multicolour else 0,
            f"{name}_background": background,
            **({f"{name}_multicolour1": shared[0], f"{name}_multicolour2": shared[1]}
               if multicolour else {}),
        },
        graphics=True,
        comments=[f"{width}x{height} {mode} cells in {len(characters)} character(s) from {rel}"],
    )


def _cells(group, rel, multicolour, background, shared):
    """([(8-byte pattern, colour RAM value) per cell, row by row], width, height in cells)."""
    path = group.source(rel)
    width, height, rows = png.read(path)
    cell_w = 4 if multicolour else 8
    kind = "multicolour" if multicolour else "hires"
    if width % cell_w or height % 8:
        raise C64Error(f"{rel}: {width}x{height} pixels is not a whole number of {kind} "
                       f"character cells ({cell_w}x8 pixels each)")
    cells = []
    for row in range(height // 8):
        for col in range(width // cell_w):
            cells.append(_cell(rel, rows, col, row, cell_w, multicolour, background, shared))
    return cells, width // cell_w, height // 8


def _cell(rel, rows, col, row, cell_w, multicolour, background, shared):
    used = {}  # colour -> first (x, y) it appears at
    indices = []
    for y in range(row * 8, row * 8 + 8):
        for x in range(col * cell_w, col * cell_w + cell_w):
            r, g, b, a = rows[y][x]
            if a == 0:
                indices.append(background)
                continue
            c = palette.index_of((r, g, b))
            if a != 255 or c is None:
                what = f"semi-transparent (alpha {a})" if a != 255 else "not in the C64 palette"
                raise C64Error(f"{rel}: cell ({col}, {row}) at pixel ({x}, {y}): colour "
                               f"{palette.hex_of((r, g, b))} is {what} (Hardware Limit)")
            used.setdefault(c, (x, y))
            indices.append(c)
    fixed = [background] + shared
    mine = [c for c in used if c not in fixed]
    kind = "multicolour" if multicolour else "hires"
    if len(mine) > 1:
        found = ", ".join(f"{palette.name(c)} at ({x}, {y})" for c, (x, y) in used.items())
        allowed = ", ".join(palette.name(c) for c in fixed)
        raise C64Error(f"{rel}: cell ({col}, {row}) uses too many colours ({found}); a {kind} "
                       f"cell has 1 colour of its own besides {allowed} (Hardware Limit)")
    own = mine[0] if mine else None
    if multicolour and own is not None and own > 7:
        x, y = used[own]
        raise C64Error(f"{rel}: cell ({col}, {row}) at pixel ({x}, {y}) is {palette.name(own)}; "
                       "a multicolour cell's own colour must be one of the first eight "
                       "(black to yellow) (Hardware Limit)")

    pattern = bytearray()
    for y in range(8):
        bits = 0
        for c in indices[y * cell_w:(y + 1) * cell_w]:
            if multicolour:
                bits = bits << 2 | (0 if c == background else 1 if c == shared[0]
                                    else 2 if c == shared[1] else 3)
            else:
                bits = bits << 1 | (c != background)
        pattern.append(bits)
    if multicolour:
        return bytes(pattern), 8 | (own or 0)
    return bytes(pattern), background if own is None else own
