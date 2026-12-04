"""The converter seam: what every Asset kind's converter takes and returns.

A converter is a function `convert(group: Group) -> Converted` registered
under its kind in `c64.assets.CONVERTERS`.  It reads the group's source
files, enforces its kind's Hardware Limits (raising C64Error that names the
file, frame or cell, and the offending colours), and returns the bytes to
place at `group.address` with the labels and constants code may use.  The
pipeline does the rest: Layout checks, the generated 64tass include, and
merging the bytes into the program.
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from c64.errors import C64Error

LABEL = re.compile(r"[A-Za-z][A-Za-z0-9_]*$")


@dataclass(frozen=True)
class Group:
    """One Asset group: a `[assets.<name>]` table and its address from `[layout]`."""
    name: str
    kind: str
    address: int
    options: dict  # the [assets.<name>] table, including kind
    root: Path     # the App's root: source paths are relative to it

    @property
    def where(self):
        """How errors refer to this group's settings."""
        return f"c64.toml [assets.{self.name}]"

    def option(self, key, default=None):
        return self.options.get(key, default)

    def source(self, relative):
        """A source file named in the group's settings, which must exist."""
        path = self.root / relative
        if not path.is_file():
            raise C64Error(f"{self.where}: {relative}: no such file")
        return path

    def label_for(self, relative):
        """The label a source file's data gets: its file name without extension."""
        stem = Path(relative).stem.replace("-", "_").replace(" ", "_")
        if not LABEL.match(stem):
            raise C64Error(
                f"{self.where}: {relative}: the file name must make a label "
                "(a letter, then letters, digits or _)"
            )
        return stem


@dataclass
class Part:
    """More of a group's data that the VIC-II needs elsewhere, placed at its own address.

    It is its own Layout region, and the include labels its address `name`.
    """
    name: str
    address: int
    data: bytes
    graphics: bool = False


@dataclass
class Converted:
    """A converted Asset group, ready to be placed at its address."""
    data: bytes
    labels: dict[str, int] = field(default_factory=dict)     # name -> offset into data
    constants: dict[str, int] = field(default_factory=dict)  # name -> value
    graphics: bool = False  # the VIC-II reads it, so the VIC bank rules apply
    comments: list[str] = field(default_factory=list)        # lines for the include's header
    parts: list[Part] = field(default_factory=list)          # data placed apart from the group
    # Music: offsets of the player's instructions that write the SID, so a
    # sound-effect group can redirect them (see c64.assets.sfx).
    sid_writers: list[int] | None = None
    # Called with {group name: Converted} once every group is converted, for a
    # group that changes another's data (a sound-effect group borrowing a voice).
    link: Callable[[dict], None] | None = None


def mode_name(multicolour):
    """How messages name a graphics mode."""
    return "multicolour" if multicolour else "hires"


def cell_width(multicolour):
    """PNG pixels across one 8-bit byte of graphics: 4 double-wide pixels, or 8."""
    return 4 if multicolour else 8
