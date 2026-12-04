"""Sprites: PNG strips of animation frames become 64-byte sprite blocks.

    [assets.sprites]
    kind = "sprites"
    mode = "hires"                      # or "multicolour"
    colours = ["dark grey", "white"]    # multicolour only: $d025 and $d026
    files = ["assets/ball.png", { path = "assets/ghost.png", frames = 4 }]

Each PNG holds `frames` frames (default 1) side by side, all the same size.
A hires frame is at most 24x21 pixels; a multicolour frame at most 12x21,
each PNG pixel one double-wide C64 pixel.  Smaller frames are placed at the
top left of the sprite.  Transparent pixels (alpha 0) show what is behind
the sprite.  Every other pixel must be a C64 palette colour: a hires sprite
has one colour of its own; a multicolour sprite one of its own plus the two
shared colours.

For a file assets/ghost.png the include defines:
    ghost, ghost_frame0 ... ghost_frame<n-1>   frame addresses (64 bytes apart)
    ghost_frames      the number of frames
    ghost_pointer     the sprite pointer of frame 0 (frame n is ghost_pointer + n)
    ghost_colour      its own colour, for $d027-$d02e
and for the group, `<group>_multicolour1` and `<group>_multicolour2`.
"""
from c64.assets import palette, png
from c64.assets.converter import Converted
from c64.errors import C64Error

HEIGHT = 21
MODES = {"hires": 24, "multicolour": 12, "multicolor": 12}


def convert(group):
    mode = group.option("mode", "hires")
    if mode not in MODES:
        raise C64Error(f"{group.where}: mode must be \"hires\" or \"multicolour\", not {mode!r}")
    multicolour = MODES[mode] == 12
    shared = []
    if multicolour:
        colours = group.option("colours")
        if not isinstance(colours, list) or len(colours) != 2:
            raise C64Error(f"{group.where}: a multicolour sprite group needs "
                           "colours = [<$d025 colour>, <$d026 colour>]")
        shared = [palette.parse(c, f"{group.where} colours") for c in colours]
    if group.address % 64:
        raise C64Error(f"Layout: sprite group {group.name} at ${group.address:04x} "
                       "must start on a 64-byte boundary")

    data, out = bytearray(), Converted(data=b"", graphics=True)
    for entry in _files(group):
        name = group.label_for(entry["path"])
        frames = _frames(group, entry, multicolour, shared)
        offset = len(data)
        out.labels[name] = offset
        for i, frame in enumerate(frames[0]):
            out.labels[f"{name}_frame{i}"] = offset + 64 * i
            data += frame
        out.constants[f"{name}_frames"] = len(frames[0])
        out.constants[f"{name}_pointer"] = ((group.address + offset) & 0x3FFF) // 64
        out.constants[f"{name}_colour"] = frames[1]
        out.comments.append(f"{name}: {len(frames[0])} {mode} frame(s) from {entry['path']}")
    if multicolour:
        out.constants[f"{group.name}_multicolour1"] = shared[0]
        out.constants[f"{group.name}_multicolour2"] = shared[1]
    out.data = bytes(data)
    return out


def _files(group):
    files = group.option("files")
    if not isinstance(files, list) or not files:
        raise C64Error(f"{group.where}: files must list the sprite PNGs")
    entries = []
    for f in files:
        entry = {"path": f} if isinstance(f, str) else f
        if not isinstance(entry, dict) or "path" not in entry:
            raise C64Error(f"{group.where}: each file is a path or {{ path = ..., frames = ... }}")
        entries.append(entry)
    return entries


def _frames(group, entry, multicolour, shared):
    """([64-byte frame, ...], own colour) for one PNG."""
    path = group.source(entry["path"])
    rel = entry["path"]
    count = entry.get("frames", 1)
    width, height, rows = png.read(path)
    if not isinstance(count, int) or count < 1 or width % count:
        raise C64Error(f"{rel}: {width} pixels wide does not split into {count} frame(s) "
                       f"of equal width (set frames in {group.where})")
    fw = width // count
    max_w = 12 if multicolour else 24
    kind = "multicolour" if multicolour else "hires"
    if fw > max_w or height > HEIGHT:
        raise C64Error(f"{rel}: frame 0 is {fw}x{height} pixels, larger than a {kind} sprite's "
                       f"{max_w}x{HEIGHT} (Hardware Limit)")

    frames, own = [], None
    for f in range(count):
        used = {}  # colour -> first (x, y) it appears at
        indices = []
        for y in range(height):
            line = []
            for x in range(f * fw, (f + 1) * fw):
                r, g, b, a = rows[y][x]
                if a == 0:
                    line.append(None)
                    continue
                c = palette.index_of((r, g, b))
                if a != 255 or c is None:
                    what = f"semi-transparent (alpha {a})" if a != 255 else "not in the C64 palette"
                    raise C64Error(f"{rel}: frame {f} at pixel ({x}, {y}): colour "
                                   f"{palette.hex_of((r, g, b))} is {what} (Hardware Limit)")
                used.setdefault(c, (x, y))
                line.append(c)
            indices.append(line)
        mine = [c for c in used if c not in shared]
        if len(mine) > 1:
            found = ", ".join(f"{palette.name(c)} at ({x}, {y})" for c, (x, y) in used.items())
            allowed = ("1 colour of its own besides the shared "
                       f"{palette.name(shared[0])} and {palette.name(shared[1])}"
                       if multicolour else "1 colour")
            raise C64Error(f"{rel}: frame {f} uses too many colours ({found}); "
                           f"a {kind} sprite has {allowed} (Hardware Limit)")
        if mine:
            if own is not None and mine[0] != own:
                x, y = used[mine[0]]
                raise C64Error(f"{rel}: frame {f} at pixel ({x}, {y}) is {palette.name(mine[0])} "
                               f"but earlier frames are {palette.name(own)}; a sprite has one "
                               "colour of its own in every frame (Hardware Limit)")
            own = mine[0]
        frames.append(_encode(indices, multicolour, shared, own))
    return frames, own or 0


def _encode(indices, multicolour, shared, own):
    out = bytearray(64)
    for y, line in enumerate(indices):
        bits = 0
        for c in line + [None] * ((12 if multicolour else 24) - len(line)):
            if multicolour:
                pair = 0 if c is None else 1 if c == shared[0] else 3 if c == shared[1] else 2
                bits = bits << 2 | pair
            else:
                bits = bits << 1 | (c is not None)
        out[y * 3:y * 3 + 3] = bits.to_bytes(3, "big")
    return bytes(out)
