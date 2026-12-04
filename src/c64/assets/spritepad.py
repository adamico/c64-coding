"""SpritePad project files (.spd) as a sprite group's source.

Supported: SPD version 1.  The layout below was written from the format's
description and has not been checked against files saved by SpritePad
itself; a file whose size does not match it is rejected rather than
guessed at.  Other versions stop the build, naming the file and the
version.

    0-2   "SPD"
    3     version (1)
    4     sprites - 1
    5     animations - 1
    6-8   colours: background ($d021), multicolour 1 ($d025), multicolour 2 ($d026)
    then: sprites x 64 bytes: 63 bytes of sprite data, then an attribute byte
            (bits 0-3 the sprite's colour, bit 7 multicolour)
          animations x 4 bytes (first, last, timer and flags tables; not used)
"""
from dataclasses import dataclass

from c64.errors import C64Error

SUPPORTED = (1,)


@dataclass
class Sprite:
    data: bytes  # 63 bytes
    colour: int
    multicolour: bool


def read(path, rel):
    """([Sprite, ...], [multicolour 1, multicolour 2]) from an SPD file."""
    data = path.read_bytes()
    if data[:3] != b"SPD" or len(data) < 4:
        raise C64Error(f"{rel}: not a SpritePad file (it does not start with \"SPD\")")
    version = data[3]
    if version not in SUPPORTED:
        raise C64Error(f"{rel}: SpritePad file version {version} is not supported "
                       f"(supported: {', '.join(map(str, SUPPORTED))}); "
                       "save it as SPD version 1 or export it as a PNG")
    if len(data) < 9:
        raise C64Error(f"{rel}: SpritePad file is truncated ({len(data)} bytes, its header is 9)")
    count, animations = data[4] + 1, data[5] + 1
    expected = 9 + 64 * count + 4 * animations
    if len(data) != expected:
        raise C64Error(f"{rel}: SpritePad file is {len(data)} bytes, but its header describes "
                       f"{expected} ({count} sprites, {animations} animations); "
                       "it is malformed or truncated")
    sprites = []
    for i in range(count):
        block = data[9 + 64 * i:9 + 64 * i + 64]
        sprites.append(Sprite(bytes(block[:63]), block[63] & 0x0F, bool(block[63] & 0x80)))
    return sprites, [data[7] & 0x0F, data[8] & 0x0F]
