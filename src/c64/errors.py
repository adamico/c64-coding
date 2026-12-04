"""The one error type the `c64` command reports to the developer and exits on."""


class C64Error(Exception):
    """A problem the developer can fix; `c64` prints its message and exits 1."""
