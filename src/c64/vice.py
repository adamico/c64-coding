"""The system VICE: which x64sc to use and whether it is new enough.

$X64SC, if set, names the binary; otherwise x64sc is looked up on PATH.
"""
import os
import re
import shutil
import subprocess

from c64.errors import C64Error

MINIMUM = (3, 10)
REQUIRED = f"VICE {'.'.join(map(str, MINIMUM))} or newer is required"

# The Reference Emulator: the one VICE version Goldens are produced by and
# guaranteed to match on.  The CI toolchain action builds exactly this release
# (read through its pins.py), checking the tarball against this SHA-256.  It is
# kept apart from MINIMUM, the oldest VICE the Toolkit can drive.
REFERENCE = "3.10"
REFERENCE_SHA256 = "8e5bac18cbcb9f192380ad3ef881f8790f5b75c41d7b3da65d831985d864d6d1"


def is_reference(version):
    """Whether the version tuple `version` is the Reference Emulator (3.10 == 3.10.0)."""
    def trimmed(v):
        v = list(v)
        while v and v[-1] == 0:
            v.pop()
        return v
    return trimmed(version) == trimmed(int(n) for n in REFERENCE.split("."))


def x64sc():
    return os.environ.get("X64SC", "x64sc")


def check():
    """The x64sc version as a tuple; C64Error if it is missing or too old."""
    return find()[0]


def find():
    """(the x64sc version as a tuple, its path); C64Error if it is missing or too old."""
    name = x64sc()
    path = shutil.which(name)
    if path is None:
        raise C64Error(f"x64sc not found ({name}): {REQUIRED}")
    try:
        out = subprocess.run([name, "--version"], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise C64Error(f"could not run {name} --version ({e}): {REQUIRED}") from e
    m = re.search(r"VICE (\d+(?:\.\d+)*)", out.stdout + out.stderr)
    if not m:
        raise C64Error(f"{name} --version does not name a VICE version: {REQUIRED}")
    version = tuple(int(part) for part in m.group(1).split("."))
    if version < MINIMUM:
        raise C64Error(f"{name} is VICE {m.group(1)}: {REQUIRED}")
    return version, path
