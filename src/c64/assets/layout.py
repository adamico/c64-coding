"""The Layout's rules: where Asset regions may sit in C64 memory.

Checked before the App is assembled (regions against each other and the
VIC-II's view of memory) and after (regions against the code).  Every error
names the regions, their addresses and the rule broken.
"""
import itertools
from dataclasses import dataclass

from c64.errors import C64Error

BANK_SIZE = 0x4000
ROM_SHADOW = (0x1000, 0x2000)  # the character ROM, as banks 0 and 2 see it
SHADOWED_BANKS = (0, 2)


@dataclass(frozen=True)
class Region:
    name: str
    start: int
    end: int        # exclusive
    graphics: bool  # the VIC-II reads it

    def __str__(self):
        return f"{self.name} (${self.start:04x}-${self.end - 1:04x})"

    def overlaps(self, start, end):
        return self.start < end and start < self.end


def parse_address(value, where):
    """An address from c64.toml: an integer (0x2000) or a "$2000" string."""
    if isinstance(value, str) and value.startswith("$"):
        try:
            value = int(value[1:], 16)
        except ValueError:
            pass
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 0xFFFF:
        return value
    raise C64Error(f"{where}: {value!r} is not an address (write \"$2000\" or 0x2000)")


def parse_bank(value, where):
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 3:
        return value
    raise C64Error(f"{where}: vic_bank must be 0, 1, 2 or 3, not {value!r}")


def check(regions, vic_bank):
    """Regions fit in memory, don't overlap, and graphics are where the VIC-II sees them."""
    for r in regions:
        if r.end > 0x10000:
            raise C64Error(f"Layout: region {r} runs past the end of memory at $ffff")
    ordered = sorted(regions, key=lambda r: r.start)
    for a, b in itertools.pairwise(ordered):
        if b.start < a.end:
            raise C64Error(f"Layout: regions {a} and {b} overlap")
    low = vic_bank * BANK_SIZE
    high = low + BANK_SIZE
    for r in regions:
        if not r.graphics:
            continue
        if r.start < low or r.end > high:
            raise C64Error(
                f"Layout: region {r} is outside the active VIC bank {vic_bank} "
                f"(${low:04x}-${high - 1:04x}); the VIC-II only sees graphics in its bank "
                "(set [layout] vic_bank or move the region)"
            )
        if vic_bank in SHADOWED_BANKS:
            s, e = low + ROM_SHADOW[0], low + ROM_SHADOW[1]
            if r.overlaps(s, e):
                raise C64Error(
                    f"Layout: region {r} is on the character ROM shadow (${s:04x}-${e - 1:04x}) "
                    f"in VIC bank {vic_bank}; the VIC-II sees the character ROM there, not RAM"
                )


def check_code(regions, code):
    """No region overlaps a range of the assembled code: [(start, end exclusive), ...]."""
    for r in regions:
        for start, end in code:
            if r.overlaps(start, end):
                raise C64Error(f"Layout: region {r} overlaps the code (${start:04x}-${end - 1:04x})")
