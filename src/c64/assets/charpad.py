"""CharPad project files (.ctm) as a charset group's source.

Supported: CTM version 5 (CharPad 2.x).  The layout below was written from
the format's description and has not been checked against files saved by
CharPad itself; a file whose size does not match it is rejected rather
than guessed at.  Other versions stop the build, naming the file and the
version.

    0-2    "CTM"
    3      version (5)
    4-7    colours: $d021, $d022, $d023, and the colour RAM value when global
    8      colour method: 0 global, 1 per tile, 2 per character
    9      flags: bit 0 tile system, bit 1 expanded tiles, bit 2 multicolour
    10-11  characters - 1           12-13  tiles - 1
    14     tile width (characters)  15     tile height (characters)
    16-17  map width                18-19  map height (in tiles, or in
                                           characters without the tile system)
    then:  characters x 8 bytes of character data
           characters x 1 attribute byte (low nibble: colour RAM value)
           tiles x width x height 16-bit character codes (tile system, not expanded;
             expanded tiles use characters in order, one per tile cell)
           tiles x 1 colour byte (colour method 1 with the tile system)
           map width x height 16-bit tile codes (character codes without tiles)
All 16-bit values are little-endian.
"""
import struct

from c64.errors import C64Error

SUPPORTED = (5,)


def read(path, rel):
    """(cells, width, height, multicolour, background, [mc1, mc2]) from a CTM file.

    Cells are (8-byte pattern, colour RAM value), row by row, one per
    character of the expanded map: the same shape the PNG reader gives.
    """
    data = path.read_bytes()
    if data[:3] != b"CTM" or len(data) < 4:
        raise C64Error(f"{rel}: not a CharPad file (it does not start with \"CTM\")")
    version = data[3]
    if version not in SUPPORTED:
        raise C64Error(f"{rel}: CharPad file version {version} is not supported "
                       f"(supported: {', '.join(map(str, SUPPORTED))}); "
                       "save it as CTM version 5 or export it as a PNG")
    if len(data) < 20:
        raise C64Error(f"{rel}: CharPad file is truncated ({len(data)} bytes, its header is 20)")
    bg, mc1, mc2, ram, method, flags = data[4:10]
    chars_1, tiles_1, tile_w, tile_h, map_w, map_h = struct.unpack_from("<HHBBHH", data, 10)
    n_chars, n_tiles = chars_1 + 1, tiles_1 + 1
    tile_sys, expanded, multicolour = bool(flags & 1), bool(flags & 2), bool(flags & 4)
    if method > 2:
        raise C64Error(f"{rel}: unknown colour method {method} (0 global, 1 per tile, 2 per character)")
    if method == 1 and not tile_sys:
        raise C64Error(f"{rel}: colours per tile, but the file has no tile system")
    if not tile_sys:
        tile_w = tile_h = 1
    if tile_w < 1 or tile_h < 1:
        raise C64Error(f"{rel}: tiles of {tile_w}x{tile_h} characters")

    sizes = [n_chars * 8, n_chars]
    if tile_sys and not expanded:
        sizes.append(n_tiles * tile_w * tile_h * 2)
    if tile_sys and method == 1:
        sizes.append(n_tiles)
    sizes.append(map_w * map_h * 2)
    if len(data) != 20 + sum(sizes):
        raise C64Error(f"{rel}: CharPad file is {len(data)} bytes, but its header describes "
                       f"{20 + sum(sizes)} ({n_chars} characters, "
                       + (f"{n_tiles} {tile_w}x{tile_h} tiles, " if tile_sys else "")
                       + f"a {map_w}x{map_h} map); it is malformed or truncated")
    at = 20
    chars = [data[at + 8 * i:at + 8 * i + 8] for i in range(n_chars)]
    at += 8 * n_chars
    attributes = data[at:at + n_chars]
    at += n_chars
    if tile_sys and not expanded:
        codes = struct.unpack_from(f"<{n_tiles * tile_w * tile_h}H", data, at)
        at += 2 * len(codes)
    elif tile_sys:
        if n_chars < n_tiles * tile_w * tile_h:
            raise C64Error(f"{rel}: expanded tiles need {n_tiles * tile_w * tile_h} characters, "
                           f"the file has {n_chars}")
        codes = range(n_tiles * tile_w * tile_h)
    else:
        codes = range(n_chars)
    tiles = [codes[t * tile_w * tile_h:(t + 1) * tile_w * tile_h] for t in range(len(codes) // (tile_w * tile_h))]
    tile_colours = b""
    if tile_sys and method == 1:
        tile_colours = data[at:at + n_tiles]
        at += n_tiles
    cells_map = struct.unpack_from(f"<{map_w * map_h}H", data, at)

    width, height = map_w * tile_w, map_h * tile_h
    cells = [None] * (width * height)
    for i, t in enumerate(cells_map):
        mx, my = i % map_w, i // map_w
        if t >= len(tiles):
            what = "tile" if tile_sys else "character"
            raise C64Error(f"{rel}: map cell ({mx}, {my}) uses {what} {t}, but the file has {len(tiles)}")
        for j, c in enumerate(tiles[t]):
            if c >= n_chars:
                raise C64Error(f"{rel}: tile {t} uses character {c}, but the file has {n_chars}")
            colour = (ram if method == 0 else tile_colours[t] if method == 1 else attributes[c]) & 0x0F
            x, y = mx * tile_w + j % tile_w, my * tile_h + j // tile_w
            cells[y * width + x] = (bytes(chars[c]), colour)
    return cells, width, height, multicolour, bg & 0x0F, [mc1 & 0x0F, mc2 & 0x0F]
