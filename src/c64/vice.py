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


def x64sc():
    return os.environ.get("X64SC", "x64sc")


def check():
    """The x64sc version as a tuple; C64Error if it is missing or too old."""
    name = x64sc()
    if shutil.which(name) is None:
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
    return version
