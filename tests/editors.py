"""Fixture CharPad (.ctm) and SpritePad (.spd) files, written byte by byte.

The layouts are the ones c64.assets.charpad and c64.assets.spritepad
document (CTM version 5, SPD version 1).  They were written from the
formats' descriptions, not from files saved by the real editors.
"""
import struct


def write_ctm(path, chars, map_cells, map_width, *, colours=(0, 0, 0, 1), method=2,
              multicolour=False, attributes=None, tiles=None, tile_size=(1, 1),
              tile_colours=None, expanded=False, version=5, cut=0):
    """A CTM file.

    chars: 8-byte patterns.  attributes: one byte per char (low nibble colour);
    default colour RAM value 1.  tiles: lists of char codes, tile_size[0] x
    tile_size[1] each, row by row (None: no tile system, the map holds char
    codes).  map_cells: tile (or char) codes, map_width per row.  `cut` drops
    that many bytes from the end, to make a truncated file.
    """
    attributes = attributes if attributes is not None else [1] * len(chars)
    tile_sys = tiles is not None
    flags = tile_sys | expanded << 1 | multicolour << 2
    count = len(tiles) if tile_sys else 1
    header = b"CTM" + bytes([version, *colours, method, flags])
    header += struct.pack("<HHBBHH", len(chars) - 1, count - 1, *tile_size,
                          map_width, len(map_cells) // map_width)
    body = b"".join(bytes(c) for c in chars) + bytes(attributes)
    if tile_sys and not expanded:
        body += b"".join(struct.pack("<H", code) for tile in tiles for code in tile)
    if tile_sys and method == 1:
        body += bytes(tile_colours)
    body += b"".join(struct.pack("<H", code) for code in map_cells)
    data = header + body
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data[:len(data) - cut])
    return path


def write_spd(path, sprites, *, colours=(0, 0, 0), animations=1, version=1, cut=0):
    """An SPD file.  sprites: (63 data bytes, colour, multicolour) each."""
    data = b"SPD" + bytes([version, len(sprites) - 1, animations - 1, *colours])
    for pattern, colour, multicolour in sprites:
        assert len(pattern) == 63
        data += bytes(pattern) + bytes([colour | multicolour << 7])
    data += bytes(4 * animations)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data[:len(data) - cut])
    return path
