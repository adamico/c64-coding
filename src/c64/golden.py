"""Goldens: reference screenshots a Scenario's screen must match pixel for pixel.

An App keeps its Goldens as PNGs in one directory (c64.toml [test] goldens,
default "goldens"), named by the Scenario: Session.assert_golden("title")
compares against goldens/title.png.  Scenarios may share a Golden.

Goldens are written only by `c64 golden`.  The guard is not an environment
variable: `c64 golden` hands the runner a Goldens in Mode.WRITE, in process,
and nothing else creates one, so `c64 test` compares whatever the
environment holds.  In Mode.WRITE a Scenario's screenshots are kept aside
and become Goldens only if the Scenario passes.
"""
import enum
import shutil
from pathlib import Path

from c64.assets import png


class Mode(enum.Enum):
    COMPARE = enum.auto()
    WRITE = enum.auto()  # the guard: the only value that lets Goldens be written


class Goldens:
    def __init__(self, directory, mode=Mode.COMPARE, root=None):
        if not isinstance(mode, Mode):  # no string or flag stands in for the guard
            raise TypeError(f"mode must be a c64.golden.Mode, not {mode!r}")
        self.directory = Path(directory)
        self.mode = mode
        self.root = Path(root) if root else None  # for shorter messages
        self.pending = []  # (screenshot, Golden) pairs a passing run writes

    def path(self, name):
        return self.directory / (name if name.endswith(".png") else f"{name}.png")

    def check(self, shot, name):
        """Compare screenshot `shot` with Golden `name`, or set it aside to write.

        Raises AssertionError if the Golden is missing or any pixel differs.
        """
        golden = self.path(name)
        if self.mode is Mode.WRITE:
            self.pending.append((Path(shot), golden))
            return
        if not golden.is_file():
            raise AssertionError(
                f"no Golden {self.show(golden)}: run 'c64 golden' to create it"
            )
        difference = png.diff(shot, golden)
        if difference:
            raise AssertionError(f"{self.show(shot)} differs from {self.show(golden)}: {difference}")

    def write_pending(self):
        """Write the Goldens a passing Scenario produced; returns their paths."""
        written = []
        for shot, golden in self.pending:
            golden.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(shot, golden)
            written.append(golden)
        self.pending = []
        return written

    def discard_pending(self):
        self.pending = []

    def show(self, path):
        path = Path(path)
        if self.root:
            try:
                return str(path.relative_to(self.root))
            except ValueError:
                pass
        return str(path)
