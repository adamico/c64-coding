"""Read VICE snapshots (.vsf), such as those Session.snapshot() saves.

Harvested from Ghostbusters Enhanced (tools/vice/snapshot.py).  The VICE
monitor cannot read the REU, so a Scenario saves a snapshot and reads the
REU out of it here.  Checked against VICE 3.10 snapshots: a file header,
then modules, each a 16-byte name, a major and a minor version byte and a
4-byte little-endian size that counts the module's own 22-byte header.  The
REU1764 module holds the REU size in KiB (4 bytes), its 16 registers and
then the REU contents.
"""
import struct

MAGIC = b"VICE Snapshot File\x1a"
VERSION_MAGIC = b"VICE Version\x1a"


def modules(data):
    """(name, payload) of every module in a snapshot file's bytes."""
    if not data.startswith(MAGIC):
        raise ValueError("not a VICE snapshot")
    at = len(MAGIC) + 2 + 16  # version bytes, machine name
    if data[at:at + len(VERSION_MAGIC)] == VERSION_MAGIC:
        at += len(VERSION_MAGIC) + 4 + 4  # VICE version, SVN revision
    while at + 22 <= len(data):
        name = data[at:at + 16].rstrip(b"\0").decode("latin-1")
        size = struct.unpack_from("<I", data, at + 18)[0]
        if size < 22:
            raise ValueError(f"module {name}: bad size {size}")
        yield name, data[at + 22:at + size]
        at += size


def reu_contents(path):
    """The REU's bytes from a snapshot, or None if the run had no REU."""
    with open(path, "rb") as f:
        data = f.read()
    for name, payload in modules(data):
        if name == "REU1764":
            size = struct.unpack_from("<I", payload, 0)[0] * 1024
            return payload[4 + 16:4 + 16 + size]
    return None
