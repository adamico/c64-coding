"""The C64's 16 colours: their names and the RGB values a PNG may use for them.

A graphics Asset's pixels must be exact colours from one of the well-known
renderings of the palette: Colodore (VICE's default for x64sc) or Pepto.
"""
from c64.errors import C64Error

NAMES = ["black", "white", "red", "cyan", "purple", "green", "blue", "yellow",
         "orange", "brown", "light red", "dark grey", "grey", "light green",
         "light blue", "light grey"]

COLODORE = [
    (0x00, 0x00, 0x00), (0xFF, 0xFF, 0xFF), (0x81, 0x33, 0x38), (0x75, 0xCE, 0xC8),
    (0x8E, 0x3C, 0x97), (0x56, 0xAC, 0x4D), (0x2E, 0x2C, 0x9B), (0xED, 0xF1, 0x71),
    (0x8E, 0x50, 0x29), (0x55, 0x38, 0x00), (0xC4, 0x6C, 0x71), (0x4A, 0x4A, 0x4A),
    (0x7B, 0x7B, 0x7B), (0xA9, 0xFF, 0x9F), (0x70, 0x6D, 0xEB), (0xB2, 0xB2, 0xB2),
]
PEPTO = [
    (0x00, 0x00, 0x00), (0xFF, 0xFF, 0xFF), (0x68, 0x37, 0x2B), (0x70, 0xA4, 0xB2),
    (0x6F, 0x3D, 0x86), (0x58, 0x8D, 0x43), (0x35, 0x28, 0x79), (0xB8, 0xC7, 0x6F),
    (0x6F, 0x4F, 0x25), (0x43, 0x39, 0x00), (0x9A, 0x67, 0x59), (0x44, 0x44, 0x44),
    (0x6C, 0x6C, 0x6C), (0x9A, 0xD2, 0x84), (0x6C, 0x5E, 0xB5), (0x95, 0x95, 0x95),
]

_BY_RGB = {rgb: index for table in (PEPTO, COLODORE) for index, rgb in enumerate(table)}


def index_of(rgb):
    """The C64 colour (0-15) an RGB triple stands for, or None if it is off the palette."""
    return _BY_RGB.get(tuple(rgb[:3]))


def hex_of(rgb):
    return "#{:02x}{:02x}{:02x}".format(*rgb[:3])


def name(index):
    return NAMES[index]


def parse(value, where):
    """A colour from c64.toml: a name ("light blue") or a number 0-15."""
    if isinstance(value, int) and 0 <= value <= 15:
        return value
    if isinstance(value, str):
        key = value.lower().replace("gray", "grey").replace("_", " ").replace("-", " ")
        if key in NAMES:
            return NAMES.index(key)
    raise C64Error(f"{where}: {value!r} is not a C64 colour (a number 0-15 or one of: {', '.join(NAMES)})")


def colour_of(pixel, where, transparent=False):
    """The C64 colour (0-15) of an RGBA `pixel` from a graphics Asset.

    With `transparent`, a fully transparent pixel (alpha 0) is allowed and
    gives None.  Any other pixel must be opaque and on the palette, or this
    raises C64Error naming `where` (the file and the pixel) and the colour.
    """
    r, g, b, a = pixel
    if a == 0 and transparent:
        return None
    c = index_of((r, g, b))
    if a != 255 or c is None:
        what = f"not opaque (alpha {a})" if a != 255 else "not in the C64 palette"
        raise C64Error(f"{where}: colour {hex_of((r, g, b))} is {what} (Hardware Limit)")
    return c
