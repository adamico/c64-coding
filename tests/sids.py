"""Fixture .sid files for the music tests, assembled from source so nothing binary is committed.

tests/fixtures/sids/tracker.asm is a small player built the way tracker
output is (pointer tables, self-modifying code, jump tables), with its PSID
header written in the source; 64tass --nostart turns it into a .sid file.
"""
import subprocess
from pathlib import Path

from c64 import tass
from c64.app import DEFAULT_64TASS

SIDS = Path(__file__).parent / "fixtures" / "sids"


def write_sid(path, name="tracker"):
    """Assemble tests/fixtures/sids/<name>.asm into the .sid file `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [str(tass.ensure(DEFAULT_64TASS)), "--quiet", "--nostart", "-o", str(path),
         str(SIDS / f"{name}.asm")],
        check=True, capture_output=True, text=True,
    )
    return path
